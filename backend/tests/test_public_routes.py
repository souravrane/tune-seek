import tempfile

import numpy as np
import pytest
from conftest import clip, make_song, resample, wav_bytes
from pymongo.errors import ServerSelectionTimeoutError

from security import RateLimiter

SONG_KEYS = {"id", "name", "artist", "url", "image"}


def post(client, data, **kwargs):
    return client.post("/match", files={"file": ("clip.wav", data, "audio/wav")}, **kwargs)


def test_match_ranks_right_song_first(client, indexed):
    body = post(client, wav_bytes(clip(2))).json()
    assert set(body) == {"matches", "confident", "query_hashes"}
    assert body["matches"][0]["id"] == indexed[2]["id"] and body["confident"] is True
    assert len(body["matches"]) <= 3 and body["query_hashes"] > 0
    assert set(body["matches"][0]) == SONG_KEYS | {"score"}
    scores = [m["score"] for m in body["matches"]]
    assert scores == sorted(scores, reverse=True)


def test_stereo_44k_clip_matches_the_same(client, indexed):
    data = wav_bytes(resample(clip(3), 44100), sr=44100, channels=2)
    assert post(client, data).json()["matches"][0]["id"] == indexed[3]["id"]


def test_only_first_20_seconds_are_read(client, indexed):
    # 6 s of song 1, 15 s of silence, then all 12 s of song 2: song 2 would win if the whole file were read
    long = np.concatenate([clip(1), np.zeros(8192 * 15, "float32"), make_song(2)])
    assert post(client, wav_bytes(long)).json()["matches"][0]["id"] == indexed[1]["id"]


def test_unknown_audio_is_not_confident(client, indexed):
    assert post(client, wav_bytes(clip(99))).json()["confident"] is False


def test_empty_catalogue_gives_no_matches(client):
    body = post(client, wav_bytes(clip(1))).json()
    assert body["matches"] == [] and body["confident"] is False and body["query_hashes"] > 0


@pytest.mark.parametrize(
    "data",
    [b"", b"junk" * 100, wav_bytes(np.zeros(8192, "float32")), wav_bytes(make_song(1)[:400])],
    ids=["empty", "junk", "silent", "tiny"],
)
def test_unusable_audio_is_400(client, data):
    r = post(client, data)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)


@pytest.mark.parametrize("limit", [1000, 90_000], ids=["refused before parsing", "refused while copying"])
def test_oversize_is_413(client_with, limit):
    r = post(client_with(match_max_bytes=limit), wav_bytes(clip(1)), headers={"Origin": "http://localhost:3000"})
    assert r.status_code == 413 and "too large" in r.json()["detail"]
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_body_of_undeclared_length_is_411(client):
    assert client.post("/match", content=iter([b"x"])).status_code == 411


def test_rate_limit_is_429(client_with):
    c = client_with(match_rate_limit=2)
    assert [post(c, wav_bytes(clip(1))).status_code for _ in range(3)] == [200, 200, 429]


def test_rate_limiter_window_slides():
    now = [0.0]
    limiter = RateLimiter(2, 60, clock=lambda: now[0])
    assert [limiter.allow("a"), limiter.allow("a"), limiter.allow("a")] == [True, True, False]
    assert limiter.allow("b") is True
    now[0] = 61
    assert limiter.allow("a") is True


def test_songs_lists_catalogue_without_mongo_ids(client, indexed):
    body = client.get("/songs").json()
    assert body["max_songs"] == 20 and len(body["songs"]) == 4
    assert all(set(s) == SONG_KEYS for s in body["songs"])


def test_temp_file_removed(client, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    post(client, wav_bytes(clip(1)))
    post(client, b"junk")
    assert list(tmp_path.iterdir()) == []


def test_database_outage_is_503(client, catalogue, monkeypatch):
    def fail():
        raise ServerSelectionTimeoutError("secret-host:27017 timed out")

    monkeypatch.setattr(catalogue, "list_songs", fail)
    r = client.get("/songs")
    assert r.status_code == 503 and "secret-host" not in r.text


def test_rate_limit_ignores_forged_forwarded_for(client_with):
    c = client_with(match_rate_limit=1)
    codes = [post(c, wav_bytes(clip(1)), headers={"X-Forwarded-For": f"10.0.0.{n}"}).status_code for n in (1, 2)]
    assert codes == [200, 429]


def test_rate_limit_is_per_visitor_behind_cloudflare(client_with):
    c = client_with(match_rate_limit=1)
    codes = [post(c, wav_bytes(clip(1)), headers={"CF-Connecting-IP": ip}).status_code for ip in ("1.1.1.1", "2.2.2.2", "1.1.1.1")]
    assert codes == [200, 200, 429]
