"""Phase steps beyond SIM DAY: preseason in one go, and the offseason rollover."""
from __future__ import annotations

from . import screens
from .buttons import (expect_action_button, expect_button, read_button, same, stage_signature,
                      wait_stage_change)
from .errors import DriverError
from .simdays import date_signature, sim_until_offseason


def sim_preseason(surface, wait: float = 90) -> None:
    """A fresh league opens in Preseason and SIM DAY only plays exhibitions; nothing reaches the
    standings until this has been pressed."""
    surface.click(screens.NAV_HOT_SEAT)
    expect_button(surface, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON")
    before = stage_signature(surface)
    surface.click(screens.HOTSEAT_SIM_PRESEASON)
    wait_stage_change(surface, before, timeout=max(120, wait * 2))
    expect_button(surface, screens.HOTSEAT_SIM_DAY, "SIM DAY")


def sim_playoffs(surface, on_day=None) -> int:
    return sim_until_offseason(surface, on_day=on_day)


def run_offseason(surface, log=print) -> list[tuple[str, bool]]:
    """END SEASON -> OFFSEASON -> HIRE STAFF -> TRAINING CAMPS, driven by what the button says.

    With full finances FREE AGENCY sits between and shares TRAINING CAMPS' pixel, so the button is
    read AFTER navigating, twice in a row, and blank means "wait longer", not "absent". The panel
    replaces the sim buttons when it finishes, so a sim button on that pixel means done. The game
    develops players here: the season's stats must have been exported BEFORE this runs."""
    surface.click(screens.NAV_HOT_SEAT)
    expect_button(surface, screens.HOTSEAT_END_SEASON, "END SEASON", timeout=30)
    seen: list[tuple[str, bool]] = []
    head = (("END SEASON", screens.HOTSEAT_END_SEASON, False, 120),
            ("OFFSEASON", screens.HOTSEAT_OFFSEASON, False, 120),
            ("HIRE STAFF", screens.HOTSEAT_HIRE_STAFF, True, 120))
    tail = ((None, screens.HOTSEAT_TRAINING_CAMPS, None, 0),) * 4
    for label, point, phase, proceed_wait in head + tail:
        # One nav click per stage: two in a row fall inside the double-click interval.
        surface.click(screens.NAV_HOT_SEAT)
        if label is None:
            read = read_button(surface, point, timeout=180)
            if same(read, "TRAININGCAMPS"):
                label, phase, proceed_wait = "TRAINING CAMPS", False, 120
            elif same(read, "FREEAGENCY"):
                if any(done == "FREE AGENCY" for done, _ in seen):
                    raise DriverError("FREE AGENCY is still on the button after it was run; the "
                                      "stage did not advance. No further click was sent.")
                label, phase, proceed_wait = "FREE AGENCY", True, 900
            elif any(same(read, w) for w in screens.SIM_BUTTON_WORDS):
                log(f"offseason panel has given way to {read}; rollover over")
                return seen
            else:
                raise DriverError(f"offseason stalled at {tuple(point)}: the button reads {read!r}")
        expect_button(surface, point, label, timeout=180)
        date_before, stage_before = date_signature(surface), stage_signature(surface)
        surface.click(point)
        if phase:
            expect_action_button(surface, timeout=60)
            surface.click(screens.PHASE_PROCESS_ALL)
            expect_button(surface, screens.PHASE_PROCESS_ALL, "PROCEED", timeout=proceed_wait)
            surface.click(screens.PHASE_PROCESS_ALL)
        wait_stage_change(surface, stage_before, timeout=max(60, 120, proceed_wait // 3))
        seen.append((label, date_signature(surface) != date_before))
        log(f"offseason: {label} done")
        if label == "TRAINING CAMPS":
            return seen
    raise DriverError("the offseason never finished: neither TRAINING CAMPS nor a sim button was reached")


__all__ = ["sim_preseason", "sim_playoffs", "run_offseason"]
