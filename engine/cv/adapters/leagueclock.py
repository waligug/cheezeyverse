"""What a league's own files say about the calendar: the day its save sits on and where its schedule ends."""
from __future__ import annotations

from ..codec import LeagueDat
from ..export.htmltables import read_page
from ..export.parse_schedule import assign_days, parse_schedule

MAX_DAY = 400
FIRST_DAY = 1
FIRST_REGULAR = 15
FIRST_PLAYOFF = 187
OFFSEASON_DAY = 245
PRESEASON_DAYS = FIRST_REGULAR - FIRST_DAY
REGULAR_DAYS = FIRST_PLAYOFF - FIRST_REGULAR
PLAYOFF_DAYS = OFFSEASON_DAY - FIRST_PLAYOFF


def phase_at(day):
    """The phase a save on `day` is in, by the calendar measured in all three leagues (prep, college and pro
    are identical). END SEASON on screen, not this, decides when the playoffs are over."""
    if not day or day < FIRST_DAY or day > MAX_DAY:
        return None
    if day < FIRST_REGULAR:
        return "preseason"
    if day < FIRST_PLAYOFF:
        return "regular"
    if day < OFFSEASON_DAY:
        return "playoffs"
    return "offseason"


def schedule_bounds(games):
    """First and last regular-season game day and the first playoff day. Playoff games usually are not on
    the schedule until the regular season ends, so the day after the last regular game stands in."""
    regular = [g["day"] for g in games if g["phase"] == "regular"]
    if not regular:
        return {}
    playoffs = [g["day"] for g in games if g["phase"] == "playoffs"]
    return {"first_regular": min(regular), "last_regular": max(regular),
            "first_playoff": min(playoffs) if playoffs else max(regular) + 1}


def read_schedule(folder):
    path = folder / "schedule.htm"
    if not path.exists():
        return {}
    return schedule_bounds(assign_days(parse_schedule(read_page(path))))


def read_day(path):
    if not path.exists():
        return None
    found = LeagueDat.open(path).season_day()
    return found[0] if found else None


def read_clock(config, league):
    """{"day", "first_regular", "last_regular", "first_playoff"} for what could be read; {} when nothing."""
    out = {}
    try:
        folder = config.save_dir(league)
        if getattr(config, "engine", "fbpb3") == "zengm":
            from ..zengm.world import clock
            return clock(folder)
        day = read_day(folder / "league.dat")
        if day:
            out["day"] = day
        out.update(read_schedule(folder / "html"))
    except Exception:
        return {}
    return out


def lengths_from(clock, phase, day_in_phase):
    """(preseason, regular) lengths this clock implies for a league now in `phase`; None where unknown. The
    league's schedule wins; without one the measured calendar fills in for a save on a day it covers, and a save
    already in the playoffs ends the regular season instead of being simmed on with SIM DAY."""
    day, first, playoff = clock.get("day"), clock.get("first_regular"), clock.get("first_playoff")
    if day and (phase_at(day) == phase or (phase == "regular" and phase_at(day) == "playoffs")):
        first = first or FIRST_REGULAR
        playoff = playoff or FIRST_PLAYOFF
    if not day or day > MAX_DAY:
        return None, None
    if phase == "preseason" and first and day_in_phase == 0 and first > day:
        return first - day, None
    if phase == "regular" and playoff:
        return None, day_in_phase + max(0, playoff - day)
    return None, None
