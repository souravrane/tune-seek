from conftest import make_song, write_wav

from scripts.mic_test import STEPS, format_report, run, suggest_threshold


def test_run_on_generated_songs(tmp_path):
    songs = [write_wav(tmp_path, make_song(s, seconds=30), f"song{s}.wav") for s in (1, 2, 3)]
    outside = [write_wav(tmp_path, make_song(9, seconds=30), "other.wav")]
    report = run(songs, outside, seconds=10)
    assert [name for name, _ in STEPS] == ["clean", "opus", "band", "noise", "echo"]
    assert report["clean"]["hits"] == report["clean"]["total"] == 3
    assert report["clean"]["outside_max_top"] < report["clean"]["median_top"]
    # Each step must really make the clip harder, or the test proves nothing.
    assert report["echo"]["median_top"] < report["clean"]["median_top"]
    assert "| clean | 3/3 |" in format_report(report)


def test_threshold_sits_between_outside_and_correct_scores():
    assert suggest_threshold({"echo": {"outside_max_top": 10, "lowest_correct_top": 40}}) == 25
    assert suggest_threshold({"echo": {"outside_max_top": 40, "lowest_correct_top": 40}}) is None
    assert suggest_threshold({"echo": {"outside_max_top": None, "lowest_correct_top": 40}}) is None
    assert suggest_threshold({"echo": {"outside_max_top": 10, "lowest_correct_top": None}}) is None
