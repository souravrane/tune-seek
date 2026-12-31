# Stronger Fingerprint Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make matching survive a real room, so the microphone test passes.

**Architecture:** Replace "loudest frequency per frame" with a constellation of local peaks, each paired with several peaks in a window ahead of it. Only fingerprinting, hashing and scoring change; the API, the pages and the storage layout stay as they are. Changes are judged on recordings the owner makes once, not on repeated live tries.

**Tech Stack:** Python 3.12, numpy, ffmpeg. No new runtime dependency.

**Spec:** `docs/superpowers/specs/2026-12-30-frontend-hardening-deploy-design.md`, section "If it fails"
**Evidence:** `docs/mic-test-results.md`

## Why the current one fails

- **One peak per frame.** Echo or a small speaker changes which frequency is loudest, and every hash touching that frame is lost.
- **Pairs are too close.** Each peak is paired only with the next 4 frames (a quarter second). In sustained notes those pairs are the same few hashes over and over, which is why songs outside the catalogue score as high as 65 on clean clips.
- **Bass can win.** The loudest frequency is often one that a phone speaker cannot play.

## Global Constraints

- Branch `tuneseek-frontend-deploy`. Commit per task, never push.
- Signatures kept: `extract_fingerprint(path, duration=None) -> list[tuple[int, int]]` of `(frame, bin)`, `create_hashes(fingerprint) -> list[tuple[int, int]]`, `rank_matches(audio_hashes, find_hashes, top_n=3)`.
- `AudioError` messages, the 1 second minimum and the 15 minute maximum are unchanged.
- Host limits: 512 MB memory and 0.1 CPU on Render; 512 MB storage on Atlas; 20 songs.
- Songs and recordings stay in `~/Music/tuneseek`, never in the repo.
- Tuning stops at the targets below. If they are not reached, stop and report the numbers.

## Targets

| Measure | Now | Needed before a retest |
|---|---|---|
| Right song first, degraded clips (band, noise, echo) | 32/50 | 45/50 |
| Outside song marked confident, any step | 15/30 at threshold 40 | at most 1/30 |
| Right song first and confident, owner's recordings | 1/4 (live tries) | 9/10 |
| Outside recordings marked confident | not measured | 0/3 |
| One match at 0.1 CPU | 2 to 3.5 s | 6 s or less |
| Memory peak, 14 minute song | 195 MB | under 350 MB |
| Database size, 20 songs (data and indexes) | about 25 MB (estimate) | under 200 MB |

## Review Focus

1. A sustained note or near-silent passage: few peaks, no error, and no flood of identical hashes. Task 2.
2. A clip that starts between two frames: scores lower than an aligned one (measured: about a third), but still far above every other song. Task 3.
3. The same song from a different file or bitrate: still refused as a duplicate. Task 3.

---

### Task 1: Tests that can be repeated

**Files:** Create `backend/scripts/record_tries.py`; modify `backend/scripts/mic_test.py`, `backend/tests/test_mic_script.py`, `readme.md`

**Interfaces:**
- Produces: `python scripts/record_tries.py --songs DIR --outside DIR --out DIR`. For each file it names the song to play, waits for Enter, records 10 seconds from the laptop microphone with ffmpeg (`-f avfoundation`), and saves `<out>/songs/<song file name>.wav` or `<out>/outside/<song file name>.wav`. It skips songs already recorded, so it can be stopped and resumed.
- Produces: `mic_test.py --recordings DIR` adds a `recordings` row judged by file name, and `--positions N` (default 5) samples N clips per song. The report adds, for thresholds from 10 up to the highest right score, how many clips are right and confident and how many outside clips are confident.
- Produces: a new hardest step `room`, after `echo`: a speaker cut at 250 Hz to 6 kHz, noise 10 dB below the music, and longer echo (`aecho=0.8:0.9:40|90|170|280:0.5|0.4|0.3|0.2`).

- [x] **Step 1:** Write failing tests: `STEPS` ends with `room`; `--positions 2` doubles `total`; a recordings folder made from generated songs gives `hits == total`; a recording whose name matches no song is an error naming the file.
- [x] **Step 2:** Implement, then run `.venv/bin/pytest -q`. Expected: all pass.
- [x] **Step 3:** Run it on the 13 tracks with today's fingerprint and add the numbers to `docs/mic-test-results.md` as the baseline.
- [x] **Step 4:** Commit.
- [ ] **Step 5 (owner, about 10 minutes):** run `record_tries.py` once, playing the 10 songs and 3 outside songs from a phone or speaker. The Mac asks once to let the terminal use the microphone.

### Task 2: Peaks and pairs

**Files:** Modify `backend/audio_processing/audio_fingerprinting.py`, `backend/audio_processing/hashing.py`, `backend/tests/test_fingerprint.py`

**Interfaces:**
- Produces: `extract_fingerprint` returns several `(frame, bin)` per frame, sorted by frame then bin. A peak is a spectrogram cell that is the largest within its neighbourhood, inside the frequency range, and above a floor relative to its surroundings. Each of 6 bands, equally wide on a log scale, keeps its own strongest peaks each second, so bass cannot use up the allowance.
- Produces: `pack_hash(anchor_bin, target_bin, delta) = anchor_bin << 17 | target_bin << 6 | delta`, with `delta` from 1 to 63. Still under 2^31.
- Produces: `create_hashes(fingerprint, fan_out=8, max_gap=63)` pairs each peak with the next `fan_out` peaks that are 1 to `max_gap` frames later.

Starting values, to be tuned in Step 4:

| Setting | Start | Try |
|---|---|---|
| Hop | 512 samples (62 ms) | 256 |
| Frequency range | 250 to 3800 Hz | 200 to 4000 |
| Neighbourhood | 3 frames, 15 bins each side | 2 to 5, 8 to 25 |
| Peaks per second | 25 | 15 to 40 |
| Pairs per peak | 8 | 5 to 12 |

- [x] **Step 1:** Write failing tests:
  - Two simultaneous tones (600 and 2400 Hz) both appear, as bins 150 and 600.
  - A 60 Hz hum twice as loud as a 1000 Hz tone does not hide bin 250.
  - A 10 second sustained tone yields fewer than 400 hashes.
  - `pack_hash` is unique for swapped bins and fits 31 bits; no pair has a gap of 0 or above 63.
  - Fingerprinting in blocks gives the same peaks as in one piece, including at block edges.
  - The existing silence, garbage, short clip, long song memory and overlong tests still pass. The single-peak and "next four" tests are replaced by the ones above.
- [x] **Step 2:** Implement with numpy only, a block of frames at a time, with blocks overlapping by the neighbourhood size.
- [x] **Step 3:** Run `.venv/bin/pytest -q`. Expected: all pass, including the browser format and API tests.
- [x] **Step 4:** Tune on the degraded clips only, with a throwaway sweep script outside the repo. Change one setting at a time and keep the smallest number of hashes that meets the targets. The recordings are not used for tuning, so that they stay an honest check.
- [x] **Step 5:** Commit, with the chosen values and the sweep table in `docs/mic-test-results.md`.

### Task 3: Scoring

**Files:** Modify `backend/audio_processing/matcher.py`, `backend/routes/admin.py`, their tests

**Interfaces:**
- Produces: `rank_matches` scores a song by its best time offset plus the larger of the two neighbouring offsets, because a clip that starts between frames splits its hits across two.
- Produces: `_same_audio` samples the middle 20 seconds by time instead of a fixed 1200 hashes, and still refuses at half or more.

- [x] **Step 1:** Write failing tests: hits split 6 and 5 across neighbouring offsets score 11; hits split across offsets 0 and 2 do not add up; a song re-encoded at 64 kbit/s is refused as a duplicate; a different song is not.
- [x] **Step 2:** Implement and run `.venv/bin/pytest -q`. Expected: all pass.
- [ ] **Step 3:** (threshold chosen; recordings still to be made) Run `mic_test.py` with `--recordings`. Choose `MATCH_MIN_SCORE` from the threshold table and check it against the Targets table. **If a target is missed, stop and report.**
- [x] **Step 4:** Commit.

### Task 4: Cost and clean-up

**Files:** Modify `render.yaml`, `backend/.env.example`, `backend/config.py`, `readme.md`, `docs/cloud-services.md`, `docs/mic-test-results.md`

- [x] **Step 1:** Empty the local catalogue (test songs only; old and new hashes do not mix) and add the 10 songs again.
- [x] **Step 2:** Time one match and a 14 minute upload in the container at 0.1 CPU and 512 MB, and measure the database size. Compare with the Targets table and state the estimate for 20 songs.
- [x] **Step 3:** Set the new threshold everywhere it has a default, and update the README's "How matching works", timings and mic test commands.
- [x] **Step 4:** Run both test suites and one fresh review of the changes, fix what matters, and commit.

### Task 5: Retest (owner)

- [ ] **Step 1:** Ten quiet tries through the Listen button, 3 with background noise and 3 with outside songs, in the agreed order. Results are read from the log.
- [ ] **Step 2:** Same pass mark as before: 8 of 10 right and confident, and no outside song confident. Record the result and stop. A pass leads to deployment; a fail is reported with the numbers.
