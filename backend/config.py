import os
from collections.abc import Mapping
from dataclasses import dataclass

MEGABYTE = 1024 * 1024


@dataclass(frozen=True)
class Settings:
    mongodb_uri: str = "mongodb://localhost:27017"
    db_name: str = "tune_seek"
    admin_password: str | None = None
    allowed_origins: tuple[str, ...] = ("http://localhost:3000",)
    match_min_score: int = 20
    max_songs: int = 20
    match_max_bytes: int = 10 * MEGABYTE
    upload_max_bytes: int = 30 * MEGABYTE
    match_seconds: int = 20
    match_rate_limit: int = 10  # per client address per minute
    admin_fail_limit: int = 5  # wrong passwords per client address per 15 minutes
    match_concurrency: int = 2  # clips fingerprinted at once
    match_queue_seconds: float = 20  # how long a clip waits its turn before "busy"


def load_settings(env: Mapping[str, str] = os.environ) -> Settings:
    """Read settings from the environment; a blank value counts as unset."""
    values = {}
    for name in ("mongodb_uri", "db_name", "admin_password"):
        if env.get(name.upper()):
            values[name] = env[name.upper()]
    for name in ("match_min_score", "max_songs"):
        if env.get(name.upper()):
            values[name] = int(env[name.upper()])
    origins = tuple(o.strip().rstrip("/") for o in env.get("ALLOWED_ORIGINS", "").split(",") if o.strip())
    if origins:
        values["allowed_origins"] = origins
    return Settings(**values)
