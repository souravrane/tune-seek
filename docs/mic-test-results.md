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

## The new fingerprint

Several peaks per moment, each paired with the next 8, instead of one peak per frame. Same test, with 10 clips from each song.

| step | right song first | right and confident at 20 | outside clips wrongly confident at 20 | median score | median runner up |
|---|---|---|---|---|---|
| clean | 100/100 | 100/100 | 1/30 | 528 | 5 |
| opus | 100/100 | 100/100 | 1/30 | 441.5 | 5 |
| band | 100/100 | 100/100 | 1/30 | 470 | 5 |
| noise | 100/100 | 100/100 | 1/30 | 353 | 5 |
| echo | 100/100 | 99/100 | 0/30 | 86.5 | 4 |
| room | 99/100 | about 85/100 | 1/30 | 58 | 4 |

- The script suggests a threshold of 19, the lowest that lets through at most one outside clip in thirty. `MATCH_MIN_SCORE` stays at its default of 20.
- The outside clips come from only three songs, so the false match rate is a rough figure.
- These clips are degraded by software. Real recordings have not been tested with this fingerprint yet.

**Settings.** Chosen by a sweep over neighbourhood size, peaks per band, pairs per peak, frequency range, hop and number of bands, with two clip types harsher than `room` added. Most settings made little difference. A neighbourhood of 8 bins and 3 frames with 3 peaks per band did as well as any and stores the least.

**Duplicates.** A copy re-encoded at 64 kbit/s with a shifted start lines up 32 to 47% of its hashes with the original. Different songs line up less than 1%. The check refuses at 5%.

**Cost at Render's size** (0.1 CPU, 512 MB):

| Measure | Result | Limit set in the plan |
|---|---|---|
| One match | 2.1 to 3.6 s | 6 s |
| Two matches at once | 5.2 s | |
| Adding a 14 minute song | 175 s | |
| Memory peak, 14 minute song | 183 MiB | 350 MB |
| Database, 10 songs (31 minutes) | 12 MB on disk with indexes | 200 MB for 20 songs |

**Known limits**, from an independent review:

- A clip that starts exactly between two frames scores about a third of a perfectly aligned one. It still scores at least 30 times the runner up on clean clips, and the test above already includes this effect.
- A long held note can score up to 28 against another clean held note at the same pitch. With room noise this drops below 8.
- The duplicate check misses a copy whose speed or pitch was changed, and a song whose middle 20 seconds are silent.
- Very quiet hiss in an intro or outro is stored like music, which wastes a little space.

### Live tries with the new fingerprint

Three of the 16 tries reached the backend on 2026-12-30, read from its log. The song played is taken from the agreed order. The threshold was 20.

| Try | Played | Top three and scores | Right song first | Confident |
|---|---|---|---|---|
| 1 | Bossa Antigua | Bossa Antigua 175, Carefree 3, Desert City 3 | yes | yes |
| 2 | Carefree | Bossa Antigua 3, Desert City 2, Funkorama 2 | no | no |
| 3 | Desert City | Desert City 86, Bossa Antigua 4, Carefree 3 | yes | yes |

**Result: not decided yet.** Two of three are right. Tries 4 to 16 have not been run, including all the noise and outside tries. Bossa Antigua and Desert City both failed with the old fingerprint.

Try 2 found almost nothing in common with any song. The clip is not kept, so the cause is unknown: another version of the track, the music not playing, or a real miss are all possible.
