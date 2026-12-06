"""
SmartFace Attend - Rate Limiting Module
In-memory sliding window rate limiter for brute-force and DoS protection.
Configurable via environment variables.
"""
import os
import time
from collections import defaultdict
from typing import Dict, List
from fastapi import Request, HTTPException, status


class SlidingWindowRateLimiter:
    """
    In-memory sliding window rate limiter per client IP address.
    Thread-safe for standard ASGI async workers.
    """
    def __init__(self):
        # Maps key -> list of timestamps
        self._requests: Dict[str, List[float]] = defaultdict(list)
        self._last_cleanup = time.time()

    def _cleanup(self, now: float):
        """Periodically purge entries older than 2 minutes to prevent memory growth."""
        if now - self._last_cleanup > 60.0:
            threshold = now - 120.0
            keys_to_delete = []
            for key, timestamps in self._requests.items():
                self._requests[key] = [t for t in timestamps if t > threshold]
                if not self._requests[key]:
                    keys_to_delete.append(key)
            for key in keys_to_delete:
                del self._requests[key]
            self._last_cleanup = now

    def check(self, key: str, max_requests: int, window_seconds: int = 60) -> None:
        """
        Check if request is permitted. If limit is exceeded, raises HTTP 429.
        """
        now = time.time()
        self._cleanup(now)

        window_start = now - window_seconds
        timestamps = [t for t in self._requests[key] if t > window_start]
        self._requests[key] = timestamps

        if len(timestamps) >= max_requests:
            retry_after = int(window_seconds - (now - timestamps[0])) + 1
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Rate limit exceeded. Maximum {max_requests} requests per minute allowed.",
                headers={"Retry-After": str(max(1, retry_after))},
            )

        self._requests[key].append(now)


limiter = SlidingWindowRateLimiter()

# Environment variable configurable limits (per 60 seconds)
LOGIN_RATE_LIMIT = int(os.getenv("RATE_LIMIT_LOGIN_PER_MINUTE", "10"))
CV_RATE_LIMIT = int(os.getenv("RATE_LIMIT_CV_PER_MINUTE", "60"))
API_RATE_LIMIT = int(os.getenv("RATE_LIMIT_API_PER_MINUTE", "180"))


def get_client_ip(request: Request) -> str:
    """Extract client IP, respecting X-Forwarded-For if behind a proxy."""
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


def limit_login(request: Request):
    """Rate limiter dependency for login and credential endpoints."""
    ip = get_client_ip(request)
    limiter.check(f"login:{ip}", max_requests=LOGIN_RATE_LIMIT, window_seconds=60)


def limit_cv(request: Request):
    """Rate limiter dependency for compute-heavy CV / face processing endpoints."""
    ip = get_client_ip(request)
    limiter.check(f"cv:{ip}", max_requests=CV_RATE_LIMIT, window_seconds=60)


def limit_api(request: Request):
    """Rate limiter dependency for general API endpoints."""
    ip = get_client_ip(request)
    limiter.check(f"api:{ip}", max_requests=API_RATE_LIMIT, window_seconds=60)
