"""A plain nightly fired a little early still runs; one fired too early says "not due until HH:MM", exits
EXIT_NOT_DUE, and the watcher does not count it as the night's attempt. A sim with no scheduled time is due."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_recovery as t  # noqa: E402
from test_runner_r4 import clock_today, rows  # noqa: E402
from cv.runner import control, daily, remote  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402

QUIET = t.QUIET


def night(minutes_early=None, scheduled=None):
    """A world whose next sim (regular 1) is scheduled at `at`, with the clock set minutes_early before it."""
    w = t.world()
    t.run_clean(w)
    at = datetime.fromisoformat(w["hub"].uni["db"]["next_sim_at"])
    t.act(w)
    if scheduled is not None:  # the database's row moves; the engine's saved copy of the time does not
        at = scheduled(at)
        row = next(s for s in w["gateway"].sims.values() if s["status"] == "scheduled")
        row["scheduled_at"] = at.isoformat() if at else None
    if at is not None:
        w["clock"]["now"] = at - timedelta(minutes=minutes_early or 0)
    return w, at


def plain(w):
    today, daily.today_string = daily.today_string, clock_today(w)
    try:
        return daily.run_daily(w["svc"], **QUIET)
    finally:
        daily.today_string = today


def test_a_nightly_fired_a_little_early_still_runs():
    w, _ = night(minutes_early=2)
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    assert rows(w["gateway"])[-2] == ("done", "regular", 1), rows(w["gateway"])


def test_too_early_says_when_and_runs_nothing():
    w, at = night(minutes_early=30)
    del t.LOG[:]
    assert plain(w) == daily.EXIT_NOT_DUE
    hhmm = control.local_now(w["cfg"], at).strftime("%H:%M")
    assert any(f"not due until {hhmm}" in m for m in t.LOG), t.LOG
    assert rows(w["gateway"])[-1] == ("scheduled", "regular", 1), "ran before its time"
    assert RunnerState(w["cfg"].state_path).read()["not_due_until"] == at.isoformat()
    w["clock"]["now"] = at - timedelta(minutes=1)
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    assert not RunnerState(w["cfg"].state_path).read().get("not_due_until"), "a run that went ahead clears the note"


def test_a_sim_with_no_scheduled_time_is_due():
    w, _ = night(scheduled=lambda at: None)
    w["clock"]["now"] -= timedelta(hours=6)
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    assert rows(w["gateway"])[-2] == ("done", "regular", 1), rows(w["gateway"])


def test_watcher_does_not_count_not_due_as_the_nights_attempt():
    w, at = night(scheduled=lambda at: at + timedelta(minutes=30))  # the database says 19:30, the watcher wakes at 19:00
    calls = []

    def run():
        calls.append(w["clock"]["now"])
        return plain(w)

    def tick(minutes):
        w["clock"]["now"] = at - timedelta(minutes=30) + timedelta(minutes=minutes)
        return remote.daily_tick(w["cfg"], run, w["clock"]["now"], log=lambda m: None)

    state = RunnerState(w["cfg"].state_path)
    assert tick(0) is False and len(calls) == 1
    assert not state.read().get("watch_attempt_date"), "a not-due refusal is not the night's attempt"
    assert tick(5) is False and len(calls) == 1, "it waits for the scheduled time instead of rerunning each minute"
    assert tick(26) is True and len(calls) == 2, t.LOG[-3:]
    assert rows(w["gateway"])[-2] == ("done", "regular", 1), rows(w["gateway"])
    assert tick(27) is False and len(calls) == 2


def test_watcher_retries_on_the_exit_code_alone():
    w, _ = night()
    now = w["clock"]["now"]
    codes = [daily.EXIT_NOT_DUE, daily.EXIT_OK]
    assert remote.daily_tick(w["cfg"], lambda: codes.pop(0), now, log=lambda m: None) is False
    assert remote.daily_tick(w["cfg"], lambda: codes.pop(0), now, log=lambda m: None) is True and not codes
    assert remote.EXIT_NOT_DUE == daily.EXIT_NOT_DUE and remote.EARLY.total_seconds() == daily.DUE_EARLY_SECONDS


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_due")
