from dataclasses import dataclass, field, replace

PHASES = ("preseason", "regular", "playoffs", "offseason")
ONE_GO = ("preseason", "playoffs", "offseason")
DEFAULT_LEAGUES = (("prep", 14, 172), ("college", 14, 172), ("pro", 14, 172))


class PhaseComplete(Exception):
    pass


class StaleSim(Exception):
    pass


@dataclass(frozen=True)
class CalendarConfig:
    """Phase lengths per league: (key, preseason days, regular-season days). A regular sim is days_per_sim, and
    the last one runs to the end of that league's regular season (172 days: 11 sims of 14, then one of 18).
    Preseason, playoffs and the offseason are one sim each; playoff_days is only the planned length (the driver
    sims until END SEASON shows, measured at 58 days, day 187 to 245, in every league)."""
    days_per_sim: int = 14
    playoff_days: int = 58
    offseason_days: int = 14
    leagues: tuple = DEFAULT_LEAGUES

    def keys(self):
        return tuple(k for k, _, _ in self.leagues)

    def length(self, league, phase):
        if phase == "playoffs":
            return self.playoff_days
        if phase == "offseason":
            return self.offseason_days
        row = next((r for r in self.leagues if r[0] == league), None)
        if row is None:
            raise KeyError(league)
        return row[1] if phase == "preseason" else row[2]

    def with_lengths(self, league, preseason=None, regular=None):
        rows = tuple((k, pre if preseason is None else preseason, reg if regular is None else regular) if k == league
                     else (k, pre, reg) for k, pre, reg in self.leagues)
        return replace(self, leagues=rows)


@dataclass(frozen=True)
class CalendarState:
    """phase/day_in_phase describe the earliest league; `leagues` holds each league's own phase and day.
    A state without `leagues` has every league on phase/day_in_phase."""
    season: int
    phase: str = "preseason"
    day_in_phase: int = 0
    sims_in_phase: int = 0
    sims_in_season: int = 0
    leagues: dict = field(default_factory=dict)

    def to_dict(self):
        return dict(self.__dict__, leagues={k: dict(v) for k, v in self.leagues.items()})

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


@dataclass(frozen=True)
class SimPlan:
    """phase is the earliest league's phase and names the sim; legs say what each league does in it."""
    season: int
    phase: str
    start_day: int
    days: int
    sim_no: int
    completes_phase: bool
    legs: dict = field(default_factory=dict)

    @property
    def sim_id(self):
        return f"s{self.season}-{self.phase}-{self.sim_no}"


def positions(state, cfg):
    return {k: dict(state.leagues.get(k) or {"phase": state.phase, "day": state.day_in_phase}) for k in cfg.keys()}


def _finished(cfg, key, pos):
    return pos["day"] >= cfg.length(key, pos["phase"])


def _earliest(pos):
    phase = min((p["phase"] for p in pos.values()), key=PHASES.index)
    return phase, max(p["day"] for p in pos.values() if p["phase"] == phase)


def _all_offseason(pos):
    return all(p["phase"] == "offseason" for p in pos.values())


def phase_length(cfg, phase, league=None):
    return cfg.length(league or cfg.keys()[0], phase)


def phase_complete(state, cfg):
    """True when advance_phase has something to do: a league finished its phase, or the offseason is over."""
    pos = positions(state, cfg)
    if _all_offseason(pos):
        return all(_finished(cfg, k, p) for k, p in pos.items())
    return any(p["phase"] != "offseason" and _finished(cfg, k, p) for k, p in pos.items())


def league_phases(state, cfg):
    return {k: p["phase"] for k, p in positions(state, cfg).items()}


def regular_days(cfg, remaining):
    """A full sim, or all that is left when what would remain after it is shorter than a full sim: the last
    regular sim stretches to the end of the season instead of leaving a short one behind."""
    return remaining if remaining < 2 * cfg.days_per_sim else cfg.days_per_sim


def plan_sim(state, cfg):
    if phase_complete(state, cfg):
        raise PhaseComplete(f"{state.phase} is finished, call advance_phase")
    pos = positions(state, cfg)
    acting = [k for k, p in pos.items() if _all_offseason(pos) or p["phase"] != "offseason"]
    legs = {}
    for k in acting:
        p = pos[k]
        remaining = cfg.length(k, p["phase"]) - p["day"]
        days = remaining if p["phase"] in ONE_GO else regular_days(cfg, remaining)
        legs[k] = {"phase": p["phase"], "start": p["day"], "days": days, "done": days == remaining}
    phase, _ = _earliest(pos)
    completes = all(legs[k]["done"] for k, p in pos.items() if p["phase"] == phase)
    return SimPlan(state.season, phase, state.day_in_phase, max(l["days"] for l in legs.values()),
                   state.sims_in_phase + 1, completes, legs)


def apply_sim(state, plan):
    if (plan.season, plan.phase, plan.start_day) != (state.season, state.phase, state.day_in_phase):
        raise StaleSim(f"plan {plan.sim_id} does not match state {state}")
    pos = {k: dict(v) for k, v in state.leagues.items()}
    for k, leg in plan.legs.items():
        here = pos.get(k) or {"phase": state.phase, "day": state.day_in_phase}
        if (here["phase"], here["day"]) != (leg["phase"], leg["start"]):
            raise StaleSim(f"plan {plan.sim_id}: {k} is at {here}, the plan starts from {leg}")
        pos[k] = {"phase": here["phase"], "day": here["day"] + leg["days"]}
    counted = plan.phase in ("regular", "playoffs")
    phase, day = _earliest(pos)
    return replace(state, phase=phase, day_in_phase=day, leagues=pos, sims_in_phase=state.sims_in_phase + 1,
                   sims_in_season=state.sims_in_season + (1 if counted else 0))


def advance_phase(state, cfg):
    if not phase_complete(state, cfg):
        raise PhaseComplete(f"{state.phase} is not finished")
    pos = positions(state, cfg)
    if _all_offseason(pos):
        fresh = {k: {"phase": "preseason", "day": 0} for k in cfg.keys()}
        return CalendarState(season=state.season + 1, leagues=fresh)
    for k, p in pos.items():
        if p["phase"] != "offseason" and _finished(cfg, k, p):
            pos[k] = {"phase": PHASES[PHASES.index(p["phase"]) + 1], "day": 0}
    phase, day = _earliest(pos)
    return replace(state, phase=phase, day_in_phase=day, leagues=pos,
                   sims_in_phase=0 if phase != state.phase else state.sims_in_phase)


def next_action(state, cfg):
    if phase_complete(state, cfg):
        return ("advance", None)
    return ("sim", plan_sim(state, cfg))
