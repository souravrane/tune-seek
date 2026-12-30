import mongomock
import numpy as np
import pytest
import soundfile
from fastapi.testclient import TestClient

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


@pytest.fixture
def settings():
    return Settings(admin_password="test-admin-pw", match_rate_limit=1000)


@pytest.fixture
def catalogue():
    catalogue = Catalogue(mongomock.MongoClient().db)
    catalogue.setup_indexes()
    return catalogue


@pytest.fixture
def client(settings, catalogue):
    # Not used as a context manager, so the lifespan (which connects to MongoDB) never runs.
    return TestClient(create_app(settings, catalogue))
