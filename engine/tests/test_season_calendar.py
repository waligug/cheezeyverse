"""Per-league phases: each league's own lengths, a clipped last regular sim, leagues in different phases."""
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv import config as cfgmod  # noqa: E402
from cv.adapters import leagueclock  # noqa: E402
from cv.runner import control, remote  # noqa: E402
from cv.runner.protocols import Step  # noqa: E402
from cv.season import calendar as cal  # noqa: E402

PREP, COLLEGE, PRO = ("prep", 14, 172), ("college", 14, 172), ("pro", 14, 190)


def run_season(cfg, state, until=200):
    sims = []
    for _ in range(until):
        while cal.phase_complete(state, cfg):
            state = cal.advance_phase(state, cfg)
            if state.season != sims[-1][0] if sims else False:
                return sims, state
        plan = cal.plan_sim(state, cfg)
        sims.append((plan.season, plan.sim_id, plan.phase, {k: (l["phase"], l["days"]) for k, l in plan.legs.items()}))
        state = cal.apply_sim(state, plan)
    return sims, state


def test_config_per_league_defaults_and_env():
    config = cfgmod.load(env={"CV_REGULAR_DAYS_PRO": "190", "CV_PRESEASON_DAYS": "20"}, dotenv=None)
    assert config.preseason_days == {"prep": 20, "college": 20, "pro": 20}
    assert config.regular_days == {"prep": 172, "college": 172, "pro": 190}
    default = cfgmod.load(env={}, dotenv=None)
    assert default.preseason_for("prep") == 14 and default.regular_for("college") == 172


def test_prep_last_regular_sim_runs_to_the_end():
    cfg = cal.CalendarConfig(leagues=(PREP,))
    sims, _ = run_season(cfg, cal.CalendarState(season=1), 40)
    assert sims[0][2:] == ("preseason", {"prep": ("preseason", 14)})
    regular = [s[3]["prep"][1] for s in sims if s[2] == "regular"]
    assert regular == [14] * 11 + [18] and sum(regular) == 172, regular


def test_leagues_end_regular_season_on_different_sims():
    cfg = cal.CalendarConfig(leagues=(PREP, COLLEGE, PRO))
    sims, state = run_season(cfg, cal.CalendarState(season=1))
    by_sim = {s[1]: s[3] for s in sims}
    assert by_sim["s1-regular-12"] == {"prep": ("regular", 18), "college": ("regular", 18), "pro": ("regular", 14)}
    mixed = by_sim["s1-regular-13"]
    assert mixed == {"prep": ("playoffs", 58), "college": ("playoffs", 58), "pro": ("regular", 22)}, mixed
    assert "s1-playoffs-1" in by_sim and by_sim["s1-playoffs-1"] == {"pro": ("playoffs", 58)}
    assert by_sim["s1-offseason-1"].keys() == {"prep", "college", "pro"}
    assert sum(l[1] for s in sims if s[0] == 1 for l in [s[3]["pro"]] if l[0] == "regular") == 190
    assert state.season == 2 and cal.league_phases(state, cfg) == {"prep": "preseason", "college": "preseason", "pro": "preseason"}


def test_global_phase_is_the_earliest_league_and_offseason_waits_for_all():
    cfg = cal.CalendarConfig(leagues=(("prep", 14, 14), ("pro", 14, 42)))
    state = cal.CalendarState(season=1)
    state = cal.advance_phase(cal.apply_sim(state, cal.plan_sim(state, cfg)), cfg)
    state = cal.advance_phase(cal.apply_sim(state, cal.plan_sim(state, cfg)), cfg)
    assert cal.league_phases(state, cfg) == {"prep": "playoffs", "pro": "regular"} and state.phase == "regular"
    plan = cal.plan_sim(state, cfg)
    assert not plan.completes_phase and plan.sim_id == "s1-regular-2"
    assert plan.legs == {"prep": {"phase": "playoffs", "start": 0, "days": 58, "done": True},
                         "pro": {"phase": "regular", "start": 14, "days": 14, "done": False}}
    state = cal.advance_phase(cal.apply_sim(state, plan), cfg)
    assert cal.league_phases(state, cfg) == {"prep": "offseason", "pro": "regular"} and state.phase == "regular"
    plan = cal.plan_sim(state, cfg)
    assert set(plan.legs) == {"pro"} and plan.completes_phase and plan.sim_id == "s1-regular-3"
    state = cal.advance_phase(cal.apply_sim(state, plan), cfg)
    assert state.phase == "playoffs" and state.sims_in_phase == 0
    plan = cal.plan_sim(state, cfg)
    assert set(plan.legs) == {"pro"}, "a league done with its playoffs sits out until the others finish"
    state = cal.advance_phase(cal.apply_sim(state, plan), cfg)
    assert state.phase == "offseason" and set(cal.plan_sim(state, cfg).legs) == {"prep", "pro"}


def test_state_roundtrip_and_legacy_state():
    cfg = cal.CalendarConfig(leagues=(PREP, PRO))
    state = cal.apply_sim(cal.CalendarState(season=3), cal.plan_sim(cal.CalendarState(season=3), cfg))
    assert cal.CalendarState.from_dict(state.to_dict()) == state
    legacy = cal.CalendarState(season=3, phase="regular", day_in_phase=28)
    assert cal.league_phases(legacy, cfg) == {"prep": "regular", "pro": "regular"}
    assert {k: l["start"] for k, l in cal.plan_sim(legacy, cfg).legs.items()} == {"prep": 28, "pro": 28}


def test_step_carries_per_league_kinds_and_days():
    step = Step("k", "regular", 14, ("prep", "pro"), {"pro": 12}, "x", {"prep": "playoffs", "pro": "regular"}, {"prep": 14, "pro": 12})
    again = Step.from_json(step.to_json())
    assert again == step and again.kind_for("prep") == "playoffs" and again.days_for("pro") == 12
    plain = Step.from_json({"key": "k", "kind": "regular", "days": 14, "leagues": ["prep"]})
    assert plain.kind_for("prep") == "regular" and plain.days_for("prep") == 14


def game(day, phase="regular"):
    return {"day": day, "phase": phase}


def test_schedule_bounds_and_lengths():
    games = [game(3, "preseason"), game(15), game(100), game(186)]
    bounds = leagueclock.schedule_bounds(games)
    assert bounds == {"first_regular": 15, "last_regular": 186, "first_playoff": 187}
    assert leagueclock.schedule_bounds(games + [game(190, "playoffs")])["first_playoff"] == 190
    assert leagueclock.schedule_bounds([]) == {}
    clock = {"day": 15, **bounds}
    assert leagueclock.lengths_from(clock, "regular", 0) == (None, 172)
    assert leagueclock.lengths_from(dict(clock, day=177), "regular", 162) == (None, 172)
    assert leagueclock.lengths_from(dict(clock, day=1), "preseason", 0) == (14, None)
    assert leagueclock.lengths_from({}, "regular", 0) == (None, None)


def test_measured_calendar_fills_in_without_a_schedule():
    lc = leagueclock
    assert (lc.PRESEASON_DAYS, lc.REGULAR_DAYS, lc.PLAYOFF_DAYS) == (14, 172, 58)
    assert [lc.phase_at(d) for d in (1, 14, 15, 186, 187, 244, 245)] == [
        "preseason", "preseason", "regular", "regular", "playoffs", "playoffs", "offseason"]
    assert lc.phase_at(0) is None and lc.phase_at(None) is None and lc.phase_at(999) is None
    assert lc.lengths_from({"day": 1}, "preseason", 0) == (14, None)
    assert lc.lengths_from({"day": 15}, "regular", 0) == (None, 172)
    assert lc.lengths_from({"day": 101}, "regular", 86) == (None, 172)
    assert lc.lengths_from({"day": 101}, "preseason", 0) == (None, None), "a save in another phase says nothing"
    assert lc.lengths_from({"day": 15, "first_playoff": 190}, "regular", 0) == (None, 175), "the schedule wins"
    assert lc.lengths_from({"day": 190}, "regular", 160) == (None, 160), "a save past the regular season ends it"
    assert cal.CalendarConfig().length("prep", "playoffs") == 58


def test_the_run_clock_is_chicago_not_the_windows_zone():
    with tempfile.TemporaryDirectory() as tmp:
        config = cfgmod.load(env={"CV_DATA_DIR": tmp}, dotenv=None)
        assert config.timezone == "America/Chicago" and config.run_hour == 19
        before, after = datetime(2031, 1, 15, 0, 59, tzinfo=timezone.utc), datetime(2031, 1, 16, 1, 0, tzinfo=timezone.utc)
        assert control.today_string(config, before) == "2031-01-14" and not control.run_is_due(config, before)
        assert control.run_is_due(config, datetime(2031, 1, 16, 1, 0, tzinfo=timezone.utc))
        summer = datetime(2031, 7, 16, 0, 0, tzinfo=timezone.utc)
        assert control.run_is_due(config, summer) and not control.run_is_due(config, datetime(2031, 7, 15, 23, 59, tzinfo=timezone.utc))
        assert control.today_string(config, after) == "2031-01-15"
        ran = []
        log = lambda m: None
        assert not remote.daily_tick(config, lambda: ran.append(1) or 0, before, log) and not ran
        assert remote.daily_tick(config, lambda: ran.append(1) or 0, after, log) and ran == [1]
        control.RunnerState(config.state_path).update(last_success_date="2031-01-15")
        assert not remote.daily_tick(config, lambda: ran.append(2) or 0, after, log) and ran == [1]
        busy = datetime(2031, 1, 17, 1, 0, tzinfo=timezone.utc)
        assert not remote.daily_tick(config, lambda: 3, busy, log)
        assert remote.daily_tick(config, lambda: ran.append(3) or 0, busy, log) and ran == [1, 3], "busy is retried"
        control.RunnerState(config.state_path).update(watch_attempt_date=None)
        failed = datetime(2031, 1, 18, 1, 0, tzinfo=timezone.utc)
        assert not remote.daily_tick(config, lambda: 1, failed, log)
        assert not remote.daily_tick(config, lambda: ran.append(4) or 0, failed, log) and ran == [1, 3], "one try per day"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
