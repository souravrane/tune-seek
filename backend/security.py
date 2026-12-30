import hmac
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request

TOO_MANY_MATCHES = "Too many tries. Wait a minute and try again."

PRUNE_ABOVE = 1000


class RateLimiter:
    """Sliding-window limit per key, held in memory (so it needs a single worker)."""

    def __init__(self, limit: int, window_seconds: float, clock=time.monotonic):
        self.limit = limit
        self.window = window_seconds
        self.clock = clock
        self._hits = defaultdict(deque)
        self._lock = Lock()

    def allow(self, key: str) -> bool:
        """Record a hit and return True, or return False when the key is over its limit."""
        with self._lock:
            if len(self._hits) > PRUNE_ABOVE:
                self._prune()
            hits = self._recent(key)
            if len(hits) >= self.limit:
                return False
            hits.append(self.clock())
            return True

    def blocked(self, key: str) -> bool:
        """Whether the key is over its limit, without recording a hit."""
        with self._lock:
            return len(self._recent(key)) >= self.limit

    def _recent(self, key: str) -> deque:
        hits = self._hits[key]
        while hits and hits[0] <= self.clock() - self.window:
            hits.popleft()
        return hits

    def _prune(self) -> None:
        for key in list(self._hits):
            if not self._recent(key):
                del self._hits[key]


def client_address(request: Request) -> str:
    """The visitor's address, for rate limiting.

    Render sits behind Cloudflare, which sets CF-Connecting-IP itself. X-Forwarded-For is
    deliberately ignored: Render only appends to it, so a client can forge its first entry.
    """
    return request.headers.get("CF-Connecting-IP") or (request.client.host if request.client else "unknown")


def require_admin(request: Request) -> None:
    """Allow the request only with the admin password, and slow down guessing."""
    state, address = request.app.state, client_address(request)
    if state.admin_limiter.blocked(address):
        raise HTTPException(429, "Too many wrong tries. Wait 15 minutes.")
    given = request.headers.get("X-Admin-Password", "").encode()
    if not hmac.compare_digest(given, state.settings.admin_password.encode()):
        state.admin_limiter.allow(address)
        raise HTTPException(401, "Wrong admin password.")
