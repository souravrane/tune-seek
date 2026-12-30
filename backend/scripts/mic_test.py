"""Measure matching against increasingly degraded clips, before trying a real microphone.

    python scripts/mic_test.py --songs DIR [--outside DIR] [--seconds 10]

Songs in --songs are indexed in memory; songs in --outside are only queried, to see how high a
wrong match can score. Nothing touches the database.
"""

import argparse
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from statistics import median

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from audio_processing.audio_fingerprinting import AudioError, extract_fingerprint
from audio_processing.hashing import create_hashes
from audio_processing.matcher import rank_matches

# Each step adds one more thing a phone in a room does to the music.
STEPS = [
    ("clean", ()),
    ("opus", ("opus",)),
    ("band", ("opus", "band")),
    ("noise", ("opus", "band", "noise")),
    ("echo", ("opus", "band", "noise", "echo")),
]
RATE = 48000
NOISE_RATIO = 0.1  # 20 dB below the clip
AUDIO_SUFFIXES = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".webm", ".mp4", ".aiff", ".aif"}


def ffmpeg(*args) -> bytes:
    command = ["ffmpeg", "-nostdin", "-v", "error", "-y", *map(str, args)]
    return subprocess.run(command, check=True, capture_output=True).stdout


def loudness(*source) -> float:
    samples = np.frombuffer(ffmpeg(*source, "-ac", 1, "-ar", RATE, "-f", "f32le", "pipe:1"), "<f4")
    return float(np.sqrt(np.mean(samples**2)))


def make_clip(src: Path, dst: Path, start: float, seconds: float, effects: tuple[str, ...]) -> None:
    source = ["-ss", start, "-t", seconds, "-i", src]
    graph = "[0:a]aformat=channel_layouts=mono:sample_rates=48000"
    if "band" in effects:
        graph += ",highpass=f=300,lowpass=f=3400"
    if "noise" in effects:
        pink = f"anoisesrc=color=pink:seed=1:sample_rate={RATE}:duration={seconds}"
        gain = NOISE_RATIO * loudness(*source) / loudness("-f", "lavfi", "-i", pink)
        graph += f"[music];{pink},volume={gain:.6f}[noise];[music][noise]amix=inputs=2:normalize=0"
    if "echo" in effects:
        graph += ",aecho=0.8:0.9:60|120:0.4|0.3"
    codec = ["-c:a", "libopus", "-b:a", "32k"] if "opus" in effects else ["-c:a", "pcm_s16le"]
    ffmpeg(*source, "-filter_complex", graph + "[out]", "-map", "[out]", *codec, "-f", "matroska", dst)


def song_seconds(path: Path) -> float:
    return len(ffmpeg("-i", path, "-ac", 1, "-ar", 1000, "-f", "s16le", "pipe:1")) / 2000


def run(songs: list[Path], outside: list[Path], seconds: float) -> dict:
    index = defaultdict(list)
    for song in songs:
        for hash_value, offset in create_hashes(extract_fingerprint(song)):
            index[hash_value].append({"tune_id": str(song), "hash": hash_value, "offset": offset})

    def find_hashes(values):
        return (row for value in values for row in index.get(value, ()))

    # Off the fingerprint's frame grid, as a real recording would be.
    starts = {path: max(0.0, song_seconds(path) / 2 - seconds / 2) + 0.137 for path in [*songs, *outside]}

    def rank(path, effects):
        with tempfile.TemporaryDirectory() as folder:
            clip = Path(folder) / "clip.mkv"
            make_clip(path, clip, starts[path], seconds, effects)
            try:
                return rank_matches(create_hashes(extract_fingerprint(clip)), find_hashes)
            except AudioError:
                return []

    report = {}
    for name, effects in STEPS:
        ranked = {path: rank(path, effects) for path in [*songs, *outside]}
        tops = {path: result[0][1] if result else 0 for path, result in ranked.items()}
        correct = [tops[song] for song in songs if ranked[song] and ranked[song][0][0] == str(song)]
        report[name] = {
            "hits": len(correct),
            "total": len(songs),
            "missed": [song.name for song in songs if not ranked[song] or ranked[song][0][0] != str(song)],
            "median_top": median(tops[song] for song in songs),
            "median_runner_up": median(ranked[song][1][1] if len(ranked[song]) > 1 else 0 for song in songs),
            "lowest_correct_top": min(correct, default=None),
            "outside_max_top": max((tops[path] for path in outside), default=None),
        }
    return report


def suggest_threshold(report: dict) -> int | None:
    """Halfway between the best wrong score on any clip and the worst right one on the hardest clips."""
    wrong = max((row["outside_max_top"] for row in report.values() if row["outside_max_top"] is not None), default=None)
    right = report["echo"]["lowest_correct_top"]
    if wrong is None or right is None or wrong >= right:
        return None
    return (wrong + right + 1) // 2


def format_report(report: dict) -> str:
    lines = [
        "| step | right song first | median score | median runner up | lowest right score | highest outside score |",
        "|---|---|---|---|---|---|",
    ]
    for name, row in report.items():
        cells = [row[key] if row[key] is not None else "n/a"
                 for key in ("median_top", "median_runner_up", "lowest_correct_top", "outside_max_top")]
        lines.append(f"| {name} | {row['hits']}/{row['total']} | " + " | ".join(map(str, cells)) + " |")
    lines += [f"\nMissed in {name}: {', '.join(row['missed'])}" for name, row in report.items() if row["missed"]]
    lines.append(f"\nSuggested MATCH_MIN_SCORE: {suggest_threshold(report) or 'no clean separation'}")
    return "\n".join(lines)


def audio_files(folder: Path) -> list[Path]:
    return sorted(path for path in folder.iterdir() if path.suffix.lower() in AUDIO_SUFFIXES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--songs", type=Path, required=True, help="folder of songs to index")
    parser.add_argument("--outside", type=Path, help="folder of songs that are not in the catalogue")
    parser.add_argument("--seconds", type=float, default=10)
    args = parser.parse_args()
    songs = audio_files(args.songs)
    if not songs:
        parser.error(f"no audio files in {args.songs}")
    print(format_report(run(songs, audio_files(args.outside) if args.outside else [], args.seconds)))


if __name__ == "__main__":
    main()
