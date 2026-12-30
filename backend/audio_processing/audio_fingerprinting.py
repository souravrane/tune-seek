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
WINDOW = (0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N_FFT) / N_FFT)).astype("float32")


class AudioError(Exception):
    """The audio cannot be used. The message is safe to show a visitor."""


def extract_fingerprint(audio_path, duration: float | None = None) -> list[tuple[int, int]]:
    """Return (frame, loudest frequency bin) pairs, skipping silent frames."""
    try:
        waveform = _decode(audio_path, MAX_SECONDS + 1 if duration is None else duration)
    except (OSError, subprocess.SubprocessError) as error:
        logger.info("Undecodable audio: %s", getattr(error, "stderr", None) or error)
        raise AudioError("Could not read that audio file.") from error
    if len(waveform) > MAX_SECONDS * SAMPLE_RATE:
        raise AudioError(f"That file is longer than {MAX_SECONDS // 60} minutes.")

    fingerprint = []
    if len(waveform) >= MIN_SECONDS * SAMPLE_RATE and np.sum(waveform**2) >= MIN_ENERGY:
        fingerprint = _loudest_bins(waveform)
    if len(fingerprint) < 2:
        raise AudioError("That clip is silent or too short to match.")

    logger.debug("Fingerprinted %s: %d frames", audio_path, len(fingerprint))
    return fingerprint


def _decode(audio_path, seconds: float) -> np.ndarray:
    """Decode to mono at SAMPLE_RATE. ffmpeg streams, so a long file never sits in memory at full quality."""
    command = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-format_whitelist", FFMPEG_FORMATS]
    command += ["-i", f"file:{audio_path}", "-map", "0:a:0", "-t", str(seconds)]
    command += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"]
    decoded = subprocess.run(command, check=True, capture_output=True, timeout=FFMPEG_TIMEOUT).stdout
    return np.frombuffer(decoded, dtype="<f4")


def _loudest_bins(waveform: np.ndarray) -> list[tuple[int, int]]:
    """Short-time Fourier transform, a block of frames at a time, keeping only each frame's loudest bin."""
    padded = np.pad(waveform, N_FFT // 2)  # so frame t is centred on sample t * HOP_LENGTH
    frames = np.lib.stride_tricks.sliding_window_view(padded, N_FFT)[::HOP_LENGTH]
    fingerprint = []
    for start in range(0, len(frames), FRAMES_PER_BLOCK):
        spectrum = np.abs(np.fft.rfft(frames[start : start + FRAMES_PER_BLOCK] * WINDOW, axis=1))
        audible = np.flatnonzero(spectrum.sum(axis=1) >= MIN_ENERGY)
        peaks = spectrum.argmax(axis=1)
        fingerprint += [(start + int(t), int(peaks[t])) for t in audible]
    return fingerprint
