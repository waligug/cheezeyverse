"""Phase steps beyond SIM DAY: preseason in one go, and the offseason rollover."""
from __future__ import annotations

from . import screens, simwatch
from .buttons import expect_action_button, expect_button, read_button, same, stage_signature, wait_stage_change
from .errors import DriverError
from .simdays import date_signature, sim_until_offseason

END_SEASON = ("END SEASON", screens.HOTSEAT_END_SEASON, False, 120)
OFFSEASON = ("OFFSEASON", screens.HOTSEAT_OFFSEASON, False, 120)
HIRE_STAFF = ("HIRE STAFF", screens.HOTSEAT_HIRE_STAFF, True, 120)
FREE_AGENCY = ("FREE AGENCY", screens.HOTSEAT_FREE_AGENCY, True, 900)
TRAINING_CAMPS = ("TRAINING CAMPS", screens.HOTSEAT_TRAINING_CAMPS, False, 120)
OFFSEASON_STEPS = {
    "prep": (END_SEASON, OFFSEASON, HIRE_STAFF, TRAINING_CAMPS),
    "college": (END_SEASON, OFFSEASON, HIRE_STAFF, TRAINING_CAMPS),
    "pro": (END_SEASON, OFFSEASON, HIRE_STAFF, FREE_AGENCY, TRAINING_CAMPS),
}


def offseason_steps(league):
    try:
        return OFFSEASON_STEPS[league]
    except KeyError:
        raise DriverError(f"no offseason step list for league {league!r}; known: {sorted(OFFSEASON_STEPS)}") from None


def sim_preseason(surface, timeout: float = simwatch.PRESEASON_LIMIT) -> simwatch.SimWatch:
    """A fresh league opens in Preseason and SIM DAY only plays exhibitions; nothing reaches the
    standings until this has been pressed. Measured ~10 s, day 1 to 15."""
    surface.click(screens.NAV_HOT_SEAT)
    expect_button(surface, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", require_idle=False)
    watch = simwatch.click_sim(surface, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", timeout)
    expect_button(surface, screens.HOTSEAT_SIM_DAY, "SIM DAY", require_idle=False)
    return watch


def sim_playoffs(surface, on_day=None) -> int:
    return sim_until_offseason(surface, on_day=on_day)


def run_offseason(surface, league, log=print) -> list[tuple[str, bool]]:
    """The league's offseason steps in order (pro has FREE AGENCY between HIRE STAFF and TRAINING CAMPS,
    on TRAINING CAMPS' pixel). Each button must read its step's label before it is clicked; anything else
    stops the rollover with nothing clicked. The game develops players here: the season's stats must have
    been exported BEFORE this runs."""
    steps = offseason_steps(league)
    surface.click(screens.NAV_HOT_SEAT)
    expect_button(surface, screens.HOTSEAT_END_SEASON, "END SEASON", timeout=30)
    seen: list[tuple[str, bool]] = []
    for number, (label, point, phase, proceed_wait) in enumerate(steps, 1):
        # One nav click per stage: two in a row fall inside the double-click interval.
        surface.click(screens.NAV_HOT_SEAT)
        read = read_button(surface, point, timeout=180)
        if not same(read, label):
            raise DriverError(f"{league} offseason step {number} of {len(steps)}: expected {label} at "
                              f"{tuple(point)}, the button reads {read!r}. No click was sent.")
        expect_button(surface, point, label, timeout=30)
        date_before, stage_before = date_signature(surface), stage_signature(surface)
        surface.click(point)
        if phase:
            expect_action_button(surface, timeout=60)
            surface.click(screens.PHASE_PROCESS_ALL)
            expect_button(surface, screens.PHASE_PROCESS_ALL, "PROCEED", timeout=proceed_wait)
            surface.click(screens.PHASE_PROCESS_ALL)
        wait_stage_change(surface, stage_before, timeout=max(120, proceed_wait // 3))
        seen.append((label, date_signature(surface) != date_before))
        log(f"{league} offseason: {label} done")
    return seen


__all__ = ["sim_preseason", "sim_playoffs", "run_offseason", "OFFSEASON_STEPS"]
