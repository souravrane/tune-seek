import librosa
import numpy as np

from utils.logger import logger

SAMPLE_RATE = 8192
N_FFT = 2048
HOP_LENGTH = 512
MIN_ENERGY = 1e-6


class AudioError(Exception):
    """The audio cannot be used. The message is safe to show a visitor."""


def extract_fingerprint(audio_path, duration: float | None = None) -> list[tuple[int, int]]:
    """Return (frame, loudest frequency bin) pairs, skipping silent frames."""
    try:
        waveform, _ = librosa.load(audio_path, sr=SAMPLE_RATE, mono=True, duration=duration)
    except Exception as error:
        logger.info("Undecodable audio: %r", error)
        raise AudioError("Could not read that audio file.") from error

    fingerprint = []
    if len(waveform) >= N_FFT and np.sum(waveform**2) >= MIN_ENERGY:
        stft = np.abs(librosa.stft(waveform, n_fft=N_FFT, hop_length=HOP_LENGTH))
        audible = np.sum(stft, axis=0) >= MIN_ENERGY
        peaks = np.argmax(stft, axis=0)
        fingerprint = [(int(t), int(peaks[t])) for t in np.flatnonzero(audible)]
    if len(fingerprint) < 2:
        raise AudioError("That clip is silent or too short to match.")

    logger.debug("Fingerprinted %s: %d frames", audio_path, len(fingerprint))
    return fingerprint
