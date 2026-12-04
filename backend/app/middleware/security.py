import time
from collections import defaultdict, deque

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.errors import AppError


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        return response


class SlidingWindowLimiter:
    """Small in-process limiter (per client IP). Use a shared store (e.g. Redis) behind multiple workers."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str, limit: int, window: float = 60.0) -> None:
        now = time.monotonic()
        q = self._hits[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            raise AppError(429, "RATE_LIMITED", "Too many attempts. Please try again later.")
        q.append(now)

    def reset(self) -> None:
        self._hits.clear()


login_limiter = SlidingWindowLimiter()


def check_login_rate(request: Request) -> None:
    ip = request.client.host if request.client else "unknown"
    login_limiter.check(f"login:{ip}", get_settings().login_rate_limit_per_minute)
