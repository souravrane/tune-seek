import pytest
from fastapi.testclient import TestClient

from config import Settings
from main import create_app


@pytest.fixture
def settings():
    return Settings(admin_password="test-admin-pw", match_rate_limit=1000)


@pytest.fixture
def client(settings):
    # Not used as a context manager, so the lifespan (which connects to MongoDB) never runs.
    return TestClient(create_app(settings, None))
