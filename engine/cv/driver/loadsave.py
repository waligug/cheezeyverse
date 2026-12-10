from __future__ import annotations

from pathlib import Path

from . import screens, waits
from .errors import DriverError
from .saves import file_mark, row_for
from .waits import CLOCK, wait_for, wait_until_still


def _still(surface, settle=0.5, timeout=30, poll=0.1):
    return wait_until_still(lambda: surface.grab(None, True).tobytes(), settle, timeout, poll)


def load_row(surface, row: int, wait: float = 20) -> None:
    """Top-bar LOAD, never the title screen's LOAD CAREER (that does nothing inside a loaded league
    and silently leaves the previous one loaded). Every click is retried because a click is not an
    arrival: first loads after a crash and RDP reconnects both lose clicks."""
    surface.forget_load_handle()
    for _ in range(3):
        surface.click(screens.TOP_LOAD)
        if wait_for(lambda: surface.load_screen_open(unknown=False), 10):
            break
        crash = surface.runtime_error()
        if crash:
            raise DriverError(f"FBPB3 crashed opening the Load screen: {crash}")
        try:
            surface.dismiss_all()
        except Exception:
            pass
    else:
        raise DriverError("the Load Saved Game screen never appeared after 3 clicks")

    x, y = screens.LOAD_FIRST_ROW
    for _ in range(3):
        surface.click((x, y + row * screens.LOAD_ROW_HEIGHT))
        if wait_for(surface.load_button_enabled, 5):
            break
        crash = surface.runtime_error()
        if crash:
            raise DriverError(f"FBPB3 crashed selecting row {row}: {crash}")
        CLOCK.sleep(2)
    else:
        raise DriverError(f"row {row} did not select a save after 3 clicks")

    # The signal is the Load screen going away, not the picture settling: while VB6 reads league.dat
    # it stops pumping messages and an unresponsive window repaints identically every poll.
    limit = max(waits.LOAD_LIMIT_FLOOR, wait * 3)
    deadline = CLOCK.monotonic() + limit
    surface.click(screens.LOAD_BUTTON)
    clicks, retry_at = 1, CLOCK.monotonic() + waits.LOAD_RETRY_AFTER
    while surface.load_screen_open(unknown=True):
        now = CLOCK.monotonic()
        crash = surface.runtime_error()
        if crash:
            raise DriverError(f"FBPB3 crashed loading row {row}: {crash}")
        if now > deadline:
            raise DriverError(f"row {row} was still on the Load screen {limit}s after LOAD was "
                              f"clicked {clicks} time(s)")
        # Re-click only a responsive window still showing an enabled LOAD: a real load hangs the
        # window, and a click queued behind it would fire on whatever screen comes next.
        if now > retry_at and clicks < waits.LOAD_MAX_CLICKS and not surface.window_hung():
            try:
                enabled = surface.load_button_enabled()
            except Exception:
                enabled = False
            if enabled:
                surface.click(screens.LOAD_BUTTON)
                clicks += 1
            retry_at = now + waits.LOAD_RETRY_AFTER
        CLOCK.sleep(0.25)
    _still(surface)


def load_by_name(surface, leaguedata: Path, name: str, wait: float = 20) -> None:
    load_row(surface, row_for(leaguedata, name), wait)


def save_current(surface, league_dat: Path, wait: float = 15) -> None:
    """Top-bar SAVE with the prefilled name. Waits for league.dat to move AND stop growing: mtime
    moves when the write begins, and a half-written file must never reach the export. One retry,
    because the caller exits without saving and a stalled save would throw the sim away."""
    try:
        return _save_once(surface, league_dat, wait)
    except DriverError as exc:
        if "did not finish writing" not in str(exc):
            raise
        crash = surface.runtime_error()
        if crash:
            raise DriverError(f"{exc}; FBPB3 showed a run-time error: {crash}") from exc
        try:
            surface.dismiss_all()
        except Exception:
            pass
        CLOCK.sleep(1)
        return _save_once(surface, league_dat, wait)


def _save_once(surface, league_dat: Path, wait: float) -> None:
    limit = max(waits.SAVE_LIMIT_FLOOR, wait * 6)
    before = file_mark(league_dat)
    surface.click(screens.TOP_SAVE)
    if not _still(surface, 0.4, 15):
        raise DriverError("save name dialog did not settle")
    surface.click(screens.SAVE_NAME_OK)
    end = CLOCK.monotonic() + limit
    last, quiet_since = before, None
    while CLOCK.monotonic() < end:
        mark = file_mark(league_dat)
        if mark != last:
            last, quiet_since = mark, CLOCK.monotonic()
        elif (mark is not None and mark != before and mark[1] > 0 and quiet_since is not None
              and CLOCK.monotonic() - quiet_since >= 1.0):
            if not _still(surface, 0.4, 30):
                raise DriverError("save window did not settle after writing")
            if file_mark(league_dat) == mark:
                return
            quiet_since = None
        CLOCK.sleep(0.1)
    raise DriverError(f"save did not finish writing {league_dat} within {limit}s")
