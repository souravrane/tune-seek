"""Behaviour found missing in review: early refusals, one song listed once, staying responsive."""

import asyncio
import inspect
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from conftest import clip, make_song, wav_bytes, write_wav
from pymongo.errors import DuplicateKeyError
from test_admin_routes import BAD, PW, song_form
from test_public_routes import post

from routes.admin import _same_audio, middle_seconds
from routes.songs import get_health


def answer_before_body(app, path, headers):
    """Send only the headers of a large POST; return the status, or None if the app waits for the body."""

    async def scenario():
        started = asyncio.get_running_loop().create_future()

        async def receive():
            await asyncio.Event().wait()

        async def send(message):
            if message["type"] == "http.response.start" and not started.done():
                started.set_result(message["status"])

        raw = [(b"content-length", b"9000000"), (b"content-type", b"multipart/form-data; boundary=x")]
        raw += [(key.lower().encode(), value.encode()) for key, value in headers.items()]
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
            "path": path, "raw_path": path.encode(), "query_string": b"", "root_path": "", "headers": raw,
            "client": ("testclient", 1), "server": ("testserver", 80),
        }
        task = asyncio.create_task(app(scope, receive, send))
        try:
            return await asyncio.wait_for(asyncio.shield(started), 1)
        except asyncio.TimeoutError:
            return None
        finally:
            task.cancel()

    return asyncio.run(scenario())


@pytest.mark.parametrize("headers", [{}, BAD], ids=["no password", "wrong password"])
def test_upload_without_password_is_refused_before_the_body(client, headers):
    assert answer_before_body(client.app, "/upload", headers) == 401


def test_rate_limited_match_is_refused_before_the_body(client_with):
    c = client_with(match_rate_limit=1)
    post(c, wav_bytes(clip(1)))
    assert answer_before_body(c.app, "/match", {}) == 429


def test_early_password_check_counts_each_wrong_guess_once(client_with):
    c = client_with(admin_fail_limit=3)
    assert [c.post("/upload", headers=BAD, **song_form(1)).status_code for _ in range(4)] == [401, 401, 401, 429]


@pytest.mark.parametrize("title", ["Cafe\u0301  Noir", "CAFÉ NOIR"], ids=["other unicode form", "case"])
def test_same_name_written_differently_is_409(client, title):
    assert client.post("/upload", headers=PW, **song_form(1, title="Café Noir")).status_code == 201
    assert client.post("/upload", headers=PW, **song_form(2, title=title)).status_code == 409


def test_same_audio_under_another_name_is_409(client):
    client.post("/upload", headers=PW, **song_form(1, title="First"))
    r = client.post("/upload", headers=PW, **song_form(1, title="Second"))
    assert r.status_code == 409 and "First" in r.json()["detail"]


def test_same_song_from_another_file_is_409(client, tmp_path):
    # Another bitrate, and a longer lead-in, as a second download would have.
    client.post("/upload", headers=PW, **song_form(1, title="First"))
    source = write_wav(tmp_path, np.concatenate([np.zeros(5000, "float32"), make_song(1)]), "again.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-i", source, "-b:a", "64k", tmp_path / "again.mp3"], check=True)
    form = {**song_form(1, title="Second"), "files": {"file": ("again.mp3", (tmp_path / "again.mp3").read_bytes())}}
    assert client.post("/upload", headers=PW, **form).status_code == 409
    assert client.post("/upload", headers=PW, **song_form(2, title="Third")).status_code == 201


def test_a_few_shared_pairs_do_not_make_a_duplicate():
    class Catalogue:
        def find_hashes(self, values):
            return [{"tune_id": "x", "hash": value, "offset": value} for value in values if value < 5]

    assert _same_audio(Catalogue(), [(n, n) for n in range(20)]) is None


def test_song_without_any_pairs_is_refused_clearly(client, monkeypatch):
    monkeypatch.setattr("routes.admin.extract_fingerprint", lambda path: [(5, 100)])
    response = client.post("/upload", headers=PW, **song_form(1))
    assert response.status_code == 400 and response.json()["detail"]


def test_duplicate_check_samples_by_time():
    hashes = [(n, n // 100) for n in range(60_000)]  # 100 hashes a frame, 600 frames
    offsets = [offset for _, offset in middle_seconds(hashes, 20)]
    assert (min(offsets), max(offsets)) == (140, 459)  # 20 s is 320 frames, centred
    assert middle_seconds(hashes[:1000], 20) == hashes[:1000]


def test_database_itself_refuses_a_duplicate(catalogue):
    catalogue.add_song("A", "B", [(1, 0)])
    with pytest.raises(DuplicateKeyError):
        catalogue.add_song(" a ", "b", [(2, 0)])
    assert list(catalogue.find_hashes([2])) == []


def test_simultaneous_uploads_respect_the_limit(client_with):
    c = client_with(max_songs=1)
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(lambda n: c.post("/upload", headers=PW, **song_form(n, title=f"S{n}")).status_code, range(4)))
    assert sorted(codes) == [201, 409, 409, 409]


def test_leftover_hashes_never_hide_a_song(client, catalogue, indexed):
    # An upload that died halfway leaves hashes without a song. Three of them used to fill the whole top 3.
    rows = [{k: row[k] for k in ("hash", "offset")} for row in catalogue.hashes.find({"tune_id": indexed[2]["id"]})]
    for ghost in ("000a", "000b", "000c"):
        catalogue.hashes.insert_many([{**row, "tune_id": ghost} for row in rows])
    assert post(client, wav_bytes(clip(2))).json()["matches"][0]["id"] == indexed[2]["id"]
    catalogue.remove_leftovers()
    assert set(catalogue.hashes.distinct("tune_id")) == {song["id"] for song in indexed.values()}


def test_failed_delete_can_be_retried(catalogue, monkeypatch):
    song = catalogue.add_song("A", "x", [(1, 0)])

    def fail(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(catalogue.hashes, "delete_many", fail)
    with pytest.raises(RuntimeError):
        catalogue.delete_song(song["id"])
    assert catalogue.count() == 1  # still listed, so the owner can remove it again


def test_busy_server_says_so(client_with, monkeypatch):
    c = client_with(match_concurrency=1, match_queue_seconds=0.1)
    entered, release = threading.Event(), threading.Event()

    def slow(*args, **kwargs):
        entered.set()
        release.wait(5)
        return [(0, 1), (1, 2)]

    monkeypatch.setattr("routes.songs.extract_fingerprint", slow)
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(post, c, wav_bytes(clip(1)))
        entered.wait(5)
        second = post(c, wav_bytes(clip(1)))
        release.set()
        assert first.result().status_code == 200
    assert second.status_code == 503 and "busy" in second.json()["detail"]


def test_health_does_not_wait_for_a_worker_thread():
    # Plain functions share a thread pool with slow matches; a stalled health check gets the host to restart us.
    assert inspect.iscoroutinefunction(get_health)


def test_clip_under_a_second_is_400(client, indexed):
    assert post(client, wav_bytes(make_song(1)[: int(0.9 * 8192)])).status_code == 400
