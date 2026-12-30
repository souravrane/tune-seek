# Mic test results

Date: 2026-12-30. Songs: 10 in the catalogue and 3 outside it, all by Kevin MacLeod (incompetech.com), licensed under [Creative Commons: By Attribution 4.0](https://creativecommons.org/licenses/by/4.0/). They are not in this repository. If they are used on the public site, the site must credit them.

## Automated test

`scripts/mic_test.py`, one 10 second clip from the middle of each song:

| step | right song first | median score | median runner up | lowest right score | highest outside score |
|---|---|---|---|---|---|
| clean | 10/10 | 432 | 45.5 | 329 | 52 |
| opus | 10/10 | 432 | 44.5 | 321 | 52 |
| band | 8/10 | 84 | 24.5 | 42 | 23 |
| noise | 8/10 | 69 | 23.5 | 40 | 20 |
| echo | 6/10 | 36.5 | 19.5 | 26 | 21 |

A wider sample, five clips per catalogue song and ten per outside song, by threshold:

| clips | right song first | threshold | right and confident | outside song marked confident |
|---|---|---|---|---|
| compressed only | 50/50 | 40 | 50/50 | 15/30 |
| | | 55 | 50/50 | 3/30 |
| | | 70 | 50/50 | 0/30 |
| band limited, noise and echo | 32/50 | 24 | 28/50 | 10/30 |
| | | 40 | 18/50 | 2/30 |
| | | 55 | 14/50 | 1/30 |

What this says:

- No threshold separates right from wrong. High enough to refuse outside songs, it also refuses most noisy clips of the right song.
- `MATCH_MIN_SCORE` is 40 for the real microphone tries, as the least bad compromise.
- The likely cause is the fingerprint itself. It keeps only the loudest frequency in each frame, and room echo and small speakers change which one that is.

This test is informational. Only the real microphone tries below decide.

## Real microphone tries

To pass: at least 8 of the 10 quiet tries put the right song first and mark it as the best match, and no outside song is marked as the best match.

Four tries reached the backend on 2026-12-30, read from its log. The song played is assumed from the agreed order (tries 1 to 4), not confirmed.

| Try | Played (assumed) | Top three and scores | Right song first | Best match (40 or more) |
|---|---|---|---|---|
| 1 | Bossa Antigua | Kool Kats 26, Funkorama 16, Volatile Reaction 13 | no | no |
| 2 | Carefree | Bossa Antigua 16, Kool Kats 14, Volatile Reaction 13 | no | no |
| 3 | Desert City | Volatile Reaction 13, Bossa Antigua 9, Dhaka 9 | no | no |
| 4 | Dhaka | Dhaka 198, Funkorama 29, Sneaky Snitch 8 | yes | yes |

**Result: fail**, if the order above is right. Three misses leave at most 7 of 10, below the 8 needed. The noise tries and the outside songs were not run, and would not change this.

Try 4 shows that recording, upload and matching all work, so the weak part is the fingerprint, as the automated test suggested.

## Baseline for the stronger fingerprint

The old fingerprint on the repeatable test: 5 clips from each of the 13 songs. `room` is a new, harder step (small speaker, louder noise, longer echo).

| step | right song first | right and confident at 59 | highest outside score |
|---|---|---|---|
| clean | 50/50 | 50/50 | 58 |
| opus | 50/50 | 50/50 | 58 |
| band | 41/50 | 30/50 | 40 |
| noise | 41/50 | 27/50 | 40 |
| echo | 35/50 | 11/50 | 36 |
| room | 34/50 | 16/50 | 40 |

59 is the lowest threshold that keeps every outside clip out. At that setting the old fingerprint recognises about a third of room-like clips, in line with the live tries (1 of 4).
