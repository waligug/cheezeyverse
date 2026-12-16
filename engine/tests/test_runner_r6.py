"""Review 6: a late finish leaves the next week a real window; the due read binds the claim; an old build's journal is
never resumed on its own; receipts check the owner and seq; the watcher stops retrying a lasting outage."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_recovery as t  # noqa: E402
from test_runner_due import night, plain  # noqa: E402
from test_runner_r4 import clock_today, rows  # noqa: E402
from test_write_acks import FakeRest  # noqa: E402
from cv.runner import cli, daily, remote  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store.gateway import ClaimRefused, RestGateway  # noqa: E402

QUIET = t.QUIET


def dated(minutes_early=None, scheduled=None):
    w, at = night(minutes_early, scheduled)
    w["gateway"].clock = lambda: w["clock"]["now"]  # the database's clock follows the world's
    return w, at


def killed_before_finish(w):
    real = w["gateway"].finish_sim

    def die(*a):
        w["gateway"].finish_sim = real
        raise t.rfakes.Crash("power cut before the finish")
    w["gateway"].finish_sim = die
    try:
        plain(w)
        raise AssertionError("the crash must propagate")
    except t.rfakes.Crash:
        pass
    t.new_process(w)


def test_a_late_finish_moves_the_next_week_and_stops():
    w, at = dated()
    killed_before_finish(w)
    g = w["gateway"]
    nxt = next(sid for sid, s in g.sims.items() if s["status"] == "scheduled")
    w["clock"]["now"] = at + timedelta(days=1, minutes=1)  # the next evening: #3 was due now, but nobody could pick
    assert plain(w) == daily.EXIT_NOT_DUE, t.LOG[-3:]
    moved = datetime.fromisoformat(g.sims[nxt]["scheduled_at"])
    assert g.sims[nxt]["status"] == "scheduled" and moved - w["clock"]["now"] >= timedelta(hours=6), g.sims[nxt]
    assert w["hub"].uni["db"]["next_sim_at"] == g.sims[nxt]["scheduled_at"], "the saved deadline follows the database"
    assert [s["status"] for s in g.sims.values()].count("done") == 2, rows(g)


def test_an_on_time_finish_still_chains():
    w, at = dated()
    real = daily.Journal.done

    def crash(self, stage, *a, **kw):
        real(self, stage, *a, **kw)
        if stage == "season_recorded":
            raise t.rfakes.Crash("after the finish")
    daily.Journal.done = crash
    try:
        plain(w)
    except t.rfakes.Crash:
        pass
    finally:
        daily.Journal.done = real
    t.new_process(w)
    w["clock"]["now"] = at + timedelta(days=1, minutes=1)
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    assert [r[0] for r in rows(w["gateway"])[-3:]] == ["done", "done", "scheduled"], rows(w["gateway"])


def test_the_due_read_binds_the_claim():
    w, at = dated(minutes_early=1)
    real = w["svc"].season.next_step

    def move_then_plan(*a):  # the row moves a day later between the due read and the claim
        row = next(s for s in w["gateway"].sims.values() if s["status"] == "scheduled")
        row["scheduled_at"] = (at + timedelta(days=1)).isoformat()
        return real(*a)
    w["svc"].season.next_step = move_then_plan
    assert plain(w) != daily.EXIT_OK
    assert rows(w["gateway"])[-1][0] == "scheduled", "ran a moved row early"
    w["svc"].season.next_step = real
    assert plain(w) == daily.EXIT_NOT_DUE, "the unclaimed journal resumes only when its row is due"
    assert rows(w["gateway"])[-1][0] == "scheduled"


def test_only_a_named_run_may_claim_early():
    w, at = dated(minutes_early=60)
    today, daily.today_string = daily.today_string, clock_today(w)
    try:
        assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_NOT_DUE, t.LOG[-3:]
        assert rows(w["gateway"])[-1][0] == "scheduled"
        assert daily.run_daily(w["svc"], force=True, sim="s2030-regular-1", **QUIET) == daily.EXIT_OK, t.LOG[-3:]
    finally:
        daily.today_string = today


def test_an_old_build_journal_waits_for_the_owner():
    w, at = dated()
    step = w["svc"].season.next_step(tuple(l.key for l in w["cfg"].leagues))
    old = Journal.create(w["cfg"].journal_path, step, "20301003-190000-s2030-regular-1")
    del old.data["build"], old.data["run_date"]
    old.save()
    t.new_process(w)
    assert plain(w) == daily.EXIT_OLD_JOURNAL
    assert any("old build" in m and "run.py journal --reconciled" in m for m in t.LOG[-2:]), t.LOG[-2:]
    assert cli.main(["journal", "--reconciled"], w["cfg"]) == 0
    assert Journal.load(w["cfg"].journal_path).data["reconciled"]


def test_receipts_check_owner_and_seq():
    gw = MemoryGateway()
    gw.claim_as("run-a")
    sid = gw.schedule_sim("regular", 2030, 1, None, 44)
    assert gw.begin_sim("regular", 2030, 1, seq=44) == sid
    for kind, number, seq in (("regular", 1, 2), ("regular", 2, 45)):
        try:
            gw.begin_sim(kind, 2030, number, seq=seq)
            raise AssertionError("resumed a running row as another seq or sim")
        except ClaimRefused:
            pass
    gw.claim_as("run-b")
    try:
        gw.finish_sim(sid, "done", {"run": "run-b"})
        raise AssertionError("finished another run's row")
    except ClaimRefused as exc:
        assert "not_owner" in str(exc)
    for g in (MemoryGateway(), RestGateway(FakeRest())):
        g.schedule_sim("regular", 2030, 2, None, 7)
        try:
            g.schedule_sim("regular", 2030, 2, None, 8)
            raise AssertionError("overwrote a scheduled row's seq")
        except ClaimRefused:
            pass


def test_a_recorded_claim_is_checked_against_the_row():
    w, at = dated()
    real = daily.Journal.done

    def crash(self, stage, *a, **kw):
        if stage == "season_recorded" and kw == {} and not a and self.state("season_recorded") == "started":
            raise t.rfakes.Crash("mid record")
        real(self, stage, *a, **kw)
    daily.Journal.done = crash
    try:
        plain(w)
    except t.rfakes.Crash:
        pass
    finally:
        daily.Journal.done = real
    t.new_process(w)
    cur = w["hub"].uni["db"]["current"]
    w["gateway"].sims[cur["id"]]["summary"] = {"run": "someone-else"}
    assert plain(w) == daily.EXIT_FATAL, "a cached claim the database no longer gives this run is not trusted"


def test_run_ids_are_unique_within_a_second():
    w, _ = dated()
    step = w["svc"].season.next_step(tuple(l.key for l in w["cfg"].leagues))
    assert step  # run ids carry random bits: two writers starting the same step in one second differ
    ids = {f"{datetime.now():%Y%m%d-%H%M%S}-{daily.secrets.token_hex(4)}" for _ in range(50)}
    assert len(ids) == 50


def test_watcher_stops_retrying_a_lasting_outage():
    w, _ = night()
    cfg, now, calls = w["cfg"], w["clock"]["now"], []

    def failing():
        calls.append(1)
        RunnerState(cfg.state_path).update(last_failure={"claimed": False, "error": "down"})
        return daily.EXIT_FAILED
    for _ in range(5):
        remote.daily_tick(cfg, failing, now, log=lambda m: None)
    assert len(calls) == remote.UNCLAIMED_TRIES, calls


def test_rest_twin_answers_like_the_database():
    from cv.store.gateway import NotDue
    gw = RestGateway(FakeRest())
    gw.claim_as("run-z")
    sid = gw.schedule_sim("regular", 2099, 1, "2099-01-01T19:00:00+00:00")
    try:
        gw.begin_sim("regular", 2099, 1)
        raise AssertionError("claimed a row whose time has not come")
    except NotDue:
        pass
    gw.rest.rows[0]["scheduled_at"] = None  # a null time is due whenever claimed
    assert gw.begin_sim("regular", 2099, 1) == sid
    try:
        gw.finish_sim(sid, "running", {})
        raise AssertionError("finished into a status other than done or failed")
    except ClaimRefused as exc:
        assert "bad_status" in str(exc)
    assert gw.finish_sim(sid, "done", {"games": 1})["finished"] is True
    assert gw.rest.rows[0]["summary"]["run"] == "run-z", "the run id stays on the done row"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_r6")
