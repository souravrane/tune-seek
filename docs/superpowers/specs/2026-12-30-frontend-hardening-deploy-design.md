# TuneSeek: frontend, backend hardening and deployment

Date: 2026-12-30
Status: approved 2026-12-30

## Intent

TuneSeek today is a FastAPI backend that fingerprints audio and matches clips
against songs stored in MongoDB. It has no usable frontend and only runs on
localhost.

The owner wants a public web page where anyone can identify a song, a private
way for the owner alone to add songs, and the whole thing deployed.

## Decided by the owner

- The listen page is public.
- Only the owner adds songs, behind a password.
- The frontend should be minimal and easy to use.
- Matching approach: fix the backend, measure microphone matching, and upgrade
  the fingerprint only if the measurement fails.
- The app is a showcase of the matching itself. When a song is played and
  checked, the page shows the top 3 songs the clip matches, each with its
  score.
- Hosting uses free tiers throughout.
- The catalogue stays small: about 20 songs.

Everything else in this document is the designer's call unless marked
otherwise, and is open to correction.

## Goals

1. A one-screen listen page: press a button, the browser records, the page
   shows the top 3 matching songs with their scores.
2. A password-protected admin page to add and remove songs.
3. A backend that is safe to expose to the internet.
4. A known, measured answer to "does microphone matching work" before the
   public page ships.
5. Deployed at zero or near-zero monthly cost, with config in the repo.

## Non-goals

- User accounts, sign-up, or per-user history.
- Playing songs inside the app.
- A catalogue larger than about 20 songs.
- Mobile apps.

## Anti-goals

- A public Listen button that rarely finds a match.
- Anyone other than the owner being able to write to the catalogue.
- A surprise hosting bill.
- Secrets committed to the repo.

## Constraints and current state

- `backend/` has three routes: `GET /health`, `POST /upload`, `POST /match`.
- `frontend/` is an untouched create-next-app: Next 15.2.2, React 19,
  Tailwind 4, JavaScript (not TypeScript), Geist fonts. Build on it.
- The fingerprint keeps one loudest frequency bin per frame (8192 Hz sample
  rate, 2048-sample window, 512-sample hop, so 16 frames per second). Each
  frame is paired with the next 4, giving about 64 hash records per second of
  audio, roughly 13,000 per song.
- The development machine has no Python dependencies, no MongoDB and no ffmpeg
  installed, and there is no `requirements.txt`. The backend has not been run
  during design.
- Assumption: there is no existing song catalogue worth preserving. The hash
  storage format changes (below), so any songs already indexed must be added
  again.

## Approaches

Three ways to handle the fingerprint were considered. Frontend, backend fixes
and hosting are the same in all three.

1. **Test mic first (chosen).** Keep the current fingerprint, fix the backend,
   measure matching against degraded and real microphone recordings, and
   upgrade only if it fails. Medium effort; the answer is known before launch.
2. **Ship as is.** Lowest effort, but the public Listen button may rarely
   match in a real room, which is the first anti-goal.
3. **Upgrade up front.** Most robust, but spends time and database space on a
   rewrite that may not be needed.

The owner chose 1.

## Architecture

```
Browser ──> Next.js frontend (Vercel)
   │
   └──────> FastAPI backend in a Docker container (Render) ──> MongoDB Atlas
```

- The browser calls the backend directly. The backend allows cross-origin
  requests only from the frontend's own address.
- Requests are not proxied through the frontend host, because song uploads
  are larger than serverless request limits allow.

## Backend

### API

| Route | Who | Purpose |
|---|---|---|
| `GET /health` | public | `{"status": "ok"}` |
| `POST /match` | public | Audio file in; the top 3 matching songs with scores out |
| `GET /songs` | public | List of songs in the catalogue |
| `POST /upload` | admin | Add a song: file, title, artist, optional link and cover image address. Refused once the catalogue is full |
| `DELETE /songs/{id}` | admin | Remove a song and its hashes |
| `GET /admin/verify` | admin | Lets the admin page check the password |

`/match` and `/upload` keep their existing paths.

Response shapes:

- `POST /match` returns `{"matches": [...], "confident": true|false,
  "query_hashes": n}`. `matches` holds up to 3 entries, best first, each a
  song plus its `score`. It holds fewer when fewer songs share any hash with
  the clip, and is empty when none do. `confident` says whether the top score
  reached the threshold. All of these are HTTP 200; a weak or empty result is
  a normal outcome.
- A song is `{"id", "name", "artist", "url", "image"}`. Mongo's internal
  `_id` is never returned.
- Errors use normal status codes with a `detail` message: 400 for audio that
  cannot be decoded or is silent, 401 for a wrong admin password, 413 for a
  file that is too large, 429 when rate limited.

### Admin access

- One admin password, set as an environment variable on the backend.
- The admin page sends it in a request header over HTTPS. The backend
  compares it in constant time.
- The backend refuses to start admin routes if the password is unset, rather
  than falling back to a default.
- No user accounts and no sessions on the server.

### Input handling

- `title` and `artist` are required on upload. Today they default to the
  literal strings "title" and "artist".
- Uploaded audio is written to a temporary file with a generated name, never
  the client's filename, and deleted when the request ends.
- Size limits: 10 MB on `/match`, 30 MB on `/upload`.
- Rate limits per client address, held in memory: `/match` limited to a small
  number per minute, and failed admin attempts limited more tightly. Exact
  numbers are the builder's call.

### Audio decoding

- Browsers record webm/opus (Chrome, Firefox) or mp4/aac (Safari). The
  backend container includes ffmpeg so these decode.
- Fingerprinting is CPU-bound and must not block other requests; run it off
  the event loop.

### Matching

- Each hash is packed into a single integer before storage, instead of a
  three-element tuple. The tuple is stored as an array, which makes the hash
  index slower and larger.
- Lookups are batched: all query hashes go to the database in a few
  `$in` queries, not one query per hash.
- The score is the number of hashes that agree on one time offset, as today.
  It is computed for every candidate song, and the three highest are
  returned.
- The top song counts as a confident match only when its score reaches a
  minimum threshold. The threshold is configurable and its value is set from
  the mic test results. Below it, the three candidates are still returned so
  the page can show how close they were (designer's call).
- The response also carries the number of hashes in the clip, so a score can
  be read as a share of the clip (designer's call).

### Catalogue limit

- The backend enforces a maximum number of songs, 20 by default and set by an
  environment variable. An upload beyond the limit is refused with a clear
  message; the owner removes a song first.
- With 20 songs at roughly 13,000 hash records each, the database holds about
  260,000 small records, far inside the free cluster's 512 MB even if the
  fingerprint is upgraded. The simple one-record-per-hash layout is kept.

### Housekeeping

- Database address, database name, admin password, allowed frontend address
  and match threshold all come from environment variables. A `.env.example`
  documents them. Real values are never committed.
- Indexes are created at startup, not at import time.
- Debug `print` calls are replaced with the existing logger.
- The unused `models/songs.py` and `models/tunes.py` are replaced by the
  response models actually used.
- A pinned `requirements.txt` and a `Dockerfile` are added.

## The mic test

This gates the public launch. It runs as soon as the backend is fixed and a
bare listen page exists.

1. **Automated, repeatable.** A script indexes the songs the owner supplies,
   ideally the full launch catalogue of about 20, then
   queries with 10-second clips taken from the middle of each song, degraded
   in increasing steps: re-encoded to opus, band-limited, with added noise,
   with added room echo. It reports the hit rate and score at each step, plus
   scores for clips of songs that are not in the catalogue.
2. **Real microphone.** The owner plays songs from a speaker and uses the
   Listen button on the local page: about ten tries across the indexed songs
   in a quiet room, a few with background noise, and a few with songs that
   are not in the catalogue.

Pass bar (designer's call): the right song ranked first and marked confident
in at least 8 of 10 tries in a quiet room on the real microphone, and no
song outside the catalogue marked confident. Only
these two results can fail the gate. The automated run and the
background-noise tries are informational: they explain a failure and help
choose the score threshold.

Devices (designer's call): the gate runs on the laptop, on the local page.
Phones are checked later, on the deployed site before its address is shared,
because browsers only allow microphone capture over HTTPS or on localhost. A
phone failure at that point is reported to the owner like a gate failure.

The threshold is re-checked once the real catalogue is loaded, because
false-match scores rise as more songs are indexed.

Test audio is supplied by the owner from files they already have. No
copyrighted audio is committed to the repo; automated unit tests use
generated tones.

### If it fails

Stop and report the numbers to the owner before changing anything. The
upgrade, already agreed in principle, is the standard approach: keep several
strong local peaks per frame instead of one, and pair each with peaks in a
window ahead of it. This produces more hashes per song, so fewer songs fit in
the database; the report states the new estimate.

## Frontend

### Listen page (`/`)

```
              TuneSeek

            (  Listen  )
         or choose an audio file

   Top matches
   ┌───────────────────────────────────────┐
   │ 1 [cover] Song title            214   │
   │           Artist     ████████████     │
   ├───────────────────────────────────────┤
   │ 2 [cover] Another song           31   │
   │           Artist     ██               │
   ├───────────────────────────────────────┤
   │ 3 [cover] Third song             18   │
   │           Artist     █                │
   └───────────────────────────────────────┘
            Listen again

        20 songs in the catalogue
```

States:

- **Idle:** the Listen button, and a secondary "choose an audio file" action
  that also accepts drag and drop.
- **Listening:** records for 10 seconds with a visible countdown and a way to
  cancel. The duration may change after the mic test.
- **Matching:** a brief waiting state.
- **Result:** the top 3 songs in rank order, each with cover image, title,
  artist, its score, and a bar showing the score relative to the best one.
  The first is visually emphasised and links to the song if a link was
  stored. A one-line note explains what the score means. A song with no
  cover shows a plain placeholder.
- **Not confident:** the same list, without the emphasis, under a plain
  message that nothing matched strongly, with a hint (move closer to the
  speaker, try again).
- **Nothing in common:** a plain message when no song shares anything with
  the clip.
- **Waking up:** shown when the backend has been asleep; the request is
  retried automatically.
- **Errors:** microphone permission denied (explain, point to the file
  option); backend unreachable; rate limited.

The catalogue line at the bottom opens a simple list of songs, so a visitor
knows what the app can recognise.

### Admin page (`/admin`)

- A password field. The password is checked against the backend and kept for
  the browser tab's session only.
- A form to add a song: audio file, title, artist, link, cover image address.
  Shows progress and the result, and how full the catalogue is (for example
  "12 of 20").
- The list of songs, each with a remove action that asks for confirmation.
- Not linked from the listen page.

### Look

- One column, generous whitespace, one accent colour, the Geist font already
  in the scaffold.
- Follows the system light or dark setting.
- Usable by keyboard and screen reader; works on a phone.
- The scaffold's placeholder content, images and page title are removed.

### Frontend housekeeping

- The backend address comes from an environment variable.
- Next.js is upgraded to the current patched release before deployment;
  15.2.2 predates published security fixes.

## Deployment

| Part | Host | Why |
|---|---|---|
| Frontend | Vercel free tier | Built for Next.js |
| Backend | Render free web service | Runs a Docker container with no payment card |
| Database | MongoDB Atlas free cluster | 512 MB, no cost |

- The owner asked for free tiers. The designer reads that as no risk of
  charges, so the backend goes on Render, which needs no card. Fly.io was the
  alternative: it wakes in seconds, but its allowance requires a card on file
  and usage beyond $5 is charged. Because the backend ships as a Docker
  image, moving hosts later is cheap.
- Render's free service sleeps after 15 minutes idle and takes about a minute
  to wake. The owner proposed keeping it awake with a regular ping:
  - A free uptime monitor requests `/health` every 5 minutes. A 10-minute
    interval leaves too little margin under the 15-minute limit if one ping
    is late or lost. The monitor also reports real downtime.
  - `/health` stays trivial and does not touch the database.
  - Render allows 750 free instance hours a month and a full month is at
    most 744, so one always-awake service fits. A second free service in the
    same Render account would run out of hours.
  - Render may still restart a free service at any time, so the listen page
    keeps a fallback: it calls `/health` as soon as it loads and shows a
    "waking up" state instead of an error if a match request arrives first.
  - Render's terms on keep-awake pings were not checked during design.
- Render's free service has 512 MB of memory and a small share of a CPU. The
  audio libraries are heavy, so memory use is measured early. If the backend
  does not fit, the builder slims the audio stack rather than changing hosts.
- Render's free filesystem is wiped on restart. That is fine: uploaded audio
  is only held in temporary files, and all lasting data lives in Atlas.
- The Atlas free cluster cannot be limited to a fixed backend address without
  paid networking, so it accepts connections from anywhere and relies on a
  strong generated database password. This is the usual free-tier trade-off.
- The owner creates and signs in to the three accounts. Config files and
  deploy commands are prepared in the repo; the actual publish happens with
  the owner's go-ahead.

## Testing

- Backend unit tests: hash packing, matching and scoring, the threshold.
- Backend API tests: response shapes, admin protection, size limits, bad
  audio, no-match.
- The mic test script above.
- Frontend: lint, production build, and a manual pass through every state in
  a browser.

## Order of work

1. Make the backend runnable locally and fix it, with tests.
2. Build a bare listen page.
3. Run the mic test. Report results. Upgrade the fingerprint if it fails.
4. Finish the frontend: all states, admin page, catalogue list, polish.
5. Add deployment config and a README.
6. Deploy, with the owner signed in.
7. Check matching from a phone on the deployed site, load the real catalogue,
   re-check the threshold, then share the address.

## Left to the builder

- Library choices for rate limiting, testing and audio conversion.
- Exact rate-limit numbers and container memory size, based on measurement.
- The bit layout of the packed hash.
- How MongoDB runs locally during development.
- Component structure, exact colours and spacing.
- Wording of on-screen messages.
