import tracemalloc
from collections import Counter, defaultdict

import numpy as np
import pytest
from conftest import SR, make_song, write_wav

from audio_processing import audio_fingerprinting
from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import PAIRS_PER_PEAK, create_hashes, pack_hash
from audio_processing.matcher import rank_matches


def tone(hertz, seconds, loudness=0.3):
    return (loudness * np.sin(2 * np.pi * hertz * np.arange(int(SR * seconds)) / SR)).astype("float32")


def bins(tmp_path, samples):
    return {b for _, b in extract_fingerprint(write_wav(tmp_path, samples, "t.wav"))}


def test_simultaneous_tones_are_both_kept(tmp_path):
    # 4 Hz per bin
    assert bins(tmp_path, tone(600, 3) + tone(2400, 3)) == {150, 600}


def test_quieter_tone_survives_beside_a_loud_one(tmp_path):
    assert {150, 600} <= bins(tmp_path, tone(600, 3, 0.5) + tone(2400, 3, 0.05))


def test_hum_a_small_speaker_cannot_play_is_ignored(tmp_path):
    assert bins(tmp_path, tone(60, 3, 0.6) + tone(1000, 3)) == {250}


def test_sustained_tone_does_not_flood_the_index(tmp_path):
    fp = extract_fingerprint(write_wav(tmp_path, tone(1000, 10), "t.wav"))
    assert 2 <= len(fp) and len(create_hashes(fp)) < 400


def test_peaks_do_not_depend_on_block_edges(tmp_path, monkeypatch):
    path = write_wav(tmp_path, make_song(5), "song.wav")
    whole = extract_fingerprint(path)
    monkeypatch.setattr(audio_fingerprinting, "FRAMES_PER_BLOCK", 17)
    assert extract_fingerprint(path) == whole and whole == sorted(whole)


def test_silence_raises(tmp_path):
    with pytest.raises(AudioError, match="silent or too short"):
        extract_fingerprint(write_wav(tmp_path, np.zeros(8192, "float32"), "s.wav"))


@pytest.mark.parametrize("data", [b"", b"not audio at all" * 50])
def test_garbage_and_empty_raise(tmp_path, data):
    p = tmp_path / "x.bin"
    p.write_bytes(data)
    with pytest.raises(AudioError, match="Could not read"):
        extract_fingerprint(p)


def test_pack_hash_is_unique_and_small():
    assert pack_hash(250, 251, 1) == 250 << 17 | 251 << 6 | 1
    assert pack_hash(1024, 1024, 63) < 2**31
    assert pack_hash(1, 2, 3) != pack_hash(2, 1, 3)


def test_pairs_never_share_a_frame_or_outgrow_their_bits():
    fp = [(0, 100), (0, 200), (3, 300), (80, 400)]
    assert create_hashes(fp) == [(pack_hash(100, 300, 3), 0), (pack_hash(200, 300, 3), 0)]


def test_pairs_per_peak_are_limited():
    hashes = create_hashes([(t, 100 + t % 7) for t in range(60)])
    assert max(Counter(offset for _, offset in hashes).values()) <= PAIRS_PER_PEAK


def test_long_song_stays_small_in_memory(tmp_path):
    # The free host has 512 MB for everything; decoding a 12-minute file whole used to exceed it.
    path = write_wav(tmp_path, np.tile(make_song(1), 60), "long.wav")
    tracemalloc.start()
    try:
        assert extract_fingerprint(path)[-1][0] > 11 * 60 * SR / audio_fingerprinting.HOP_LENGTH  # read to the end
        assert tracemalloc.get_traced_memory()[1] < 100 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_overlong_song_is_refused(tmp_path):
    path = write_wav(tmp_path, np.tile(make_song(1), 76), "mix.wav")  # 15 min 12 s
    with pytest.raises(AudioError, match="longer than 15 minutes"):
        extract_fingerprint(path)


def test_clip_starting_between_two_frames_still_finds_its_song(tmp_path):
    songs = {seed: make_song(seed, seconds=30) for seed in (1, 2, 3)}
    index = defaultdict(list)
    for seed, samples in songs.items():
        for value, offset in create_hashes(extract_fingerprint(write_wav(tmp_path, samples, f"{seed}.wav"))):
            index[value].append({"tune_id": str(seed), "hash": value, "offset": offset})
    start = 8 * SR + audio_fingerprinting.HOP_LENGTH // 2  # half a frame off, the worst case
    clip = write_wav(tmp_path, songs[2][start : start + 10 * SR], "clip.wav")
    ranked = rank_matches(create_hashes(extract_fingerprint(clip)), lambda values: [r for v in values for r in index[v]])
    assert ranked[0][0] == "2" and ranked[0][1] >= 20 and ranked[0][1] > 3 * (ranked[1][1] if len(ranked) > 1 else 0)
