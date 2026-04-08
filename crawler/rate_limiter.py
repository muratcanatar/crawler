"""
Token-bucket rate limiter.

Tokens refill continuously at `rate` per second up to `capacity`.
Each request consumes one token; callers block until a token is available.
"""
import threading
import time


class TokenBucketRateLimiter:
    def __init__(self, rate: float, capacity: int):
        """
        rate     – tokens refilled per second (max sustained req/s)
        capacity – burst size (number of tokens the bucket can hold)
        """
        self._rate = rate
        self._capacity = float(capacity)
        self._tokens = float(capacity)
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def acquire(self, timeout: float = 30.0) -> bool:
        """Block until a token is available, or timeout seconds pass."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            with self._lock:
                self._refill()
                if self._tokens >= 1.0:
                    self._tokens -= 1.0
                    return True
            time.sleep(0.05)
        return False

    @property
    def is_throttled(self) -> bool:
        with self._lock:
            self._refill()
            return self._tokens < 1.0

    def _refill(self) -> None:
        now = time.monotonic()
        elapsed = now - self._last_refill
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._last_refill = now
