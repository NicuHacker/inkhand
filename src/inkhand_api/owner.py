"""Owner-only mode: with INKHAND_OWNER_PASSWORD set, the API works for its owner and nobody else.

Visitors can still read /api/healthz, /api/config and /api/session, so the public site can show what
inkhand is and offer a sign-in. Everything else needs the session cookie that `POST /api/session` sets
after the right password. The cookie holds an HMAC of the password, never the password itself: it
survives restarts and stops working as soon as the password changes.
"""
from __future__ import annotations

import hashlib
import hmac
import threading
import time
from collections import deque

from fastapi import Request
from fastapi.responses import JSONResponse

COOKIE = "inkhand_owner"
MAX_AGE_S = 60 * 86400
PUBLIC = {("GET", "/api/healthz"), ("GET", "/api/config"), ("GET", "/api/session"), ("POST", "/api/session"),
          ("DELETE", "/api/session")}
WINDOW_S = 15 * 60
MAX_FAILS_PER_CLIENT = 10          # wrong passwords per client per window
MAX_FAILS_TOTAL = 50               # and from everyone together, against guessing from many addresses


def session_token(password: str) -> str:
    return hmac.new(password.encode(), b"inkhand owner session v1", hashlib.sha256).hexdigest()


def is_owner(request: Request, password: str | None) -> bool:
    if not password:
        return True                                    # owner mode is off: everyone may use the API
    return hmac.compare_digest(request.cookies.get(COOKIE, ""), session_token(password))


def needs_owner(request: Request) -> bool:
    path = request.url.path
    return (path.startswith("/api/") and request.method != "OPTIONS"
            and (request.method, path.rstrip("/")) not in PUBLIC)


def refuse() -> JSONResponse:
    return JSONResponse({"detail": "inkhand is private: sign in to use it."}, status_code=401)


class Throttle:
    """Counts wrong passwords in a sliding window, per client and in total."""

    def __init__(self):
        self._fails: dict[str, deque] = {}
        self._all: deque = deque()
        self._lock = threading.Lock()

    def _trim(self, q: deque, now: float) -> deque:
        while q and q[0] < now - WINDOW_S:
            q.popleft()
        return q

    def blocked(self, client: str) -> bool:
        now = time.monotonic()
        with self._lock:
            mine = self._trim(self._fails.get(client, deque()), now)
            return len(mine) >= MAX_FAILS_PER_CLIENT or len(self._trim(self._all, now)) >= MAX_FAILS_TOTAL

    def fail(self, client: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._fails.setdefault(client, deque()).append(now)
            self._all.append(now)


def client_of(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[0].strip() or (request.client.host if request.client else "?")
