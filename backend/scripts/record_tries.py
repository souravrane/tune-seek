"""Record each song through the laptop microphone once, so matching can be rechecked without new tries.

    python scripts/record_tries.py

Play each song from a phone or a speaker when asked. Recordings are saved next to the songs, outside
the repository. Stop with Ctrl+C at any time; the next run carries on where this one stopped.
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts.mic_test import audio_files, ffmpeg

HOME = Path.home() / "Music/tuneseek"
RATE = 48000
QUIET = 0.002


def pick_microphone(listing: str, wanted: str = "") -> tuple[int, str] | None:
    """Choose from ffmpeg's device listing: the wanted name, else the built-in microphone, else the first."""
    audio = listing.split("audio devices:", 1)[-1]
    devices = [(int(number), name) for number, name in re.findall(r"\] \[(\d+)\] (.+?)(?:\s+\[uid:.*)?$", audio, re.M)]
    if wanted:
        return next((device for device in devices if wanted.lower() in device[1].lower()), None)
    # Virtual devices such as BlackHole are often the default, and hear nothing in the room.
    built_in = (device for device in devices if "macbook" in device[1].lower() or "built-in" in device[1].lower())
    return next(built_in, devices[0] if devices else None)


def plan_tries(songs: Path, outside: Path, out: Path) -> list[Path]:
    """The recordings still to make: catalogue songs first, then the outside ones."""
    targets = [out / kind / f"{song.stem}.wav" for kind, folder in (("songs", songs), ("outside", outside))
               for song in audio_files(folder)]
    return [target for target in targets if not target.exists()]


def record(target: Path, seconds: float, source: list[str]) -> float:
    """Record to target and return its loudness. The file only appears once it is complete."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".partial")
    ffmpeg(*source, "-t", seconds, "-ac", 1, "-ar", RATE, "-f", "wav", partial)
    partial.rename(target)
    samples = np.frombuffer(ffmpeg("-i", target, "-f", "f32le", "pipe:1"), "<f4")
    return float(np.sqrt(np.mean(samples**2))) if len(samples) else 0.0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--songs", type=Path, default=HOME / "songs")
    parser.add_argument("--outside", type=Path, default=HOME / "outside")
    parser.add_argument("--out", type=Path, default=HOME / "recordings")
    parser.add_argument("--microphone", default="", help="part of the microphone's name, if not the built-in one")
    parser.add_argument("--seconds", type=float, default=10)
    args = parser.parse_args()

    listing = subprocess.run(["ffmpeg", "-hide_banner", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
                             capture_output=True, text=True).stderr
    microphone = pick_microphone(listing, args.microphone)
    if microphone is None:
        parser.error("no such microphone found")
    source = ["-f", "avfoundation", "-i", f":{microphone[0]}"]

    tries = plan_tries(args.songs, args.outside, args.out)
    print(f"Listening with: {microphone[1]}\n{len(tries)} to record, {args.seconds:g} seconds each.\n")
    done = 0
    while done < len(tries):
        target = tries[done]
        answer = input(f"[{done + 1}/{len(tries)}] Play \"{target.stem}\", then press Enter"
                       f" (s to skip{', r to redo the last one' if done else ''}): ").strip().lower()
        if answer == "s":
            done += 1
            continue
        if answer == "r" and done:
            done -= 1
            continue
        print("  Listening...", flush=True)
        try:
            level = record(target, args.seconds, source)
        except subprocess.CalledProcessError as error:
            sys.exit(f"  The microphone could not be opened: {error.stderr.decode(errors='replace').strip()}")
        if level < QUIET:
            target.unlink()
            print("  That was almost silent, so it was not kept. Turn the music up, and check that this terminal"
                  " may use the microphone (System Settings, Privacy & Security, Microphone).")
            continue
        print(f"  Saved (loudness {level:.3f}).")
        done += 1
    print(f"\nAll done. Recordings are in {args.out}")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Run it again to carry on.")
