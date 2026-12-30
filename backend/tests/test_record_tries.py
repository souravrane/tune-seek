import numpy as np
import soundfile
from conftest import make_song, write_wav

from scripts.record_tries import pick_microphone, plan_tries, record


def test_plan_lists_every_song_once_and_skips_recorded_ones(tmp_path):
    songs, outside, out = tmp_path / "songs", tmp_path / "outside", tmp_path / "out"
    for folder, names in ((songs, ["b", "a"]), (outside, ["c"])):
        folder.mkdir()
        for name in names:
            write_wav(folder, make_song(1, seconds=1), f"{name}.wav")
    targets = [out / "songs/a.wav", out / "songs/b.wav", out / "outside/c.wav"]
    assert plan_tries(songs, outside, out) == targets
    targets[0].parent.mkdir(parents=True)
    targets[0].write_bytes(b"done")
    assert plan_tries(songs, outside, out) == targets[1:]


def test_record_saves_the_clip_and_reports_its_loudness(tmp_path):
    target = tmp_path / "out/songs/a.wav"
    level = record(target, 0.5, ["-f", "lavfi", "-i", "sine=frequency=1000"])
    samples, rate = soundfile.read(target)
    assert rate == 48000 and samples.ndim == 1 and abs(len(samples) / rate - 0.5) < 0.05
    assert abs(level - np.sqrt(np.mean(samples**2))) < 0.001 and level > 0.05


def test_microphone_prefers_the_built_in_one():
    listing = """[AVFoundation indev @ 0x1] AVFoundation video devices:
[AVFoundation indev @ 0x1] [0] MacBook Air Camera
[AVFoundation indev @ 0x1] AVFoundation audio devices:
[AVFoundation indev @ 0x1] [0] Someone's AirPods  [uid:4C-AA:input]
[AVFoundation indev @ 0x1] [1] MacBook Air Microphone  [uid:BuiltInMicrophoneDevice]
"""
    assert pick_microphone(listing) == (1, "MacBook Air Microphone")
    assert pick_microphone(listing.replace("MacBook Air Microphone", "USB Mic")) == (0, "Someone's AirPods")
    assert pick_microphone(listing, "usb") is None
    assert pick_microphone(listing, "airpods") == (0, "Someone's AirPods")
