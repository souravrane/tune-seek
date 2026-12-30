import dataclasses
import io

import mongomock
import numpy as np
import pytest
import soundfile
from fastapi.testclient import TestClient

from audio_processing.audio_fingerprinting import extract_fingerprint
from audio_processing.hashing import create_hashes
from config import Settings
from main import create_app
from models.database import Catalogue

SR = 8192


def make_song(seed, seconds=12.0):
    """A repeatable tune: quarter-second sine tones at random pitches."""
    rng = np.random.default_rng(seed)
    t = np.arange(SR // 4) / SR
    tones = [np.sin(2 * np.pi * f * t) for f in rng.uniform(300, 3900, int(seconds * 4))]
    return (0.5 * np.concatenate(tones)).astype("float32")


def write_wav(tmp_path, samples, name, sr=SR, channels=1):
    path = tmp_path / name
    if channels == 2 and samples.ndim == 1:
        samples = np.column_stack([samples, samples])
    soundfile.write(path, samples, sr)
    return path


def wav_bytes(samples, sr=SR, channels=1):
    if channels == 2 and samples.ndim == 1:
        samples = np.column_stack([samples, samples])
    buffer = io.BytesIO()
    soundfile.write(buffer, samples, sr, format="WAV")
    return buffer.getvalue()


def clip(seed, start=3.1, seconds=6.0):
    """A slice of make_song(seed), starting off the fingerprint's frame grid like a real recording."""
    first = int(start * SR)
    return make_song(seed)[first : first + int(seconds * SR)]


def resample(samples, sr):
    seconds = np.arange(int(len(samples) * sr / SR)) / sr
    return np.interp(seconds, np.arange(len(samples)) / SR, samples).astype("float32")


@pytest.fixture
def settings():
    return Settings(admin_password="test-admin-pw", match_rate_limit=1000)


@pytest.fixture
def catalogue():
    catalogue = Catalogue(mongomock.MongoClient().db)
    catalogue.setup_indexes()
    return catalogue


@pytest.fixture
def client_with(settings, catalogue):
    # Not used as a context manager, so the lifespan (which connects to MongoDB) never runs.
    def build(**overrides):
        return TestClient(create_app(dataclasses.replace(settings, **overrides), catalogue))

    return build


@pytest.fixture
def client(client_with):
    return client_with()


@pytest.fixture
def indexed(catalogue, tmp_path_factory):
    folder = tmp_path_factory.mktemp("songs")
    songs = {}
    for seed in (1, 2, 3, 4):
        path = write_wav(folder, make_song(seed), f"{seed}.wav")
        songs[seed] = catalogue.add_song(f"Song {seed}", "Test Artist", create_hashes(extract_fingerprint(path)))
    return songs
