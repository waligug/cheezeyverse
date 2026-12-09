from dataclasses import dataclass, replace

PHASES = ("preseason", "regular", "playoffs", "offseason")


class PhaseComplete(Exception):
    pass


class StaleSim(Exception):
    pass


@dataclass(frozen=True)
class CalendarConfig:
    days_per_sim: int = 14
    preseason_days: int = 28
    regular_days: int = 168
    playoff_days: int = 14
    offseason_days: int = 14


@dataclass(frozen=True)
class CalendarState:
    season: int
    phase: str = "preseason"
    day_in_phase: int = 0
    sims_in_phase: int = 0
    sims_in_season: int = 0

    def to_dict(self):
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        return cls(**data)


@dataclass(frozen=True)
class SimPlan:
    season: int
    phase: str
    start_day: int
    days: int
    sim_no: int
    completes_phase: bool

    @property
    def sim_id(self):
        return f"s{self.season}-{self.phase}-{self.sim_no}"


def phase_length(cfg, phase):
    return {"preseason": cfg.preseason_days, "regular": cfg.regular_days,
            "playoffs": cfg.playoff_days, "offseason": cfg.offseason_days}[phase]


def phase_complete(state, cfg):
    return state.day_in_phase >= phase_length(cfg, state.phase)


def plan_sim(state, cfg):
    if phase_complete(state, cfg):
        raise PhaseComplete(f"{state.phase} is finished, call advance_phase")
    remaining = phase_length(cfg, state.phase) - state.day_in_phase
    one_go = state.phase in ("preseason", "offseason")
    days = remaining if one_go else min(cfg.days_per_sim, remaining)
    return SimPlan(state.season, state.phase, state.day_in_phase, days,
                   state.sims_in_phase + 1, days == remaining)


def apply_sim(state, plan):
    if (plan.season, plan.phase, plan.start_day) != (state.season, state.phase, state.day_in_phase):
        raise StaleSim(f"plan {plan.sim_id} does not match state {state}")
    counted = plan.phase in ("regular", "playoffs")
    return replace(state, day_in_phase=state.day_in_phase + plan.days,
                   sims_in_phase=state.sims_in_phase + 1,
                   sims_in_season=state.sims_in_season + (1 if counted else 0))


def advance_phase(state, cfg):
    if not phase_complete(state, cfg):
        raise PhaseComplete(f"{state.phase} is not finished")
    index = PHASES.index(state.phase)
    if index == len(PHASES) - 1:
        return CalendarState(season=state.season + 1)
    return CalendarState(state.season, PHASES[index + 1], 0, 0, state.sims_in_season)


def next_action(state, cfg):
    if phase_complete(state, cfg):
        return ("advance", None)
    return ("sim", plan_sim(state, cfg))
