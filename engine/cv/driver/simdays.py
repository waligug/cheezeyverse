from __future__ import annotations

from . import screens, simwatch
from .buttons import expect_button
from .errors import DriverError, OffseasonReached, SeasonBoundary, SimTimeout
from .waits import CLOCK, wait_until_still


def date_signature(surface, cheap: bool = False) -> bytes:
    return surface.grab(screens.HOTSEAT_DATE_BOX, cheap).tobytes()


def end_season_visible(surface) -> bool:
    return surface.button_text(screens.HOTSEAT_END_SEASON) == "ENDSEASON"


def open_hot_seat(surface) -> None:
    surface.click(screens.NAV_HOT_SEAT)
    wait_until_still(lambda: surface.grab(None, True).tobytes(), 0.4, 15, 0.1)


def wait_for_new_day(surface, before: bytes, timeout: float, settle: float) -> bool:
    """Watch the 160x21 date label with a cheap BitBlt, act only on a PrintWindow that agrees. A
    covering window would otherwise read as a changed date, and a day wrongly called finished is a
    day never simmed. PrintWindow also checks once a second so a statically covered label cannot
    make the day time out and be clicked twice. After the date settles FBPB3 must also go idle."""
    end = CLOCK.monotonic() + timeout
    quiet_until, next_periodic = 0.0, CLOCK.monotonic() + 1.0
    while CLOCK.monotonic() < end:
        now = CLOCK.monotonic()
        suspect = date_signature(surface, cheap=True) != before and now >= quiet_until
        if suspect or now >= next_periodic:
            next_periodic = now + 1.0
            if date_signature(surface) != before:
                wait_until_still(lambda: surface.grab(screens.HOTSEAT_DATE_BOX, True).tobytes(),
                                 settle, 5, 0.1)
                if not simwatch.wait_cpu_idle(surface, simwatch.DAY_IDLE_HOLD, simwatch.DAY_IDLE_LIMIT):
                    raise SimTimeout(f"the date moved but FBPB3 stayed busy for {simwatch.DAY_IDLE_LIMIT}s "
                                     "after SIM DAY. Nothing else was clicked.")
                return True
            if end_season_visible(surface):
                raise OffseasonReached("END SEASON replaced SIM DAY")
            if surface.message_boxes():
                raise DriverError("a message box interrupted SIM DAY")
            quiet_until = now + 0.5
        CLOCK.sleep(0.05)
    return False


def sim_days(surface, n: int, days_left: int | None = None, allow_season_end: bool = False,
             timeout: float = 20, settle: float = 0.3, on_day=None) -> int:
    """Click SIM DAY n times, each as soon as the previous day finished (a day is ~1 s of work).

    Safety, in order of what it prevents:
    - n above days_left raises SeasonBoundary before a single click (unless allow_season_end).
    - END SEASON on screen raises OffseasonReached: past 6/21 the same pixel is DRAFT LOTTERY.
    - a day whose date does not move gets exactly one more click (owner-drawn buttons eat clicks);
      a second miss raises. timeout is ~13x the slowest day measured so a slow day is not clicked twice.
    """
    if n < 1:
        return 0
    if days_left is not None and n > days_left and not allow_season_end:
        raise SeasonBoundary(f"{n} days requested but only {days_left} remain in the regular season")
    done = [0]
    try:
        return _sim_loop(surface, n, timeout, settle, on_day, done)
    except OffseasonReached as exc:
        exc.days = done[0]
        raise


def _sim_loop(surface, n, timeout, settle, on_day, done) -> int:
    open_hot_seat(surface)
    for day in range(1, n + 1):
        before = date_signature(surface)
        for _ in range(2):
            if end_season_visible(surface):
                raise OffseasonReached("END SEASON is visible; SIM DAY has ended")
            expect_button(surface, screens.HOTSEAT_SIM_DAY, "SIM DAY", timeout=3, require_idle=False)
            surface.click(screens.HOTSEAT_SIM_DAY)
            if wait_for_new_day(surface, before, timeout, settle):
                break
            boxes = surface.message_boxes()
            if boxes:
                raise DriverError(f"day {day} of {n}: a message box is open instead of a new day: {boxes}")
        else:
            raise DriverError(f"day {day} of {n}: SIM DAY did not advance the calendar in {timeout}s, "
                              "twice. Look at the Hot Seat before retrying.")
        done[0] = day
        if on_day is not None:
            try:
                on_day(day, n)
            except Exception:
                pass
    return n


PLAYOFF_DAY_LIMIT = 70


def sim_until_offseason(surface, limit: int = PLAYOFF_DAY_LIMIT, on_day=None) -> int:
    """Playoffs: SIM DAY until END SEASON is read (measured: 58 clicks, day 187 to 245, in every league;
    days with no game still take a click). The count is only a ceiling."""
    try:
        sim_days(surface, limit, allow_season_end=True, on_day=on_day)
    except OffseasonReached as exc:
        return getattr(exc, "days", 0)
    raise DriverError(f"simmed {limit} days without reaching the offseason panel")

