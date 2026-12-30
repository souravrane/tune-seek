import pytest
from conftest import SR, make_song, write_wav

from config import Settings
from scripts.mic_test import STEPS, format_report, run, suggest_threshold


@pytest.fixture
def library(tmp_path):
    songs = [write_wav(tmp_path, make_song(s, seconds=30), f"song{s}.wav") for s in (1, 2, 3)]
    return songs, [write_wav(tmp_path, make_song(9, seconds=30), "other.wav")]


def test_steps_get_harder(library):
    songs, outside = library
    report = run(songs, outside, seconds=10, positions=1)
    assert [name for name, _ in STEPS] == ["clean", "opus", "band", "noise", "echo", "room"] == list(report)
    assert report["clean"]["hits"] == report["clean"]["total"] == 3
    assert max(report["clean"]["outside_scores"]) < report["clean"]["median_top"]
    # Each step must really make the clip harder, or the test proves nothing.
    assert report["room"]["median_top"] < report["echo"]["median_top"] < report["clean"]["median_top"]
    assert "| clean | 3/3 |" in format_report(report)


def test_positions_multiply_the_clips(library):
    songs, outside = library
    report = run(songs, outside, seconds=5, positions=2)
    assert report["clean"]["total"] == 6 and len(report["clean"]["outside_scores"]) == 2


def recordings_of(tmp_path, songs, outside):
    folder = tmp_path / "recordings"
    for kind, seeds in (("songs", songs), ("outside", outside)):
        (folder / kind).mkdir(parents=True)
        for name, seed in seeds.items():
            write_wav(folder / kind, make_song(seed, seconds=30)[SR * 9 : SR * 19], f"{name}.wav")
    return folder


def test_recordings_are_judged_by_name(tmp_path, library):
    folder = recordings_of(tmp_path, {"song1": 1, "song2": 2, "song3": 1}, {"other": 9})
    row = run(*library, seconds=5, positions=1, recordings=folder)["recordings"]
    assert (row["hits"], row["total"], row["missed"]) == (2, 3, ["song3"])
    assert len(row["outside_scores"]) == 1


def test_recording_of_an_unknown_song_is_named(tmp_path, library):
    folder = recordings_of(tmp_path, {"song7": 1}, {})
    with pytest.raises(SystemExit, match="song7"):
        run(*library, seconds=5, positions=1, recordings=folder)


def test_threshold_lets_through_one_outside_clip_in_thirty():
    def report(clean, room):
        return {"clean": {"outside_scores": clean}, "room": {"outside_scores": room}}

    assert suggest_threshold(report([5] * 28 + [50, 60], [7] * 30)) == 51
    assert suggest_threshold(report([5, 9], [12, 4])) == 13  # too few clips to forgive any
    assert suggest_threshold(report([], [])) is None


def test_recordings_never_choose_the_threshold_they_are_judged_by():
    report = {"room": {"outside_scores": [4, 9]}, "recordings": {"outside_scores": [3, 45]}}
    assert suggest_threshold(report) == 10


def test_report_always_shows_the_default_threshold(library):
    songs, outside = library
    assert f"| {Settings().match_min_score} |" in format_report(run(songs, outside, seconds=5, positions=1))


def test_report_shows_what_each_threshold_costs(library):
    songs, outside = library
    text = format_report(run(songs, outside, seconds=5, positions=1))
    assert "| threshold |" in text and "Suggested MATCH_MIN_SCORE" in text
