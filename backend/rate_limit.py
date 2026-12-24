"""A small in-memory rate limiter.

"At most N events per key within the last W seconds", where the key is a
client's IP address. For each key it remembers the times of recent events and
forgets the ones older than the window (a sliding window).

Honest limits of this approach:
- It lives in this process's memory. Restarting the server forgets everything,
  and two server processes would each count separately.
- It counts per IP address. Everyone on one university Wi-Fi shares an IP and
  shares the limit, while an attacker with a VPN gets a fresh IP at will.
A real company would keep the counters in a shared store such as Redis and put
a CAPTCHA or a login in front of the form.
"""

import threading
import time
from collections import defaultdict, deque
from typing import Callable

# Above this many keys, the ones with no recent event are thrown away, so that
# a flood from many addresses cannot fill the server's memory.
MAX_IDLE_KEYS = 10_000


class RateLimiter:
    def __init__(
        self,
        max_events: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.max_events = max_events
        self.window_seconds = window_seconds
        self._clock = clock  # passed in so tests can control time
        self._events: dict[str, deque] = defaultdict(deque)
        # FastAPI answers requests in several threads. Without the lock, a
        # burst could be checked all at once before any of it is counted.
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        """Record one event for this key. False means the limit is reached."""
        with self._lock:
            now = self._clock()
            if len(self._events) > MAX_IDLE_KEYS:
                self._forget_idle_keys(now)
            events = self._events[key]
            # Drop events that have left the window.
            while events and now - events[0] >= self.window_seconds:
                events.popleft()
            if len(events) >= self.max_events:
                return False
            events.append(now)
            return True

    def _forget_idle_keys(self, now: float) -> None:
        for key in list(self._events):
            events = self._events[key]
            if not events or now - events[-1] >= self.window_seconds:
                del self._events[key]

    def reset(self) -> None:
        self._events.clear()
