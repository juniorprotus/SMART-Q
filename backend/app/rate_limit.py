"""In-memory sliding-window rate limiter for authentication endpoints.

No external dependencies. Thread-safe via a single lock. State is transient
(in-memory) and resets on application restart.
"""

import threading
import time
from collections import defaultdict

from fastapi import HTTPException, Request, status

# --- Configuration -----------------------------------------------------------

WINDOW_SECONDS = 15 * 60  # 15 minutes
IP_LOGIN_LIMIT = 10
EMAIL_LOGIN_LIMIT = 5
IP_REGISTER_LIMIT = 5

# --- Internal state ----------------------------------------------------------

_lock = threading.Lock()
_windows: dict[str, list[float]] = defaultdict(list)
_last_cleanup = time.monotonic()


def _cleanup_expired(now: float) -> None:
    """Remove expired entries globally to prevent unbounded memory growth."""
    global _last_cleanup
    # Run cleanup at most once per window to avoid overhead on every request.
    if now - _last_cleanup < WINDOW_SECONDS:
        return
    _last_cleanup = now
    expired_keys = []
    for key, timestamps in _windows.items():
        timestamps[:] = [t for t in timestamps if now - t < WINDOW_SECONDS]
        if not timestamps:
            expired_keys.append(key)
    for key in expired_keys:
        del _windows[key]


def _check_and_record(key: str, limit: int, now: float) -> int | None:
    """Check whether *key* has exceeded *limit* within the window.

    Returns ``None`` if the request is allowed (and records the timestamp).
    Returns the number of seconds until the window opens if exceeded.
    Must be called while holding ``_lock``.
    """
    bucket = _windows[key]
    bucket[:] = [t for t in bucket if now - t < WINDOW_SECONDS]
    if len(bucket) >= limit:
        oldest = bucket[0]
        retry_after = int(WINDOW_SECONDS - (now - oldest)) + 1
        if retry_after < 1:
            retry_after = 1
        return retry_after
    bucket.append(now)
    return None


def _extract_ip(request: Request) -> str:
    # Do NOT trust X-Forwarded-For or similar headers (spoofable).
    if request.client is not None and request.client.host:
        return request.client.host
    return "unknown"


async def rate_limit_login(request: Request) -> None:
    """FastAPI dependency: enforce IP and email rate limits on login."""
    ip = _extract_ip(request)

    # Read body to extract email. Starlette caches the body so the endpoint's
    # Pydantic parsing still works.
    email = None
    try:
        body = await request.json()
        if isinstance(body, dict):
            raw_email = body.get("email")
            if isinstance(raw_email, str):
                email = raw_email.strip().lower()
    except Exception:
        pass

    now = time.monotonic()

    with _lock:
        _cleanup_expired(now)

        # Check IP limit
        retry_after = _check_and_record(f"ip:{ip}", IP_LOGIN_LIMIT, now)
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        # Check email limit (if email present)
        if email:
            retry_after = _check_and_record(
                f"email:{email}", EMAIL_LOGIN_LIMIT, now
            )
            if retry_after is not None:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Too many login attempts. Please try again later.",
                    headers={"Retry-After": str(retry_after)},
                )


async def rate_limit_register(request: Request) -> None:
    """FastAPI dependency: enforce IP rate limit on registration."""
    ip = _extract_ip(request)
    now = time.monotonic()

    with _lock:
        _cleanup_expired(now)

        retry_after = _check_and_record(f"ip:{ip}", IP_REGISTER_LIMIT, now)
        if retry_after is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many registration attempts. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )


def reset_rate_limits() -> None:
    """Clear all rate-limit state. Intended for test isolation only."""
    global _last_cleanup
    with _lock:
        _windows.clear()
        _last_cleanup = time.monotonic()
