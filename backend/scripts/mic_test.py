"""Measure matching against increasingly degraded clips, and against real recordings.

    python scripts/mic_test.py --songs DIR [--outside DIR] [--recordings DIR] [--positions 5] [--seconds 10]

Songs in --songs are indexed in memory; songs in --outside are only queried, to see how high a
wrong match can score. --recordings holds what record_tries.py saved. Nothing touches the database.
"""

import argparse
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from audio_processing.matcher import rank_matches
from config import Settings

# Each step does more of what a phone in a room does to the music. Noise is relative to the music's loudness.
STEPS = [
    ("clean", {}),
    ("opus", {"opus": True}),
    ("band", {"opus": True, "band": (300, 3400)}),
    ("noise", {"opus": True, "band": (300, 3400), "noise": 0.1}),
    ("echo", {"opus": True, "band": (300, 3400), "noise": 0.1, "echo": "0.8:0.9:60|120:0.4|0.3"}),
    ("room", {"opus": True, "band": (250, 6000), "noise": 0.316, "echo": "0.8:0.9:40|90|170|280:0.5|0.4|0.3|0.2"}),
]
RATE = 48000
FORGIVEN = 1 / 30  # the share of outside clips a threshold may wrongly let through
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm", ".mp4", ".aiff", ".aif"}


def ffmpeg(*args) -> bytes:
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)]
    return subprocess.run(command, check=True, capture_output=True).stdout


def loudness(*source) -> float:
    samples = np.frombuffer(ffmpeg(*source, "-ac", 1, "-ar", RATE, "-f", "f32le", "pipe:1"), "<f4")
    return float(np.sqrt(np.mean(samples**2)))


def make_clip(src: Path, dst: Path, start: float, seconds: float, effects: dict) -> None:
    source = ["-ss", start, "-t", seconds, "-i", src]
    graph = "[0:a]aformat=channel_layouts=mono:sample_rates=48000"
    if "band" in effects:
        graph += ",highpass=f={},lowpass=f={}".format(*effects["band"])
    if "noise" in effects:
        pink = f"anoisesrc=color=pink:seed=1:sample_rate={RATE}:duration={seconds}"
        gain = effects["noise"] * loudness(*source) / loudness("-f", "lavfi", "-i", pink)
        graph += f"[music];{pink},volume={gain:.6f}[noise];[music][noise]amix=inputs=2:normalize=0"
    if "echo" in effects:
        graph += f",aecho={effects['echo']}"
    codec = ["-c:a", "libopus", "-b:a", "32k"] if "opus" in effects else ["-c:a", "pcm_s16le"]
    ffmpeg(*source, "-filter_complex", graph + "[out]", "-map", "[out]", *codec, "-f", "matroska", dst)


def song_seconds(path: Path) -> float:
    return len(ffmpeg("-i", path, "-ac", 1, "-ar", 1000, "-f", "s16le", "pipe:1")) / 2000


def build_lookup(songs: list[Path]):
    index = defaultdict(list)
    for song in songs:
        for hash_value, offset in create_hashes(extract_fingerprint(song)):
            index[hash_value].append({"tune_id": song.stem, "hash": hash_value, "offset": offset})
    return lambda values: (row for value in values for row in index.get(value, ()))


def rank(clip: Path, find_hashes) -> list[tuple[str, int]]:
    try:
        return rank_matches(create_hashes(extract_fingerprint(clip)), find_hashes)
    except AudioError:
        return []


def summarise(tries: list[tuple[str | None, list[tuple[str, int]]]]) -> dict:
    """tries holds (the song played, or None for an outside one; the ranking it got)."""
    inside = [(name, ranked) for name, ranked in tries if name is not None]
    right = [ranked[0][1] for name, ranked in inside if ranked and ranked[0][0] == name]
    return {
        "hits": len(right),
        "total": len(inside),
        "missed": [name for name, ranked in inside if not ranked or ranked[0][0] != name],
        "right_scores": sorted(right),
        "outside_scores": sorted(ranked[0][1] if ranked else 0 for name, ranked in tries if name is None),
        "median_top": median([ranked[0][1] if ranked else 0 for _, ranked in inside] or [0]),
        "median_runner_up": median([ranked[1][1] if len(ranked) > 1 else 0 for _, ranked in inside] or [0]),
    }


def run(songs: list[Path], outside: list[Path], seconds: float, positions: int = 5, recordings: Path | None = None) -> dict:
    names = {song.stem for song in songs}
    recorded = [(path.stem, path) for path in audio_files(recordings / "songs")] if recordings else []
    if unknown := sorted(name for name, _ in recorded if name not in names):
        sys.exit(f"No song in the catalogue folder is called: {', '.join(unknown)}")
    if recordings and (recordings / "outside").is_dir():
        recorded += [(None, path) for path in audio_files(recordings / "outside")]

    find_hashes = build_lookup(songs)
    clips = []
    for path in [*songs, *outside]:
        room = max(0.0, song_seconds(path) - seconds - 1)
        # The odd 0.137 s keeps clips off the fingerprint's frame grid, as a real recording would be.
        clips += [(path, room * (k + 0.5) / positions + 0.137) for k in range(positions)]

    def attempt(effects, path, start):
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "clip.mkv"
            make_clip(path, clip, start, seconds, effects)
            return (path.stem if path.stem in names else None), rank(clip, find_hashes)

    with ThreadPoolExecutor(4) as pool:
        report = {
            step: summarise(list(pool.map(lambda clip, effects=effects: attempt(effects, *clip), clips)))
            for step, effects in STEPS
        }
        if recorded:
            report["recordings"] = summarise(
                list(pool.map(lambda item: (item[0], rank(item[1], find_hashes)), recorded))
            )
    return report


def confident(scores: list[int], threshold: int) -> int:
    return sum(score >= threshold for score in scores)


def suggest_threshold(report: dict) -> int | None:
    """The lowest threshold that lets through at most one outside clip in thirty on every step.

    Recordings are left out: they are the check on the threshold, so they must not choose it.
    """
    lowest = []
    for name, row in report.items():
        if name == "recordings":
            continue
        if scores := sorted(row["outside_scores"], reverse=True):
            lowest.append(scores[min(int(len(scores) * FORGIVEN), len(scores) - 1)] + 1)
    return max(lowest, default=None)


def format_report(report: dict) -> str:
    lines = [
        "| step | right song first | median score | median runner up | highest outside score |",
        "|---|---|---|---|---|",
    ]
    for name, row in report.items():
        highest = max(row["outside_scores"], default="n/a")
        lines.append(f"| {name} | {row['hits']}/{row['total']} | {row['median_top']:g} | {row['median_runner_up']:g} | {highest} |")

    suggested = suggest_threshold(report)
    best = max((max(row["right_scores"], default=0) for row in report.values()), default=0)
    thresholds = {round(10 * 1.5**n) for n in range(12)} | ({suggested} if suggested else set()) | {Settings().match_min_score}
    lines += ["", "Each cell: right song first and confident, then outside songs wrongly confident.", ""]
    lines += ["| threshold | " + " | ".join(report) + " |", "|---" * (len(report) + 1) + "|"]
    for threshold in sorted(value for value in thresholds if value <= max(best, suggested or 0, Settings().match_min_score)):
        cells = [f"{confident(row['right_scores'], threshold)}/{row['total']}, "
                 f"{confident(row['outside_scores'], threshold)}/{len(row['outside_scores'])}" for row in report.values()]
        lines.append(f"| {threshold} | " + " | ".join(cells) + " |")

    lines.append("")
    for name, row in report.items():
        if row["missed"]:
            missed = ", ".join(f"{song} x{count}" if count > 1 else song for song, count in Counter(row["missed"]).items())
            lines.append(f"Missed in {name}: {missed}")
    lines.append(f"\nSuggested MATCH_MIN_SCORE: {suggested or 'needs --outside songs'}")
    return "\n".join(lines)


def audio_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.iterdir() if path.suffix.lower() in AUDIO_SUFFIXES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--songs", type=Path, required=True, help="folder of songs to index")
    parser.add_argument("--outside", type=Path, help="folder of songs that are not in the catalogue")
    parser.add_argument("--recordings", type=Path, help="folder that record_tries.py saved to")
    parser.add_argument("--positions", type=int, default=5, help="clips taken from each song")
    parser.add_argument("--seconds", type=float, default=10)
    args = parser.parse_args()
    songs = audio_files(args.songs)
    if not songs:
        parser.error(f"no audio files in {args.songs}")
    outside = audio_files(args.outside) if args.outside else []
    print(format_report(run(songs, outside, args.seconds, args.positions, args.recordings)))


if __name__ == "__main__":
    main()
