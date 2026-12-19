"""In-process login throttling keyed by account.

Failed logins are counted per normalized email (stored only as a SHA-256
digest) in a sliding window. Keys are not per client IP: behind Render's proxy
the peer address is the proxy, and X-Forwarded-For is client-controlled unless
a trusted proxy list is configured.

State is per process. With several workers or instances, each keeps its own
counters, so the effective limit is multiplied by the process count.
"""

import hashlib
import math
import time
from collections import OrderedDict, deque
from threading import Lock

_MAX_TRACKED_KEYS = 10_000


class LoginThrottle:
    def __init__(self) -> None:
        self._failures: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    @staticmethod
    def _key(identifier: str) -> str:
        return hashlib.sha256(identifier.encode("utf-8")).hexdigest()

    def retry_after(self, identifier: str, *, limit: int, window_seconds: int) -> int:
        """Return seconds until another attempt is allowed, or 0 when allowed now."""
        key = self._key(identifier)
        now = time.monotonic()
        with self._lock:
            attempts = self._failures.get(key)
            if not attempts:
                return 0
            while attempts and attempts[0] <= now - window_seconds:
                attempts.popleft()
            if not attempts:
                del self._failures[key]
                return 0
            if len(attempts) < limit:
                return 0
            return max(1, math.ceil(attempts[0] + window_seconds - now))

    def record_failure(self, identifier: str, *, limit: int) -> None:
        key = self._key(identifier)
        with self._lock:
            attempts = self._failures.pop(key, None) or deque(maxlen=limit)
            attempts.append(time.monotonic())
            self._failures[key] = attempts
            while len(self._failures) > _MAX_TRACKED_KEYS:
                self._failures.popitem(last=False)

    def reset(self, identifier: str | None = None) -> None:
        with self._lock:
            if identifier is None:
                self._failures.clear()
            else:
                self._failures.pop(self._key(identifier), None)


login_throttle = LoginThrottle()
