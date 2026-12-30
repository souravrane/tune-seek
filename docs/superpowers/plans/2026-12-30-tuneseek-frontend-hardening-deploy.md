# TuneSeek Frontend, Hardening and Deploy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the localhost-only TuneSeek backend into a deployed showcase: a public listen page that shows the top 3 matching songs with scores, and a password-protected admin page for a 20-song catalogue.

**Architecture:** The browser talks directly to a hardened FastAPI backend (CORS-restricted) that fingerprints audio and ranks matches from MongoDB. The Next.js frontend is two client pages over a small API module and a pure state reducer. A mic test gates the public launch.

**Tech Stack:** Python 3.12, FastAPI, pymongo, librosa, ffmpeg, pytest, mongomock; Next.js 15 (JavaScript), React 19, Tailwind 4, `@phosphor-icons/react`, `node --test`; Docker, Render, Vercel, MongoDB Atlas.

**Spec:** `docs/superpowers/specs/2026-12-30-frontend-hardening-deploy-design.md`
**Approved mockup:** `docs/superpowers/specs/2026-12-30-tuneseek-mockup.html` (open it in a browser; it is the visual and copy reference for Tasks 9 to 11)

## Global Constraints

- Work on branch `tuneseek-frontend-deploy`, created from `main` in Task 1. Commit per task. Never push; pushing is an owner step in Task 13.
- Backend imports stay relative to `backend/` (`from routes.songs import router`). All backend commands run from `backend/` with `.venv/bin/...`.
- Python 3.12 locally and in Docker. One uvicorn worker (the rate limiter is in memory).
- Fingerprint parameters are unchanged: sample rate 8192 Hz, `n_fft=2048`, `hop_length=512`, one loudest bin per frame, each frame paired with the next 4.
- A song is exactly `{"id", "name", "artist", "url", "image"}`. Mongo `_id` never leaves the backend.
- Limits: 10 MB on `/match`, 30 MB on `/upload`, 20 songs (`MAX_SONGS`), first 20 seconds of a `/match` clip analysed.
- Environment variables: `MONGODB_URI`, `DB_NAME`, `ADMIN_PASSWORD`, `ALLOWED_ORIGINS` (comma separated), `MATCH_MIN_SCORE`, `MAX_SONGS`; frontend `NEXT_PUBLIC_API_URL`. No real values are committed.
- Admin password travels in the `X-Admin-Password` header.
- No copyrighted audio in the repo. Tests generate tones.
- Frontend is JavaScript, App Router, existing scaffold. Node is at `~/.nvm/versions/node/v22.19.0/bin`; prefix frontend commands with `PATH=$HOME/.nvm/versions/node/v22.19.0/bin:$PATH`.
- Frontend visual rules (owner's design system, as shown in the mockup):
  - Geist only, Geist Mono only for numbers. No italics, no weight above 600.
  - Font sizes only from Tailwind's default scale, applied through named style classes (`heading-4`, `title-3`, `caption-2`, ...) defined once in `globals.css`.
  - Spacing only 0, 2, 4, 8, 12, 16, 24, 32, 40, 48, 64, 80, 96 px.
  - Flat backgrounds, no gradients except the hero heading text. Dark backgrounds only `#000000`, `#181818`, `#1F1F1F`, `#272727`, `#313131`.
  - Borders all the way round a card or not at all.
  - Text buttons: 8 px vertical, 12 px horizontal padding. The round Listen control is the one deliberate exception.
  - Transitions use `cubic-bezier(0.22, 1, 0.36, 1)`, animate only `transform` and `opacity`, and respect `prefers-reduced-motion`.
  - Phosphor icons only. Sentence case. No hyphens inside on-screen copy, no exclamation marks. Loading uses skeletons, not spinners. Never `window.alert` or `window.confirm`.
  - Every interactive element has hover, active and visible focus states.
  - On-screen wording is copied from the mockup.

## Where this plan departs from the spec

- **Order:** the full listen page and the admin page are built before the mic gate (the spec builds a bare page first). Songs for the gate are loaded through the admin page, and neither page depends on fingerprint internals.
- **`GET /songs`** returns `{"songs": [...], "max_songs": 20}` so the admin page can show "12 of 20".
- **Added refusals:** a duplicate title and artist (409) and a non http(s) link (422).
- **Added copy:** one privacy caption on the listen page, because it records the microphone.
- **Local tooling:** `brew install ffmpeg` on the development machine.

## Review Focus

Inputs the spec implies but does not spell out. Each has a test in the task named.

1. **A recording that is empty or a fraction of a second** (visitor cancels late, recorder yields nothing): `/match` answers 400 with a readable message, never 500. Task 5.
2. **The same song added twice**: refused with 409, so the top 3 never lists one song twice. Task 6.
3. **A song link or cover address that is not http(s)** (for example `javascript:`): refused with 422, because the link is rendered on the public page. Task 6.
4. **The backend asleep or restarting when a request is sent**: the page shows the waking state and retries, and only reports unreachable after 90 seconds. Task 9.
5. **A stereo, 44.1 kHz or long file chosen instead of a recording**: matches the same as a mono clip; only the first 20 seconds are read. Task 5.

---

## File Structure

```
.gitignore                         new: .superpowers/, .venv, .env
docker-compose.yml                 new: local MongoDB
render.yaml                        new: Render blueprint
readme.md                          rewritten
backend/
  requirements.in / requirements.txt / requirements-dev.txt   new
  pytest.ini  Dockerfile  .dockerignore  .env.example          new
  config.py                        new: Settings, load_settings
  main.py                          rewritten: create_app
  security.py                      new: RateLimiter, client_address, require_admin
  uploads.py                       new: temp_audio
  audio_processing/audio_fingerprinting.py   modified: bins, AudioError, logger
  audio_processing/hashing.py      new: pack_hash, create_hashes
  audio_processing/matcher.py      rewritten: rank_matches
  models/database.py               rewritten: Catalogue, connect
  models/schemas.py                new; models/songs.py and models/tunes.py deleted
  routes/songs.py                  rewritten: /health, /match, /songs
  routes/admin.py                  new: /upload, DELETE /songs/{id}, /admin/verify
  scripts/mic_test.py              new
  tests/conftest.py and test_*.py  new
frontend/
  .env.example                     new (and `!.env.example` in .gitignore)
  app/globals.css  layout.js  page.js      rewritten
  app/admin/page.js  app/not-found.js  app/icon.svg   new
  lib/api.mjs  lib/listen-state.mjs  lib/recorder.mjs  (+ *.test.mjs)   new
  components/ListenControl.js  ResultList.js  Notice.js  CatalogueList.js
  components/admin/AdminGate.js  AddSongForm.js  SongList.js
  public/*.svg                     scaffold images deleted
docs/mic-test-results.md           new, written in Task 12
```

---

### Task 1: Backend foundation, config and health

**Files:**
- Create: `.gitignore`, `docker-compose.yml`, `backend/requirements.in`, `backend/requirements.txt`, `backend/requirements-dev.txt`, `backend/pytest.ini`, `backend/config.py`, `backend/tests/conftest.py`, `backend/tests/test_health.py`
- Modify: `backend/main.py`, `backend/routes/songs.py`, `backend/.gitignore`

**Interfaces:**
- Produces:
  - `config.Settings` (frozen dataclass) with fields and defaults: `mongodb_uri="mongodb://localhost:27017"`, `db_name="tune_seek"`, `admin_password: str | None = None`, `allowed_origins: tuple[str, ...] = ("http://localhost:3000",)`, `match_min_score=20`, `max_songs=20`, `match_max_bytes=10*1024*1024`, `upload_max_bytes=30*1024*1024`, `match_seconds=20`, `match_rate_limit=10` (per minute), `admin_fail_limit=5` (per 15 minutes).
  - `config.load_settings(env: Mapping[str, str] = os.environ) -> Settings`. An empty `ADMIN_PASSWORD` counts as unset.
  - `main.create_app(settings: Settings | None = None, catalogue=None) -> FastAPI`. Stores both on `app.state`. `main.app = create_app()` stays for uvicorn. When `catalogue` is None the lifespan calls `models.database.connect(settings)` (Task 3) and `setup_indexes()`; nothing touches MongoDB at import time.
  - `tests/conftest.py` fixtures: `settings` (a `Settings` with `admin_password="test-admin-pw"`, `match_rate_limit=1000`), `client` (a `TestClient` over `create_app(settings, catalogue)`; `catalogue` fixture arrives in Task 3, until then pass `None`). The `TestClient` is never used as a context manager, so the lifespan does not run in tests.

- [ ] **Step 1: Branch and tooling**

```bash
git switch -c tuneseek-frontend-deploy
brew install ffmpeg
cd backend && uv venv --python 3.12 .venv
```

`requirements.in`: `fastapi`, `uvicorn[standard]`, `python-multipart`, `pymongo`, `librosa`, `numpy`, `soundfile`. `requirements-dev.txt`: `-r requirements.txt`, `pytest`, `httpx`, `mongomock`. `pytest.ini`: `pythonpath = .`, `testpaths = tests`.

```bash
uv pip compile requirements.in -o requirements.txt --python-version 3.12
uv pip install --python .venv/bin/python -r requirements-dev.txt
```

Root `.gitignore`: `.superpowers/`, `.venv/`, `.env`, `__pycache__/`, `.DS_Store`. Add `.venv` to `backend/.gitignore`. `docker-compose.yml`: one service `mongo` (`mongo:7`, port `27017:27017`, a named volume).

- [ ] **Step 2: Write the failing tests** in `tests/test_health.py`

```python
def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}

def test_cors_allows_only_configured_origin(client):
    ok = client.options("/match", headers={"Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "POST"})
    assert ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    bad = client.options("/match", headers={"Origin": "https://evil.example",
        "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers

def test_load_settings_reads_env():
    s = load_settings({"ALLOWED_ORIGINS": "https://a.example, https://b.example",
                       "MAX_SONGS": "5", "ADMIN_PASSWORD": ""})
    assert s.allowed_origins == ("https://a.example", "https://b.example")
    assert s.max_songs == 5 and s.admin_password is None
```

- [ ] **Step 3: Run** `.venv/bin/pytest tests/test_health.py -v`. Expected: FAIL (no `config` module).
- [ ] **Step 4: Implement** `config.py`, `create_app` in `main.py` (CORS middleware: configured origins, methods GET/POST/DELETE, header `X-Admin-Password`), and `GET /health` in `routes/songs.py`. Remove the old `/upload` and `/match` bodies for now; Tasks 5 and 6 rebuild them.
- [ ] **Step 5: Run** the same command. Expected: 3 passed.
- [ ] **Step 6: Commit** `git add -A . ../.gitignore ../docker-compose.yml && git commit -m "feat(backend): config, app factory, health and CORS"`

---

### Task 2: Fingerprint and hashing

**Files:**
- Create: `backend/audio_processing/hashing.py`, `backend/tests/test_fingerprint.py`
- Modify: `backend/audio_processing/audio_fingerprinting.py`, `backend/tests/conftest.py`

**Interfaces:**
- Produces:
  - `audio_fingerprinting.AudioError(Exception)`: its message is safe to show a visitor.
  - `extract_fingerprint(audio_path, duration: float | None = None) -> list[tuple[int, int]]`: `(frame, bin)` pairs, bin 0 to 1024. Raises `AudioError("Could not read that audio file.")` when decoding fails or the file is empty, and `AudioError("That clip is silent or too short to match.")` when energy is below `1e-6` or fewer than 2 frames survive.
  - `hashing.pack_hash(anchor_bin: int, target_bin: int, delta: int) -> int` = `anchor_bin << 14 | target_bin << 3 | delta`.
  - `hashing.create_hashes(fingerprint, tag_range: int = 5) -> list[tuple[int, int]]`: `(packed_hash, anchor_frame)`, same pairing as today's `matcher.create_hashes`.
  - `conftest.make_song(seed: int, seconds: float = 12.0) -> np.ndarray`: float32 at 8192 Hz, a sequence of 0.25 s sine tones whose frequencies come from `np.random.default_rng(seed).uniform(300, 3900)`.
  - `conftest.write_wav(tmp_path, samples, name, sr=8192, channels=1) -> Path` using `soundfile`.

- [ ] **Step 1: Write the failing tests**

```python
def test_tone_maps_to_expected_bin(tmp_path):
    t = np.arange(8192 * 3) / 8192
    path = write_wav(tmp_path, np.sin(2 * np.pi * 1000 * t).astype("float32"), "tone.wav")
    fp = extract_fingerprint(path)
    assert len(fp) > 40 and {b for _, b in fp[2:-2]} == {250}   # 1000 Hz / 4 Hz per bin

def test_silence_raises(tmp_path):
    with pytest.raises(AudioError, match="silent or too short"):
        extract_fingerprint(write_wav(tmp_path, np.zeros(8192, "float32"), "s.wav"))

def test_garbage_and_empty_raise(tmp_path):
    for data in (b"", b"not audio at all" * 50):
        p = tmp_path / "x.bin"; p.write_bytes(data)
        with pytest.raises(AudioError, match="Could not read"):
            extract_fingerprint(p)

def test_pack_hash_is_unique_and_small():
    assert pack_hash(250, 251, 1) == 250 << 14 | 251 << 3 | 1
    assert pack_hash(1024, 1024, 4) < 2**31
    assert pack_hash(1, 2, 3) != pack_hash(2, 1, 3)

def test_create_hashes_pairs_next_four():
    fp = [(i, 100 + i) for i in range(10)]
    hashes = create_hashes(fp)
    assert len(hashes) == 4 * 6 + 3 + 2 + 1
    assert hashes[0] == (pack_hash(100, 101, 1), 0)
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_fingerprint.py -v`. Expected: FAIL (import errors).
- [ ] **Step 3: Implement.** Keep the STFT code; return bin indices instead of frequencies; replace every `print` with `logger.debug`; wrap `librosa.load` so any decode exception becomes `AudioError`.
- [ ] **Step 4: Run** again. Expected: 5 passed.
- [ ] **Step 5: Commit** `git commit -am "feat(backend): bin fingerprints, packed hashes, audio errors"` (add the new files first).

---

### Task 3: Catalogue storage

**Files:**
- Create: `backend/models/schemas.py`, `backend/tests/test_catalogue.py`
- Modify: `backend/models/database.py`, `backend/tests/conftest.py`
- Delete: `backend/models/songs.py`, `backend/models/tunes.py`

**Interfaces:**
- Produces `models.database`:
  - `class Catalogue: __init__(self, db)` over collections `tunes` and `hashes`.
  - `setup_indexes() -> None`: `tunes.tune_id` unique; `hashes.hash`; `hashes.tune_id`.
  - `count() -> int`
  - `list_songs() -> list[dict]`: song dicts sorted by name, case-insensitive.
  - `get_songs(ids: list[str]) -> dict[str, dict]`
  - `exists(name: str, artist: str) -> bool`: case-insensitive, whitespace-trimmed.
  - `add_song(name, artist, hashes: list[tuple[int, int]], url=None, image=None) -> dict`: inserts hash docs `{"tune_id", "hash", "offset"}` first and the tune doc last; if anything fails, deletes that `tune_id`'s hashes and re-raises.
  - `delete_song(song_id: str) -> bool`: removes the tune and its hashes; False when unknown.
  - `find_hashes(hash_values: list[int]) -> Iterator[dict]`: de-duplicates, queries with `$in` in chunks of 1000, yields `{"tune_id", "hash", "offset"}`.
  - `connect(settings) -> Catalogue`
- Produces `models.schemas` (pydantic): `Song(id, name, artist, url: str | None, image: str | None)`, `Match(Song)` plus `score: int`, `MatchResponse(matches: list[Match], confident: bool, query_hashes: int)`, `SongList(songs: list[Song], max_songs: int)`.
- Produces fixture `catalogue`: `Catalogue(mongomock.MongoClient().db)` with `setup_indexes()` called.

- [ ] **Step 1: Write the failing tests**

```python
def test_add_list_and_shape(catalogue):
    song = catalogue.add_song("Paper Lanterns", "Mira Solano", [(5, 0), (6, 1)], url="https://x.example/s")
    assert set(song) == {"id", "name", "artist", "url", "image"} and song["image"] is None
    assert catalogue.count() == 1 and catalogue.list_songs() == [song]

def test_find_hashes_batches_and_dedupes(catalogue):
    a = catalogue.add_song("A", "x", [(h, h) for h in range(2500)])
    rows = list(catalogue.find_hashes(list(range(2500)) * 2))
    assert len(rows) == 2500 and {r["tune_id"] for r in rows} == {a["id"]}
    assert set(rows[0]) >= {"tune_id", "hash", "offset"}

def test_delete_removes_hashes(catalogue):
    a = catalogue.add_song("A", "x", [(1, 0)])
    assert catalogue.delete_song(a["id"]) is True
    assert catalogue.count() == 0 and list(catalogue.find_hashes([1])) == []
    assert catalogue.delete_song("nope") is False

def test_exists_ignores_case_and_spaces(catalogue):
    catalogue.add_song("Paper Lanterns", "Mira Solano", [(1, 0)])
    assert catalogue.exists("  paper lanterns ", "MIRA SOLANO")
    assert not catalogue.exists("Paper Lanterns", "Someone Else")
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_catalogue.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `Catalogue`, `connect`, `schemas.py`; delete the two unused model files; point the `client` fixture at the `catalogue` fixture.
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: all pass.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat(backend): catalogue storage with batched hash lookup"`

---

### Task 4: Ranking matches

**Files:**
- Modify: `backend/audio_processing/matcher.py`
- Test: `backend/tests/test_matcher.py`

**Interfaces:**
- Consumes: hash tuples from `create_hashes`; a lookup shaped like `Catalogue.find_hashes`.
- Produces: `matcher.rank_matches(audio_hashes: list[tuple[int, int]], find_hashes: Callable[[list[int]], Iterable[Mapping]], top_n: int = 3) -> list[tuple[str, int]]`: `(tune_id, score)` best first, ties broken by `tune_id`. `matcher.py` no longer imports the database.

- [ ] **Step 1: Write the failing tests** (the lookup is a plain function over a list of row dicts)

```python
def lookup(rows):
    return lambda values: [r for r in rows if r["hash"] in set(values)]

def test_ranks_by_aligned_offsets_not_raw_count():
    rows = [{"tune_id": "a", "hash": h, "offset": 100 + h} for h in range(10)]      # aligned
    rows += [{"tune_id": "b", "hash": h, "offset": 7 * h} for h in range(10)] * 2   # scattered
    ranked = rank_matches([(h, h) for h in range(10)], lookup(rows))
    assert ranked[0] == ("a", 10) and ranked[1][0] == "b" and ranked[1][1] < 10

def test_repeated_query_hash_pairs_with_every_offset():
    rows = [{"tune_id": "a", "hash": 9, "offset": 50}, {"tune_id": "a", "hash": 9, "offset": 51}]
    assert rank_matches([(9, 0), (9, 1)], lookup(rows)) == [("a", 2)]

def test_top_n_and_empty():
    rows = [{"tune_id": t, "hash": 1, "offset": 0} for t in "abcd"]
    assert len(rank_matches([(1, 0)], lookup(rows))) == 3
    assert rank_matches([(1, 0)], lookup([])) == []
    assert rank_matches([], lookup(rows)) == []
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_matcher.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement `rank_matches`.** Build `hash -> [query offsets]` first, call `find_hashes` once with the unique hashes, and for each returned row add `row["offset"] - q` for every query offset `q` of that hash to the tune's `Counter`. A tune's score is its counter's largest count.
- [ ] **Step 4: Run** again. Expected: 3 passed.
- [ ] **Step 5: Commit** `git commit -am "feat(backend): rank top matches by aligned offsets"`

---

### Task 5: Public routes: `/match` and `/songs`

**Files:**
- Create: `backend/security.py`, `backend/uploads.py`, `backend/tests/test_public_routes.py`
- Modify: `backend/routes/songs.py`, `backend/main.py`, `backend/tests/conftest.py`

**Interfaces:**
- Consumes: `extract_fingerprint`, `create_hashes`, `rank_matches`, `Catalogue`, `Settings`, schemas.
- Produces:
  - `security.RateLimiter(limit: int, window_seconds: float, clock=time.monotonic)` with `allow(key: str) -> bool` (sliding window; records the hit when it returns True).
  - `security.client_address(request) -> str`: first entry of `X-Forwarded-For` when present, else `request.client.host`.
  - `uploads.temp_audio(file: UploadFile, max_bytes: int)`: context manager yielding a `Path` to a temp file with a generated name; copies in 1 MB chunks; raises `HTTPException(413, "That file is too large. The limit is N MB.")` past `max_bytes`; always deletes the file on exit.
  - `POST /match` (multipart field `file`) -> `MatchResponse`; `GET /songs` -> `SongList`. Both handlers are plain `def`, so FastAPI runs them in its threadpool.
  - `app.state.match_limiter = RateLimiter(settings.match_rate_limit, 60)`.
  - Fixture `indexed(catalogue, tmp_path)`: adds four songs from `make_song(seed)` for seeds 1 to 4, named `"Song 1"` to `"Song 4"`, and returns `{seed: song}`. Helper `clip(seed, start=3.1, seconds=6.0)` returns the matching slice of `make_song(seed)`; `wav_bytes(samples, sr=8192, channels=1)` returns an in-memory WAV.

- [ ] **Step 1: Write the failing tests**

```python
def post(client, data, name="clip.wav"):
    return client.post("/match", files={"file": (name, data, "audio/wav")})

def test_match_ranks_right_song_first(client, indexed):
    body = post(client, wav_bytes(clip(2))).json()
    assert set(body) == {"matches", "confident", "query_hashes"}
    assert body["matches"][0]["id"] == indexed[2]["id"] and body["confident"] is True
    assert len(body["matches"]) <= 3 and body["query_hashes"] > 0
    assert set(body["matches"][0]) == {"id", "name", "artist", "url", "image", "score"}
    scores = [m["score"] for m in body["matches"]]
    assert scores == sorted(scores, reverse=True)

def test_stereo_44k_clip_matches_the_same(client, indexed):
    stereo = resample_stereo(clip(3), 44100)          # helper in conftest via librosa.resample
    assert post(client, wav_bytes(stereo, sr=44100, channels=2)).json()["matches"][0]["id"] == indexed[3]["id"]

def test_only_first_20_seconds_are_read(client, indexed):
    # 6 s of song 1, 15 s of silence, then all 12 s of song 2: song 2 would win if the whole file were read
    long = np.concatenate([clip(1), np.zeros(8192 * 15, "float32"), make_song(2)])
    assert post(client, wav_bytes(long)).json()["matches"][0]["id"] == indexed[1]["id"]

def test_unknown_audio_is_not_confident(client, indexed):
    body = post(client, wav_bytes(make_song(99)[:8192 * 6])).json()
    assert body["confident"] is False

def test_empty_catalogue_gives_no_matches(client):
    assert post(client, wav_bytes(clip(1))).json() == {"matches": [], "confident": False,
                                                        "query_hashes": ANY_POSITIVE}

@pytest.mark.parametrize("data", [b"", b"junk" * 100, wav_bytes(np.zeros(8192, "float32")),
                                   wav_bytes(make_song(1)[:400])])
def test_bad_empty_silent_or_tiny_audio_is_400(client, data):
    r = post(client, data)
    assert r.status_code == 400 and isinstance(r.json()["detail"], str)

def test_oversize_is_413(client_with, indexed):
    c = client_with(match_max_bytes=1000)
    assert post(c, wav_bytes(clip(1))).status_code == 413

def test_rate_limit_is_429(client_with):
    c = client_with(match_rate_limit=2)
    assert [post(c, wav_bytes(clip(1))).status_code for _ in range(3)] == [200, 200, 429]

def test_songs_lists_catalogue_without_mongo_ids(client, indexed):
    body = client.get("/songs").json()
    assert body["max_songs"] == 20 and len(body["songs"]) == 4
    assert all(set(s) == {"id", "name", "artist", "url", "image"} for s in body["songs"])

def test_temp_file_removed(client, indexed, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    post(client, wav_bytes(clip(1))); post(client, b"junk")
    assert list(tmp_path.iterdir()) == []
```

`client_with` is a fixture returning a function `(**overrides) -> TestClient` that builds a client from `dataclasses.replace(settings, **overrides)` over the same `catalogue` fixture; `ANY_POSITIVE` compares equal to any int above 0. Write both in `conftest.py`.

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_public_routes.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** `/match`: rate-limit by `client_address` (429, `"Too many tries. Wait a minute and try again."`), `temp_audio` with `match_max_bytes`, `extract_fingerprint(path, duration=settings.match_seconds)`, `AudioError` -> 400 with its message, `create_hashes`, `rank_matches(..., catalogue.find_hashes)`, `catalogue.get_songs` for the ids, `confident = bool(matches) and matches[0].score >= settings.match_min_score`.
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: all pass. If `test_match_ranks_right_song_first` shows the right song first but `confident` False, the synthetic clip scores below 20: lengthen `clip` to 8 seconds rather than lowering the default.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat(backend): /match top 3 with scores, /songs, limits"`

---

### Task 6: Admin routes

**Files:**
- Create: `backend/routes/admin.py`, `backend/tests/test_admin_routes.py`
- Modify: `backend/security.py`, `backend/main.py`

**Interfaces:**
- Consumes: `temp_audio`, `Catalogue`, `RateLimiter`, `client_address`, fingerprint and hashing.
- Produces:
  - `security.require_admin(request: Request) -> None`: FastAPI dependency. Compares the `X-Admin-Password` header with `settings.admin_password` using `hmac.compare_digest`. On mismatch records a failure in `app.state.admin_limiter` (`RateLimiter(settings.admin_fail_limit, 900)`) and raises 401 `"Wrong admin password."`; once the limiter refuses, raises 429 before comparing.
  - `GET /admin/verify` -> 204.
  - `POST /upload` (multipart: `file`, `title`, `artist` required; `url`, `image` optional) -> 201 `Song`.
  - `DELETE /songs/{song_id}` -> 204, or 404 `"No such song."`.
  - `create_app` includes the admin router only when `settings.admin_password` is set, and logs a warning otherwise.

- [ ] **Step 1: Write the failing tests** (`PW = {"X-Admin-Password": "test-admin-pw"}`; `song_form(seed, **fields)` builds the multipart body from `make_song(seed)`)

```python
def test_admin_requires_password(client):
    assert client.get("/admin/verify").status_code == 401
    assert client.get("/admin/verify", headers={"X-Admin-Password": "nope"}).status_code == 401
    assert client.get("/admin/verify", headers=PW).status_code == 204
    assert client.post("/upload", **song_form(1)).status_code == 401
    assert client.delete("/songs/x").status_code == 401

def test_repeated_wrong_passwords_are_429(client_with):
    c, bad = client_with(admin_fail_limit=2), {"X-Admin-Password": "nope"}
    assert [c.get("/admin/verify", headers=bad).status_code for _ in range(3)] == [401, 401, 429]

def test_admin_routes_absent_without_password(client_with):
    c = client_with(admin_password=None)
    assert c.get("/admin/verify", headers=PW).status_code == 404
    assert c.post("/upload", headers=PW, **song_form(1)).status_code == 404

def test_upload_adds_song_then_matchable(client):
    r = client.post("/upload", headers=PW, **song_form(1, title="Night Market", artist="Juno Okafor"))
    assert r.status_code == 201 and r.json()["name"] == "Night Market" and r.json()["url"] is None
    assert [s["name"] for s in client.get("/songs").json()["songs"]] == ["Night Market"]

def test_title_and_artist_required(client):
    assert client.post("/upload", headers=PW, **song_form(1, title=None)).status_code == 422
    assert client.post("/upload", headers=PW, **song_form(1, artist="   ")).status_code == 422

def test_duplicate_song_is_409(client):
    client.post("/upload", headers=PW, **song_form(1, title="A", artist="B"))
    assert client.post("/upload", headers=PW, **song_form(2, title=" a ", artist="b")).status_code == 409

@pytest.mark.parametrize("field", ["url", "image"])
def test_non_http_links_are_422(client, field):
    r = client.post("/upload", headers=PW, **song_form(1, **{field: "javascript:alert(1)"}))
    assert r.status_code == 422

def test_full_catalogue_is_409(client_with):
    c = client_with(max_songs=1)
    c.post("/upload", headers=PW, **song_form(1, title="A", artist="B"))
    r = c.post("/upload", headers=PW, **song_form(2, title="C", artist="D"))
    assert r.status_code == 409 and "full" in r.json()["detail"]

def test_oversize_upload_is_413(client_with):
    c = client_with(upload_max_bytes=1000)
    assert c.post("/upload", headers=PW, **song_form(1, title="A", artist="B")).status_code == 413

def test_bad_audio_upload_is_400_and_adds_nothing(client):
    r = client.post("/upload", headers=PW, files={"file": ("x.mp3", b"junk", "audio/mpeg")},
                    data={"title": "A", "artist": "B"})
    assert r.status_code == 400 and client.get("/songs").json()["songs"] == []

def test_delete(client):
    sid = client.post("/upload", headers=PW, **song_form(1, title="A", artist="B")).json()["id"]
    assert client.delete(f"/songs/{sid}", headers=PW).status_code == 204
    assert client.delete(f"/songs/{sid}", headers=PW).status_code == 404
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_admin_routes.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Order of checks in `/upload`: admin, trimmed `title`/`artist` non-empty (422), `url`/`image` blank or starting `http://` or `https://` (422), `catalogue.count() >= max_songs` -> 409 `"The catalogue is full (20 songs). Remove a song first."` with the real limit, `catalogue.exists` -> 409 `"That song is already in the catalogue."`, then `temp_audio` with `upload_max_bytes`, full-length fingerprint, `add_song`.
- [ ] **Step 4: Run** `.venv/bin/pytest -v`. Expected: all pass.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat(backend): password-protected upload, delete and verify"`

---

### Task 7: Container, browser formats and memory

**Files:**
- Create: `backend/Dockerfile`, `backend/.dockerignore`, `backend/.env.example`, `backend/tests/test_browser_formats.py`
- Modify: `docker-compose.yml`, `backend/main.py`

**Interfaces:**
- Produces: an image that serves on `${PORT:-8000}`; compose service `api` (build `./backend`, `env_file: backend/.env`, `MONGODB_URI=mongodb://mongo:27017`, port `8000:8000`, `mem_limit: 512m`, depends on `mongo`).

- [ ] **Step 1: Write the failing test** (skipped when `shutil.which("ffmpeg")` is None)

```python
@pytest.mark.parametrize("args,ext", [(["-c:a", "libopus", "-b:a", "32k"], "webm"),
                                      (["-c:a", "aac", "-b:a", "64k"], "mp4")])
def test_browser_recording_formats_match(client, indexed, tmp_path, args, ext):
    src = write_wav(tmp_path, clip(2, seconds=8.0), "c.wav", sr=8192)
    out = tmp_path / f"c.{ext}"
    subprocess.run(["ffmpeg", "-y", "-i", src, *args, out], check=True, capture_output=True)
    body = client.post("/match", files={"file": ("blob", out.read_bytes(), "application/octet-stream")}).json()
    assert body["matches"][0]["id"] == indexed[2]["id"]
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_browser_formats.py -v`. Expected: PASS already if decoding works through ffmpeg, FAIL otherwise. If it fails, make `extract_fingerprint` convert through `ffmpeg -i <path> -ac 1 -ar 8192 -f wav` to a second temp file before `librosa.load` whenever `soundfile` cannot open the input.
- [ ] **Step 3: Write the Dockerfile.** `python:3.12-slim`; `apt-get install -y --no-install-recommends ffmpeg libsndfile1`; install `requirements.txt`; copy the app; run as a non-root user; `ENV NUMBA_CACHE_DIR=/tmp/numba`; `CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]`. `.dockerignore`: `.venv`, `tests`, `__pycache__`, `.env`, `uploads`. In the lifespan, `import librosa` once so the first request does not pay the import.
- [ ] **Step 4: Write `backend/.env.example`** with every variable from Global Constraints and placeholder values, then `cp .env.example .env` and set a local `ADMIN_PASSWORD` in `.env` (ignored by git).
- [ ] **Step 5: Verify under the Render memory limit**

```bash
docker compose up --build -d
curl -s localhost:8000/health
```

Expected: `{"status":"ok"}`. Upload one real-length audio file through `/upload` with curl and the local password, send a 10 second clip to `/match`, then:

```bash
docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'
```

Expected: the `api` container stays under 400 MiB and was not OOM-killed (`docker inspect -f '{{.State.OOMKilled}}'` is `false`). Record the number in the commit message. If it does not fit, stop and report: the fallback is replacing librosa with `scipy.signal.stft` plus ffmpeg decoding, which keeps every interface in this plan.

- [ ] **Step 6: Commit** `git add -A && git commit -m "feat(backend): Docker image, browser formats, memory check (NNN MiB)"`

---

### Task 8: Automated mic test script

**Files:**
- Create: `backend/scripts/mic_test.py`, `backend/tests/test_mic_script.py`

**Interfaces:**
- Consumes: `extract_fingerprint`, `create_hashes`, `rank_matches`. No database: the script indexes into a plain dict and passes a lookup function.
- Produces: `python scripts/mic_test.py --songs DIR [--outside DIR] [--seconds 10]` printing a Markdown report. Importable pieces: `STEPS: list[tuple[str, list[str]]]` (name, ffmpeg audio-filter and codec args, cumulative), `make_clip(src: Path, dst: Path, start: float, seconds: float, ffmpeg_args: list[str]) -> None`, `run(songs: list[Path], outside: list[Path], seconds: float) -> dict`.

The steps, in order, each adding to the previous:
1. `clean`: `-ss <middle + 0.137> -t <seconds>` only.
2. `opus`: encode `libopus` 32k into webm.
3. `band`: `highpass=f=300,lowpass=f=3400`.
4. `noise`: mix pink noise (`anoisesrc=color=pink`) 20 dB below the clip.
5. `echo`: `aecho=0.8:0.9:60|120:0.4|0.3`.

`run` returns, per step: `hits` (right song ranked first), `total`, `median_top`, `median_runner_up`; plus `outside_max_top` per step when `--outside` is given. The report ends with the line `Suggested MATCH_MIN_SCORE: N`, where N is halfway between the highest outside top score and the lowest correct top score in the `echo` step, or `no clean separation` when they overlap.

- [ ] **Step 1: Write the failing test** (skipped without ffmpeg)

```python
def test_run_on_generated_songs(tmp_path):
    songs = [write_wav(tmp_path, make_song(s, seconds=30), f"song{s}.wav") for s in (1, 2, 3)]
    outside = [write_wav(tmp_path, make_song(9, seconds=30), "other.wav")]
    report = run(songs, outside, seconds=10)
    assert [name for name, _ in STEPS] == ["clean", "opus", "band", "noise", "echo"]
    assert report["clean"]["hits"] == report["clean"]["total"] == 3
    assert report["clean"]["outside_max_top"] < report["clean"]["median_top"]
```

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_mic_script.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the script.
- [ ] **Step 4: Run** again. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat(backend): repeatable degraded-clip mic test"`

---

### Task 9: Frontend foundation: tokens, API client, state logic

**Files:**
- Create: `frontend/.env.example`, `frontend/lib/api.mjs`, `frontend/lib/listen-state.mjs`, `frontend/lib/recorder.mjs`, `frontend/lib/api.test.mjs`, `frontend/lib/listen-state.test.mjs`, `frontend/lib/recorder.test.mjs`, `frontend/app/icon.svg`, `frontend/app/not-found.js`
- Modify: `frontend/package.json`, `frontend/.gitignore`, `frontend/app/globals.css`, `frontend/app/layout.js`
- Delete: `frontend/public/*.svg`, `frontend/app/favicon.ico`

**Interfaces:**
- Produces `lib/api.mjs`:
  - `API_URL` = `process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"`.
  - `class ApiError extends Error` with `status` and `detail`. A failed `fetch` (no response) throws `ApiError` with `status: 0`.
  - `getHealth()`, `listSongs()` -> `{songs, max_songs}`, `matchAudio(blob)` -> `{matches, confident, query_hashes}`, `verifyAdmin(password)`, `uploadSong(password, {file, title, artist, url, image})`, `deleteSong(password, id)`. Each takes an optional last argument `fetchImpl` for tests.
  - `withWake(fn, {onWaking, maxWaitMs = 90000, intervalMs = 5000, sleep} = {})`: runs `fn`; on `ApiError` with status 0, 502, 503 or 504 calls `onWaking()` once, waits `intervalMs`, retries until `maxWaitMs`, then rethrows. Any other error is rethrown at once.
- Produces `lib/listen-state.mjs`:
  - `initialState = {view: "idle"}`.
  - `reduce(state, event) -> state`. Events: `{type: "listen"}` -> `requesting`; `{type: "recordingStarted", seconds}` -> `listening` with `secondsLeft`; `{type: "tick", secondsLeft}`; `{type: "cancel"}` -> `idle`; `{type: "recorded"}` and `{type: "fileChosen"}` -> `matching`; `{type: "waking"}` -> `waking`; `{type: "matched", response}` -> `viewForResponse(response)` with `response` attached; `{type: "failed", error}` -> `error` with `kind: errorKind(error)`; `{type: "reset"}` -> `idle`.
  - `viewForResponse(response)`: `"nothing"` when `matches` is empty, `"result"` when `confident`, else `"notConfident"`.
  - `errorKind(error)`: `"micBlocked"` for a `NotAllowedError` or `NotFoundError` DOMException name, `"rateLimited"` for 429, `"tooLarge"` for 413, `"badAudio"` for 400, otherwise `"unreachable"`.
  - `barScale(score, bestScore) -> number` between 0 and 1, never below 0.02 for a score above 0.
- Produces `lib/recorder.mjs`:
  - `pickMimeType(isSupported) -> string`: first supported of `"audio/webm;codecs=opus"`, `"audio/mp4"`, else `""`.
  - `MIC_CONSTRAINTS = {audio: {echoCancellation: false, noiseSuppression: false, autoGainControl: false}}`. Voice processing must be off or music is mangled.
  - `recordClip({seconds = 10, onTick, signal}) -> Promise<Blob>`: rejects with the browser's error when permission is refused, and with an `AbortError` when `signal` aborts; always stops the microphone tracks.
- Produces in `globals.css`: light and dark tokens (values in the mockup's `<style>`), switched by `prefers-color-scheme`, and one class per named text style used in the mockup.
- `layout.js` metadata: title `"TuneSeek"`, description `"Play a song and see the three closest matches in the TuneSeek catalogue."`, Open Graph title and description. Body font is Geist (the scaffold's `Arial` rule is removed).

- [ ] **Step 1: Upgrade and add dependencies**

```bash
cd frontend
npm install next@15 eslint-config-next@15 @phosphor-icons/react
npm audit --omit=dev
```

Expected: `next` resolves to the newest 15.x and audit reports no high or critical issue in `next`. Add `"test": "node --test lib/"` to `package.json` scripts, and `!.env.example` after `.env*` in `.gitignore`. `.env.example` holds `NEXT_PUBLIC_API_URL=http://localhost:8000`.

- [ ] **Step 2: Write the failing tests**

```js
// listen-state.test.mjs
test("response maps to the right view", () => {
  assert.equal(viewForResponse({matches: [], confident: false}), "nothing");
  assert.equal(viewForResponse({matches: [{score: 214}], confident: true}), "result");
  assert.equal(viewForResponse({matches: [{score: 9}], confident: false}), "notConfident");
});
test("listen flow", () => {
  let s = reduce(initialState, {type: "listen"});
  s = reduce(s, {type: "recordingStarted", seconds: 10});
  assert.deepEqual(s, {view: "listening", secondsLeft: 10});
  assert.equal(reduce(s, {type: "cancel"}).view, "idle");
  s = reduce(reduce(s, {type: "recorded"}), {type: "waking"});
  assert.equal(s.view, "waking");
  assert.equal(reduce(s, {type: "matched", response: {matches: [], confident: false}}).view, "nothing");
});
test("error kinds", () => {
  assert.equal(errorKind({name: "NotAllowedError"}), "micBlocked");
  assert.equal(errorKind(new ApiError(429, "x")), "rateLimited");
  assert.equal(errorKind(new ApiError(413, "x")), "tooLarge");
  assert.equal(errorKind(new ApiError(400, "x")), "badAudio");
  assert.equal(errorKind(new ApiError(0, "x")), "unreachable");
});
test("bar scale", () => {
  assert.equal(barScale(214, 214), 1);
  assert.ok(Math.abs(barScale(31, 214) - 0.145) < 0.001);
  assert.equal(barScale(1, 1000), 0.02);
  assert.equal(barScale(0, 214), 0);
});

// api.test.mjs
test("withWake retries while the backend wakes, then succeeds", async () => {
  let calls = 0, waking = 0;
  const out = await withWake(async () => { if (++calls < 3) throw new ApiError(calls === 1 ? 0 : 503, "x"); return "ok"; },
    {onWaking: () => waking++, sleep: async () => {}});
  assert.deepEqual([out, calls, waking], ["ok", 3, 1]);
});
test("withWake gives up after maxWaitMs and rethrows", async () => {
  await assert.rejects(withWake(async () => { throw new ApiError(0, "down"); },
    {maxWaitMs: 10000, intervalMs: 5000, sleep: async () => {}}), {status: 0});
});
test("withWake does not retry a 400", async () => {
  let calls = 0;
  await assert.rejects(withWake(async () => { calls++; throw new ApiError(400, "bad"); }, {sleep: async () => {}}));
  assert.equal(calls, 1);
});
test("matchAudio posts the blob as multipart field file and surfaces detail", async () => {
  const seen = {};
  const ok = async (url, init) => { seen.url = url; seen.body = init.body;
    return new Response(JSON.stringify({matches: [], confident: false, query_hashes: 3}), {status: 200}); };
  assert.equal((await matchAudio(new Blob(["x"]), ok)).query_hashes, 3);
  assert.ok(seen.url.endsWith("/match") && seen.body.get("file") instanceof Blob);
  const bad = async () => new Response(JSON.stringify({detail: "That clip is silent or too short to match."}), {status: 400});
  await assert.rejects(matchAudio(new Blob(["x"]), bad), {status: 400, detail: "That clip is silent or too short to match."});
});
test("admin calls send the password header", async () => {
  let header;
  await verifyAdmin("pw", async (_u, init) => { header = init.headers["X-Admin-Password"]; return new Response(null, {status: 204}); });
  assert.equal(header, "pw");
});

// recorder.test.mjs
test("pickMimeType prefers opus, falls back to mp4, then empty", () => {
  assert.equal(pickMimeType(() => true), "audio/webm;codecs=opus");
  assert.equal(pickMimeType((t) => t === "audio/mp4"), "audio/mp4");
  assert.equal(pickMimeType(() => false), "");
});
```

- [ ] **Step 3: Run** `npm test`. Expected: FAIL (modules missing).
- [ ] **Step 4: Implement** the three modules, `globals.css`, `layout.js`, a plain `not-found.js` (heading "Page not found", a link back to `/`), and `icon.svg` (the accent-coloured music notes mark).
- [ ] **Step 5: Run** `npm test && npm run lint`. Expected: all tests pass, no lint errors.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat(frontend): tokens, API client, listen state, recorder"`

---

### Task 10: Listen page

**Files:**
- Create: `frontend/components/ListenControl.js`, `frontend/components/ResultList.js`, `frontend/components/Notice.js`, `frontend/components/CatalogueList.js`
- Modify: `frontend/app/page.js`

**Interfaces:**
- Consumes: everything from Task 9.
- Produces: the page at `/`, matching mockup frames 1 to 6.
  - `ListenControl({state, onListen, onCancel})`: the 128 px round control; shows the microphone when idle, the countdown and two pulse rings when listening.
  - `ResultList({response, emphasise})`: up to 3 rows (rank, cover, title, artist, score in Geist Mono, bar scaled with `barScale`); when `emphasise`, the first row gets the accent border, the "Best match" badge and, if `url` is set, "Open song" opening in a new tab with `rel="noopener noreferrer"`. Covers are plain `<img>` with `alt=""`, falling back to the placeholder on error or when `image` is null.
  - `Notice({icon, title, children})`: the bordered message card.
  - `CatalogueList({songs})`: the list opened by "N songs in the catalogue", rendered inline below the link with `aria-expanded` on the link.

Behaviour the mockup does not show:
- On mount: `withWake(getHealth, ...)` and `listSongs()`; the catalogue line reads "N songs in the catalogue" or, at zero, "The catalogue is empty".
- "or choose an audio file" opens a file picker (`accept="audio/*"`), and the whole page accepts a dropped audio file.
- Choosing or dropping a file larger than 10 MB never uploads; it shows `Notice` "That file is over 10 MB" / "Choose a shorter clip."
- Views map to: `matching` -> frame 3 skeleton; `waking` -> frame 3 with heading "Waking the server" and caption "This can take up to a minute."; `result` -> frame 4; `notConfident` -> frame 5; `nothing` -> `Notice` "No song in the catalogue shares anything with that clip" / "Try again closer to the speaker."; error `micBlocked` -> frame 6; `rateLimited` -> "Too many tries" / "Wait a minute and try again."; `badAudio` and `tooLarge` -> the backend's `detail`; `unreachable` -> "The server is not responding" / "Check your connection and try again."
- The score note reads "Score counts the fingerprint hashes that line up in time with each song. This clip had N." with `query_hashes` formatted by `toLocaleString()`.
- Under the catalogue line, one caption: "Clips are sent to the server for matching and deleted right after."
- Result changes are announced through an `aria-live="polite"` region; the Listen control is a `<button>` with an accessible name.

- [ ] **Step 1: Build the components and page** against the mockup.
- [ ] **Step 2: Verify build and lint**

Run: `npm run lint && npm run build`
Expected: both succeed with no warnings about `<img>` being unhandled (disable `@next/next/no-img-element` for the cover line only).

- [ ] **Step 3: Verify in a browser.** `docker compose up -d` (backend and MongoDB), `npm run dev`, open `http://localhost:3000`.
  - With an empty catalogue, the catalogue line says so.
  - Add one real audio file with curl through `/upload`. Choose that same file on the page: frame 4 appears with it ranked first and a score.
  - Choose a text file renamed `.mp3`: the backend's 400 message appears in a `Notice`.
  - `docker compose stop api`, choose a file: the waking state appears; `docker compose start api` within a minute: the result appears without another click.
  - At 390 px width: no horizontal scroll, the Listen control is in the first screen. Toggle the system dark setting: colours follow.
  - Tab through the page: every control shows a focus ring.
- [ ] **Step 4: Commit** `git add -A && git commit -m "feat(frontend): listen page with top 3 results"`

---

### Task 11: Admin page

**Files:**
- Create: `frontend/app/admin/page.js`, `frontend/components/admin/AdminGate.js`, `frontend/components/admin/AddSongForm.js`, `frontend/components/admin/SongList.js`

**Interfaces:**
- Consumes: `verifyAdmin`, `uploadSong`, `deleteSong`, `listSongs`, `withWake`, `Notice`.
- Produces: the page at `/admin`, matching mockup frames 7 and 8. Not linked from `/`. `export const metadata = {robots: {index: false}}` via a small server wrapper or layout.
  - `AdminGate({onUnlock})`: password field and "Unlock". The password is kept in `sessionStorage` under `tuneseek-admin` and re-verified on load; a 401 clears it and shows "Wrong admin password." inline; a 429 shows "Too many wrong tries. Wait 15 minutes."; a 404 shows "Admin access is not set up on the server."
  - `AddSongForm({password, full, onAdded})`: file, title, artist, optional song link, optional cover image link. Client checks: file chosen, title and artist non-empty, file at most 30 MB, links blank or starting `http://` or `https://`. While sending, the button is disabled and reads "Adding song"; a caption says "Fingerprinting can take up to a minute." On success the form clears and a calm inline line reads `Added "<title>"`. Backend `detail` text is shown inline on failure. When `full`, the form is replaced by `Notice` "The catalogue is full" / "Remove a song to add another."
  - `SongList({songs, password, onRemoved})`: each row has a trash button that turns into inline "Remove" and "Cancel" buttons; no browser dialog.
  - The header meter reads "N of MAX songs" from `listSongs()` and scales its bar with `transform`.

- [ ] **Step 1: Build the page and components** against the mockup.
- [ ] **Step 2: Verify build and lint.** Run: `npm run lint && npm run build`. Expected: both succeed.
- [ ] **Step 3: Verify in a browser** at `http://localhost:3000/admin` with the local `.env` password.
  - A wrong password shows the inline error and stays locked.
  - Unlock, add a song with only file, title and artist: it appears in the list and the meter increases.
  - Add the same title and artist again: the 409 message appears inline.
  - Put `javascript:alert(1)` in the song link: blocked before sending.
  - Remove a song through the two-step control: it disappears and the meter decreases.
  - Reload the tab: still unlocked. Open a new tab: locked.
- [ ] **Step 4: Commit** `git add -A && git commit -m "feat(frontend): admin page to add and remove songs"`

---

### Task 12: Mic test gate (owner takes part)

**Files:**
- Create: `docs/mic-test-results.md`

This task changes no product code. It decides whether the fingerprint is good enough to launch.

- [ ] **Step 1: Ask the owner** for a folder of the launch songs (ideally all 20) and a folder of a few songs that will not be in the catalogue. They stay outside the repo.
- [ ] **Step 2: Run the automated test**

```bash
cd backend && .venv/bin/python scripts/mic_test.py --songs <songs dir> --outside <outside dir>
```

Paste the report into `docs/mic-test-results.md`. Set `MATCH_MIN_SCORE` in `backend/.env` to the suggested value (keep 20 if there is no clean separation) and `docker compose up -d api`.

- [ ] **Step 3: Load the songs** through `/admin` on the local site.
- [ ] **Step 4: Owner's real microphone tries**, on the laptop at `http://localhost:3000`, playing from a separate speaker or phone. Record each try in the results file as: song played, ranked first (yes/no), marked confident (yes/no), top three scores.
  - 10 tries across different catalogue songs in a quiet room.
  - 3 tries with background noise (informational).
  - 3 tries with songs outside the catalogue.
- [ ] **Step 5: Decide.**
  - **Pass:** at least 8 of the 10 quiet tries ranked first and confident, and none of the outside songs confident. Adjust `MATCH_MIN_SCORE` if the tries show a better separating value, note the final value in the results file, and continue to Task 13.
  - **Fail:** stop. Report the numbers to the owner. The fingerprint upgrade (several peaks per frame, paired with a window ahead) is not part of this plan; it gets its own short plan, and only `extract_fingerprint` and `create_hashes` change.
- [ ] **Step 6: Commit** `git add docs/mic-test-results.md && git commit -m "docs: mic test results and chosen threshold"`

---

### Task 13: Deployment config, README and launch (owner signs in)

**Files:**
- Create: `render.yaml`
- Modify: `readme.md`

**Interfaces:**
- Produces `render.yaml`: one service: `type: web`, `name: tuneseek-api`, `runtime: docker`, `plan: free`, `rootDir: backend`, `healthCheckPath: /health`, env vars `MONGODB_URI`, `ADMIN_PASSWORD`, `ALLOWED_ORIGINS` with `sync: false`, and `MATCH_MIN_SCORE` (value from Task 12) and `MAX_SONGS` (`"20"`) with values.

- [ ] **Step 1: Write `render.yaml` and the README.** README sections: what it is; local development (`docker compose up`, `npm run dev`, tests for both halves); environment variables table; how matching and the score work in three sentences; deployment steps below; the mic test.
- [ ] **Step 2: Final local check**

```bash
cd backend && .venv/bin/pytest -q
cd ../frontend && npm test && npm run lint && npm run build
docker build -t tuneseek-api ../backend
```

Expected: all green. Commit: `git add -A && git commit -m "chore: Render blueprint and README"`.

- [ ] **Step 3: Stop and hand over to the owner.** Everything below needs their accounts and their go-ahead; nothing here is done unattended.
  1. Push the branch and merge it to `main` on GitHub.
  2. **MongoDB Atlas:** create a free cluster, a database user with a generated password, and network access from anywhere. Copy the connection string.
  3. **Render:** New, Blueprint, pick the repo. Set `MONGODB_URI`, a strong `ADMIN_PASSWORD`, and leave `ALLOWED_ORIGINS` as a placeholder. Wait for `/health` to answer.
  4. **Vercel:** import the repo with root directory `frontend`, set `NEXT_PUBLIC_API_URL` to the Render address, deploy.
  5. **Render again:** set `ALLOWED_ORIGINS` to the Vercel address exactly (scheme and host, no trailing slash) and redeploy.
  6. **Uptime monitor:** a free monitor requesting `<Render address>/health` every 5 minutes.
  7. **Domain (owner's request):** serve the site at `tuneseek.souravrane.com`. Add it to the Vercel project, create the DNS record Vercel shows where souravrane.com is managed, then add `https://tuneseek.souravrane.com` to `ALLOWED_ORIGINS` on Render. Use this address for the phone checks and for sharing.
- [ ] **Step 4: Check the live site before sharing it.**
  - `curl <Render address>/health` returns `{"status":"ok"}`; `curl -H "Origin: https://evil.example" -X OPTIONS -H "Access-Control-Request-Method: POST" <Render address>/match -i` shows no `access-control-allow-origin` header.
  - Load the launch songs through `/admin` on the live site.
  - Re-run a few laptop tries, then the same from a phone (iPhone Safari records mp4, Android Chrome records webm). Add the results to `docs/mic-test-results.md`. A phone result below the Task 12 pass bar is reported to the owner as a gate failure.
  - Re-check the threshold against the full catalogue and update `MATCH_MIN_SCORE` on Render if needed.
  - In Render's metrics, memory stays under 512 MB after an upload.
- [ ] **Step 5: Share the address.**
