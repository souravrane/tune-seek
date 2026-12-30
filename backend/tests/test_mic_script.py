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
    def report(echo_outside, echo_right, clean_outside=5):
        clean = {"outside_max_top": clean_outside, "lowest_correct_top": 300}
        return {"clean": clean, "echo": {"outside_max_top": echo_outside, "lowest_correct_top": echo_right}}

    assert suggest_threshold(report(10, 40)) == 25
    assert suggest_threshold(report(40, 40)) is None
    assert suggest_threshold(report(None, 40, None)) is None
    assert suggest_threshold(report(10, None)) is None
    # An outside song can score higher on a clean clip than on a noisy one, and must still be refused.
    assert suggest_threshold(report(21, 26, clean_outside=52)) is None
