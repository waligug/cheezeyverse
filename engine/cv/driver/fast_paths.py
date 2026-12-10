"""Experimental multi-day buttons, off unless CV_FAST_PATHS=1 and a probe record allows one."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import screens, simwatch
from .errors import DriverError
from .waits import CLOCK


class FastPathDisabled(DriverError):
    pass


GRID = {
    "sim_day": screens.HOTSEAT_SIM_DAY,
    "sim_preseason_or_hire_staff": screens.HOTSEAT_SIM_PRESEASON,
    "sim_to_game": screens.HOTSEAT_SIM_TO_GAME,
    "sim_to_playoffs_or_training_camps": screens.HOTSEAT_SIM_TO_PLAYOFFS,
    "end_season": screens.HOTSEAT_END_SEASON,
    "offseason": screens.HOTSEAT_OFFSEASON,
}


def probe_labels(surface) -> dict[str, str]:
    """Read every Hot Seat button label by OCR. Clicks only the Hot Seat tab."""
    surface.click(screens.NAV_HOT_SEAT)
    CLOCK.sleep(1)
    return {name: surface.button_text(point) for name, point in GRID.items()}


def read_label(surface, point, wait: float = 3.0) -> str:
    deadline = CLOCK.monotonic() + wait
    label = surface.button_text(point)
    while not label and CLOCK.monotonic() < deadline:
        CLOCK.sleep(0.25)
        label = surface.button_text(point)
    return label


@dataclass
class ProbeResult:
    name: str
    label_before: str
    seconds: float
    date_changed: bool
    saw_stop_simming: bool = False
    finished: bool = False
    error: str = ""
    message_boxes: list[str] = field(default_factory=list)
    end_season_after: bool = False
    note: str = "read the saved league's day with the codec and compare to the day before"


def probe_click(surface, name: str, timeout: float = simwatch.SIM_TO_PLAYOFFS_LIMIT) -> ProbeResult:
    """Click one candidate ONCE on a save copy and wait with the sim finish rule (STOP SIMMING gone, date
    still, FBPB3 idle), polling with cheap grabs only. The caller must have loaded a save copy and must save
    and read the day afterwards. Refuses unknown names."""
    point = GRID.get(name)
    if point is None:
        raise FastPathDisabled(f"unknown probe target {name!r}; known: {sorted(GRID)}")
    label = read_label(surface, point)
    started = CLOCK.monotonic()
    watch, error = simwatch.SimWatch(name), ""
    try:
        watch = simwatch.click_sim(surface, point, name, timeout)
    except DriverError as exc:
        error = str(exc)
    return ProbeResult(name, label, round(CLOCK.monotonic() - started, 1), watch.date_changes > 0,
                       watch.saw_stop_simming, not error, error, surface.message_boxes(),
                       surface.button_text(screens.HOTSEAT_END_SEASON) == "ENDSEASON")


class MultiDayButtons:
    def __init__(self, enabled: bool, record_path: Path):
        self.enabled, self.record_path = enabled, Path(record_path)

    def approved(self, name: str) -> dict | None:
        try:
            record = json.loads(self.record_path.read_text(encoding="utf-8")).get(name)
        except (OSError, ValueError):
            return None
        needed = {"label", "stops_at_season_end", "days_readable"}
        if record and record.get("approved") and needed <= set(record) \
                and record["stops_at_season_end"] and record["days_readable"]:
            return record
        return None

    def sim(self, surface, name: str, expected_days: int) -> int:
        if not self.enabled:
            raise FastPathDisabled("fast paths are disabled (CV_FAST_PATHS=0)")
        record = self.approved(name)
        if record is None:
            raise FastPathDisabled(f"{name!r} has no approved probe record in {self.record_path}")
        raise FastPathDisabled("multi-day sim is not implemented yet; probe first, then build "
                               "against the record (label, day delta, boundary behaviour)")


class InProcessMod:
    """Future: a DLL injected into FBPB3.exe to call the sim loop directly, no UI. Not started."""

    def available(self) -> bool:
        return False

    def sim_days(self, league_dat: Path, days: int) -> int:
        raise FastPathDisabled("the in-process mod does not exist yet")


def asdict_result(result: ProbeResult) -> dict:
    return asdict(result)
