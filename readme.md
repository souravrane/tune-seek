# TuneSeek

Play a song near your phone or laptop and TuneSeek shows the three closest matches in its catalogue, each with its score. A showcase of audio fingerprinting, kept to about 20 songs.

- `frontend/`: Next.js. The public listen page at `/` and the password-protected admin page at `/admin`.
- `backend/`: FastAPI, ffmpeg and MongoDB. Fingerprints audio and ranks matches.

## How matching works

The backend turns a clip into a spectrogram and keeps the strongest peaks in each part of the range a phone can play and hear (250 to 3800 Hz). Each peak is paired with the next few to make hashes, which are looked up in the catalogue. A song's score is the number of hashes that line up at one point in time: a real match lines up many, a coincidence only a few. Keeping many peaks matters because room echo and small speakers wipe out some of them.

Changing how fingerprints are made means adding every song again, because old and new ones do not match.

`confident` in the response means the best score reached `MATCH_MIN_SCORE`.

## Run it locally

You need Docker and Node 20.9 or newer.

```bash
cp backend/.env.example backend/.env    # then set ADMIN_PASSWORD
cp frontend/.env.example frontend/.env.local
docker compose up --build -d            # backend on :8000, MongoDB on :27017
cd frontend && npm install && npm run dev
```

Open http://localhost:3000, and http://localhost:3000/admin to add songs. If the frontend runs on another port, add that address to `ALLOWED_ORIGINS` in `backend/.env`.

## Tests

The backend tests need `ffmpeg` and [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/pytest
```

```bash
cd frontend
npm test && npm run lint && npm run build
```

After changing `requirements.in`, run `uv pip compile requirements.in -o requirements.txt --python-version 3.12`.

### The mic test

Measures matching on clips that get steadily worse (compressed, band limited, noisy, echoing, played in a room) and suggests a value for `MATCH_MIN_SCORE`. Nothing touches the database. By default the songs, and anything recorded, live in `~/Music/tuneseek`, outside the repository.

```bash
cd backend
.venv/bin/python scripts/record_tries.py    # macOS: record each song through the microphone, once
.venv/bin/python scripts/mic_test.py --songs ~/Music/tuneseek/songs --outside ~/Music/tuneseek/outside --recordings ~/Music/tuneseek/recordings
```

## Backend settings

| Variable | Default | Purpose |
|---|---|---|
| `MONGODB_URI` | `mongodb://localhost:27017` | Database address |
| `DB_NAME` | `tune_seek` | Database name |
| `ADMIN_PASSWORD` | none | Admin password. Without it the admin routes are switched off |
| `ALLOWED_ORIGINS` | `http://localhost:3000` | Frontend addresses allowed to call the backend, comma separated |
| `MATCH_MIN_SCORE` | `20` | Lowest score that counts as a confident match |
| `MAX_SONGS` | `20` | Catalogue limit |

The frontend needs only `NEXT_PUBLIC_API_URL`, the backend's address. It is built into the page, so redeploy after changing it.

Limits: 10 MB per clip and 10 tries a minute, 30 MB and 15 minutes per song, 5 wrong passwords per 15 minutes.

## Deploy on free tiers

What runs where, for later reference: [docs/cloud-services.md](docs/cloud-services.md).

1. **MongoDB Atlas:** create a free cluster in AWS Singapore, the region `render.yaml` uses, and a database user with a generated password. Allow network access from anywhere, since Render's free tier has no fixed address. Copy the connection string.
2. **Render:** choose New, then Blueprint, and pick this repository; `render.yaml` does the rest. Enter `MONGODB_URI`, a long random `ADMIN_PASSWORD`, and `https://example.com` as a temporary `ALLOWED_ORIGINS`. Check that `/health` answers.
3. **Vercel:** import the repository with `frontend` as the root directory. Set `NEXT_PUBLIC_API_URL` to the Render address, with no trailing slash.
4. **Render again:** set `ALLOWED_ORIGINS` to the exact Vercel address.
5. **Uptime monitor:** have a free monitor request `/health` every 5 minutes. Render's free service otherwise sleeps after 15 minutes and takes about a minute to wake. Its 750 free hours a month cover one always-awake service, not two.

Before sharing the address, check two things on the live site:

- The page finds a match. If every match fails with status 411, Render's proxy is not passing on `Content-Length`; see `guard_uploads` in `backend/uploads.py`.
- A forged address does not dodge the lockout. Send six requests to `/admin/verify` with a wrong `X-Admin-Password` and a different `CF-Connecting-IP` header each time. The sixth must answer 429.

On Render's free CPU a match takes 2 to 4 seconds, and adding a song about 12 seconds per minute of music. If the backend cannot reach MongoDB when it starts, it exits and Render restarts it.

Run a single backend instance with one worker, because the rate limits are held in memory. They identify visitors by the `CF-Connecting-IP` header that Render's Cloudflare layer sets; on a host without Cloudflare, revisit `client_address` in `backend/security.py`.
