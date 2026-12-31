import pytest
from conftest import clip, make_song, wav_bytes

PW = {"X-Admin-Password": "test-admin-pw"}
BAD = {"X-Admin-Password": "nope"}


def song_form(seed, title="Title", artist="Artist", **fields):
    data = {"title": title, "artist": artist, **fields}
    return {
        "files": {"file": ("song.wav", wav_bytes(make_song(seed)), "audio/wav")},
        "data": {key: value for key, value in data.items() if value is not None},
    }


def test_admin_requires_password(client):
    assert client.get("/admin/verify").status_code == 401
    assert client.get("/admin/verify", headers=BAD).status_code == 401
    assert client.get("/admin/verify", headers=PW).status_code == 204
    assert client.post("/upload", **song_form(1)).status_code == 401
    assert client.delete("/songs/x").status_code == 401


def test_non_ascii_password_guess_is_401(client):
    assert client.get("/admin/verify", headers={"X-Admin-Password": "pässwörd".encode("latin-1")}).status_code == 401


def test_repeated_wrong_passwords_are_429(client_with):
    c = client_with(admin_fail_limit=2)
    assert [c.get("/admin/verify", headers=BAD).status_code for _ in range(3)] == [401, 401, 429]
    assert c.get("/admin/verify", headers=PW).status_code == 429  # a locked-out guesser learns nothing


def test_right_password_never_uses_up_the_allowance(client_with):
    c = client_with(admin_fail_limit=2)
    assert {c.get("/admin/verify", headers=PW).status_code for _ in range(5)} == {204}


def test_admin_routes_absent_without_password(client_with):
    c = client_with(admin_password=None)
    assert c.get("/admin/verify", headers=PW).status_code == 404
    assert c.post("/upload", headers=PW, **song_form(1)).status_code == 404


def test_upload_adds_song_then_matchable(client):
    r = client.post("/upload", headers=PW, **song_form(1, title=" Night Market ", artist="Juno Okafor", url=""))
    assert r.status_code == 201 and r.json()["name"] == "Night Market" and r.json()["url"] is None
    assert [s["name"] for s in client.get("/songs").json()["songs"]] == ["Night Market"]
    match = client.post("/match", files={"file": ("c.wav", wav_bytes(clip(1)), "audio/wav")}).json()
    assert match["matches"][0]["name"] == "Night Market" and match["confident"] is True


@pytest.mark.parametrize("field", ["title", "artist"])
@pytest.mark.parametrize("value", [None, "   "], ids=["missing", "blank"])
def test_title_and_artist_required(client, field, value):
    assert client.post("/upload", headers=PW, **song_form(1, **{field: value})).status_code == 422


def test_duplicate_song_is_409(client):
    client.post("/upload", headers=PW, **song_form(1, title="A", artist="B"))
    r = client.post("/upload", headers=PW, **song_form(2, title=" a ", artist="b"))
    assert r.status_code == 409 and "already" in r.json()["detail"]


@pytest.mark.parametrize("field", ["url", "image"])
def test_non_http_links_are_422(client, field):
    r = client.post("/upload", headers=PW, **song_form(1, **{field: "javascript:alert(1)"}))
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_http_links_are_kept(client):
    links = {"url": "https://x.example/s", "image": "http://x.example/c.png"}
    body = client.post("/upload", headers=PW, **song_form(1, **links)).json()
    assert {key: body[key] for key in links} == links


def test_full_catalogue_is_409(client_with):
    c = client_with(max_songs=1)
    c.post("/upload", headers=PW, **song_form(1, title="A", artist="B"))
    r = c.post("/upload", headers=PW, **song_form(2, title="C", artist="D"))
    assert r.status_code == 409 and "full" in r.json()["detail"]


def test_oversize_upload_is_413(client_with):
    assert client_with(upload_max_bytes=1000).post("/upload", headers=PW, **song_form(1)).status_code == 413


def test_bad_audio_upload_is_400_and_adds_nothing(client):
    form = {**song_form(1), "files": {"file": ("x.mp3", b"junk", "audio/mpeg")}}
    assert client.post("/upload", headers=PW, **form).status_code == 400
    assert client.get("/songs").json()["songs"] == []


def test_delete(client):
    sid = client.post("/upload", headers=PW, **song_form(1)).json()["id"]
    assert client.delete(f"/songs/{sid}", headers=PW).status_code == 204
    assert client.delete(f"/songs/{sid}", headers=PW).status_code == 404
