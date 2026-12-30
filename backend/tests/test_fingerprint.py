import tracemalloc

import numpy as np
import pytest
from conftest import make_song, write_wav

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes, pack_hash


def test_tone_maps_to_expected_bin(tmp_path):
    t = np.arange(8192 * 3) / 8192
    path = write_wav(tmp_path, np.sin(2 * np.pi * 1000 * t).astype("float32"), "tone.wav")
    fp = extract_fingerprint(path)
    assert len(fp) > 40 and {b for _, b in fp[2:-2]} == {250}  # 1000 Hz / 4 Hz per bin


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
    assert pack_hash(250, 251, 1) == 250 << 14 | 251 << 3 | 1
    assert pack_hash(1024, 1024, 4) < 2**31
    assert pack_hash(1, 2, 3) != pack_hash(2, 1, 3)


def test_create_hashes_pairs_next_four():
    fp = [(i, 100 + i) for i in range(10)]
    hashes = create_hashes(fp)
    assert len(hashes) == 4 * 6 + 3 + 2 + 1
    assert hashes[0] == (pack_hash(100, 101, 1), 0)


def test_gap_too_wide_to_pack_is_not_paired():
    # Without the guard, a gap of 8 would spill into the target bin and collide with another pair.
    assert create_hashes([(0, 100), (8, 101)]) == []


def test_long_song_stays_small_in_memory(tmp_path):
    # The free host has 512 MB for everything; decoding a 12-minute file whole used to exceed it.
    path = write_wav(tmp_path, np.tile(make_song(1), 60), "long.wav")
    tracemalloc.start()
    try:
        assert len(extract_fingerprint(path)) == 12 * 60 * 16 + 1
        assert tracemalloc.get_traced_memory()[1] < 100 * 1024 * 1024
    finally:
        tracemalloc.stop()


def test_overlong_song_is_refused(tmp_path):
    path = write_wav(tmp_path, np.tile(make_song(1), 76), "mix.wav")  # 15 min 12 s
    with pytest.raises(AudioError, match="longer than 15 minutes"):
        extract_fingerprint(path)
