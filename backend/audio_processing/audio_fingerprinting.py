import subprocess

import numpy as np

from utils.logger import logger

SAMPLE_RATE = 8192
N_FFT = 2048
HOP_LENGTH = 512
MIN_ENERGY = 1e-6
MIN_SECONDS = 1  # shorter clips can line up with almost anything
MAX_SECONDS = 15 * 60
FRAMES_PER_BLOCK = 512
FFMPEG_TIMEOUT = 600  # a 15 minute song takes minutes on a tenth of a CPU
# Real audio containers only. Playlist formats would let an upload point ffmpeg at other files or addresses.
FFMPEG_FORMATS = "matroska,webm,mov,mp4,m4a,3gp,aac,mp3,ogg,flac,wav,aiff,amr,asf"
# Which spectrogram cells count as peaks. Tuned in docs/mic-test-results.md; changing any of these means
# adding every song again, because old and new fingerprints do not match.
LOW_BIN, HIGH_BIN = 62, 950  # 250 to 3800 Hz: what a phone speaker plays and a phone microphone hears
NEAR_FRAMES, NEAR_BINS = 3, 8  # a peak is the largest cell this far around it
BANDS = 6  # equally wide by ear, each with its own allowance, so bass cannot use it all up
PEAKS_PER_BAND = 3  # within half a second either side
FLOOR = 1e-3  # 60 dB below the loudest cell nearby; anything quieter is an artefact
WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)).astype("float32")


class AudioError(Exception):
    """The audio cannot be used. The message is safe to show a visitor."""


def extract_fingerprint(audio_path, duration: float | None = None) -> list[tuple[int, int]]:
    """Return the strongest spectrogram peaks as (frame, frequency bin), in time order."""
    try:
        waveform = _decode(audio_path, MAX_SECONDS + 1 if duration is None else duration)
    except (OSError, subprocess.SubprocessError) as error:
        logger.info("Undecodable audio: %s", getattr(error, "stderr", None) or error)
        raise AudioError("Could not read that audio file.") from error
    if len(waveform) > MAX_SECONDS * SAMPLE_RATE:
        raise AudioError(f"That file is longer than {MAX_SECONDS // 60} minutes.")

    fingerprint = []
    if len(waveform) >= MIN_SECONDS * SAMPLE_RATE and np.sum(waveform**2) >= MIN_ENERGY:
        fingerprint = _find_peaks(waveform)
    if len(fingerprint) < 2:
        raise AudioError("That clip is silent or too short to match.")

    logger.debug("Fingerprinted %s: %d peaks", audio_path, len(fingerprint))
    return fingerprint


def _decode(audio_path, seconds: float) -> np.ndarray:
    """Decode to mono at SAMPLE_RATE. ffmpeg streams, so a long file never sits in memory at full quality."""
    command = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", FFMPEG_FORMATS]
    command += ["-i", f"file:{audio_path}", "-map", "0:a:0", "-t", str(seconds)]
    command += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"]
    decoded = subprocess.run(command, check=True, capture_output=True, timeout=FFMPEG_TIMEOUT).stdout
    return np.frombuffer(decoded, dtype="<f4")


def _find_peaks(waveform: np.ndarray) -> list[tuple[int, int]]:
    """Local maxima of the spectrogram, thinned to the strongest in each band around each moment."""
    padded = np.pad(waveform, N_FFT // 2)  # so frame t is centred on sample t * HOP_LENGTH
    frames = np.lib.stride_tricks.sliding_window_view(padded, N_FFT)[::HOP_LENGTH]
    # Neighbours outside the range are looked at too, or hum just below it would leak in as a false peak.
    lowest = max(0, LOW_BIN - NEAR_BINS)
    found = []
    for start in range(0, len(frames), FRAMES_PER_BLOCK):
        # Take in the neighbours on either side, so a block's edge looks like any other frame.
        first, last = max(0, start - NEAR_FRAMES), min(len(frames), start + FRAMES_PER_BLOCK + NEAR_FRAMES)
        cells = np.abs(np.fft.rfft(frames[first:last] * WINDOW, axis=1))[:, lowest : HIGH_BIN + NEAR_BINS + 1]
        nearby = _running_max(_running_max(cells, NEAR_BINS, axis=1), NEAR_FRAMES, axis=0)
        loudest = _running_max(cells[:, LOW_BIN - lowest :].max(axis=1), NEAR_FRAMES, axis=0)[:, None]
        times, bins = np.nonzero((cells == nearby) & (cells > FLOOR * loudest) & (cells > MIN_ENERGY))
        sizes = cells[times, bins]
        times, bins = times + first, bins + lowest
        kept = (times >= start) & (times < start + FRAMES_PER_BLOCK) & (bins >= LOW_BIN) & (bins <= HIGH_BIN)
        found.append((times[kept], bins[kept], sizes[kept]))
    times, bins, sizes = (np.concatenate(part) for part in zip(*found))

    edges = np.geomspace(LOW_BIN, HIGH_BIN + 1, BANDS + 1)[1:-1]
    bands = np.searchsorted(edges, bins, side="right")
    keep = np.zeros(len(times), bool)
    for band in range(BANDS):
        members = np.flatnonzero(bands == band)
        keep[members] = _stronger_neighbours(times[members], sizes[members]) < PEAKS_PER_BAND
    return [(int(t), int(b)) for t, b in zip(times[keep], bins[keep])]


def _running_max(values: np.ndarray, reach: int, axis: int) -> np.ndarray:
    """The largest value within reach on either side, along one axis."""
    pads = [(reach, reach) if a == axis else (0, 0) for a in range(values.ndim)]
    return np.lib.stride_tricks.sliding_window_view(np.pad(values, pads), 2 * reach + 1, axis=axis).max(axis=-1)


def _stronger_neighbours(times: np.ndarray, sizes: np.ndarray) -> np.ndarray:
    """For each peak, how many stronger ones lie within half a second.

    Counting around each peak, rather than per fixed second, gives a clip and its song the same
    answer wherever the clip starts.
    """
    reach = SAMPLE_RATE // 2 // HOP_LENGTH
    stronger = np.zeros(len(times), int)
    for lag in range(1, len(times)):
        close = times[lag:] - times[:-lag] <= reach
        if not close.any():
            break
        later_wins = sizes[lag:] > sizes[:-lag]
        stronger[:-lag] += close & later_wins
        stronger[lag:] += close & ~later_wins
    return stronger
