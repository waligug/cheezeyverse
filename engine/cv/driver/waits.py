"""Polling helpers. Every deadline is time.monotonic(): this machine runs unattended and an NTP
step must never make a wait expire early or hang past its limit."""
from __future__ import annotations

import time


class Clock:
    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


CLOCK = Clock()

# Ceilings, not prices: each step finishes when the game says so. Named so tests can shrink them.
LOAD_LIMIT_FLOOR = 30
LOAD_RETRY_AFTER = 8
LOAD_MAX_CLICKS = 3
SAVE_LIMIT_FLOOR = 30
HTML_EXPORT_LIMIT = 900


def wait_for(cond, timeout: float, poll: float = 0.05) -> bool:
    """True as soon as cond() is. A raising cond counts as "not yet": VB6 rebuilds its window tree
    mid-transition and pywinauto throws on a control destroyed between listing and wrapping."""
    end = CLOCK.monotonic() + timeout
    while CLOCK.monotonic() < end:
        try:
            if cond():
                return True
        except Exception:
            pass
        CLOCK.sleep(poll)
    return False


def wait_until_still(grab, settle: float = 1.0, timeout: float = 60, poll: float = 0.15) -> bool:
    """Block until grab() has returned the same bytes for `settle` seconds."""
    end = CLOCK.monotonic() + timeout
    last, still_since = None, None
    while CLOCK.monotonic() < end:
        now = grab()
        if now != last:
            last, still_since = now, CLOCK.monotonic()
        elif CLOCK.monotonic() - still_since >= settle:
            return True
        CLOCK.sleep(poll)
    return False
