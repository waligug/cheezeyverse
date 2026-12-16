"""Review 5: a failed read before the claim alerts and leaves the night free; the due time and the claim follow the
database's row; a refused command keeps a repair; recovery leaves tonight's sim to run; a finish must really finish;
the publish receipt must be ours."""
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_recovery as t  # noqa: E402
from test_runner_due import night, plain  # noqa: E402
from test_runner_r4 import rows  # noqa: E402
from test_write_acks import FakeRest  # noqa: E402
from cv.runner import daily, remote  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store.gateway import ClaimRefused, RestGateway  # noqa: E402

QUIET = t.QUIET


def flaky_reads(w, times):
    real, left = w["hub"].kv.get, {"n": times}

    def get(*a):
        if left["n"]:
            left["n"] -= 1
            raise OSError("state read timed out")
        return real(*a)
    w["hub"].kv.get = get
    return lambda: setattr(w["hub"].kv, "get", real)


def test_a_failed_read_before_the_claim_is_retried_then_alerted_and_not_the_nights_attempt():
    w, _ = night()
    w["hub"].uni  # a warm watcher
    restore = flaky_reads(w, 2)
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    restore()
    w, _ = night()
    restore = flaky_reads(w, 99)  # cold, and the reads keep failing
    state, now = RunnerState(w["cfg"].state_path), w["clock"]["now"]
    assert remote.daily_tick(w["cfg"], lambda: plain(w), now, log=lambda m: None) is False
    seen = state.read()
    assert not seen.get("watch_attempt_date"), "a run that never reached the claim is not tonight's attempt"
    assert seen["last_failure"]["claimed"] is False and "timed out" in seen["last_failure"]["error"]
    alerts = [e for e in w["svc"].events.read() if e["type"] == "sim_failed"]
    assert alerts and alerts[-1]["payload"]["step"] == "planning", alerts
    restore()
    assert remote.daily_tick(w["cfg"], lambda: plain(w), now, log=lambda m: None) is True, t.LOG[-3:]
    assert rows(w["gateway"])[-2] == ("done", "regular", 1), rows(w["gateway"])


def test_due_time_is_the_database_rows_now():
    w, at = night(scheduled=lambda at: at - timedelta(hours=1))  # moved an hour earlier: runs at the new time
    assert plain(w) == daily.EXIT_OK and rows(w["gateway"])[-2] == ("done", "regular", 1), t.LOG[-3:]
    w, at = night(scheduled=lambda at: at + timedelta(days=1))  # moved a day later: the old time no longer runs it
    w["clock"]["now"] = at - timedelta(days=1)
    assert plain(w) == daily.EXIT_NOT_DUE and rows(w["gateway"])[-1] == ("scheduled", "regular", 1)


def test_a_stale_wait_is_checked_again():
    w, at = night()
    state = RunnerState(w["cfg"].state_path)
    state.update(not_due_until=(at + timedelta(days=1)).isoformat(),
                 not_due_seen=(at - timedelta(minutes=11)).isoformat())
    assert remote.daily_tick(w["cfg"], lambda: plain(w), at, log=lambda m: None) is True, t.LOG[-3:]
    assert not state.read().get("not_due_until"), "a success clears the wait"


def test_claim_is_by_identity():
    for gw, rest in ((RestGateway(FakeRest()), True), (MemoryGateway(), False)):
        sid = gw.schedule_sim("offseason", 2032, 22, None)
        try:
            gw.begin_sim("regular", 2030, 1)
            raise AssertionError("claimed and renamed another sim's row")
        except ClaimRefused:
            pass
        row = (gw.rest.rows[0] if rest else gw.sims[sid])
        assert (row["status"], row["kind"], row["season"], row["number"]) == ("scheduled", "offseason", 2032, 22)
        try:
            gw.schedule_sim("regular", 2030, 1, None)
            raise AssertionError("reused another sim's scheduled row")
        except ClaimRefused:
            pass
    gw = MemoryGateway()
    gw.claim_as("run-a")
    first = gw.begin_sim("regular", 2030, 1)  # the first sim ever: an empty table may insert
    assert gw.begin_sim("regular", 2030, 1) == first, "the row this run claimed is ours to resume"
    gw.claim_as("run-b")
    for kind, number in (("regular", 1), ("regular", 2)):
        try:
            gw.begin_sim(kind, 2030, number)
            raise AssertionError("took a row running for another run")
        except ClaimRefused:
            pass
    gw.sims[first]["status"] = "done"
    try:
        gw.begin_sim("regular", 2030, 2)
        raise AssertionError("inserted a sim with nothing scheduled after the first")
    except ClaimRefused:
        pass


def test_a_refused_command_keeps_a_repair_on_disk():
    w, _ = night()
    h = w["hub"]
    pid = t.e2e.friend(h)["id"]
    saved = h.kv.get("state", "uni")
    saved["players"][pid]["age"] = 19  # repaired by hand while the watcher held age 14
    h.kv.put("state", "uni", saved)
    assert daily.run_daily(w["svc"], force=True, sim="s2030-nope-1", **QUIET) == daily.EXIT_FATAL
    assert h.kv.get("state", "uni")["players"][pid]["age"] == 19
    assert h.kv.get("state", "uni")["planned"]["key"] != "s2030-regular-1", "a refused plan is not saved"


def test_recovering_last_night_leaves_tonight_free():
    w, at = night()
    real = daily.Journal.done

    def crash(self, stage, *a, **kw):
        real(self, stage, *a, **kw)
        if stage == "season_recorded":
            raise t.rfakes.Crash("after season recorded")
    daily.Journal.done = crash
    try:
        plain(w)
    except t.rfakes.Crash:
        pass
    finally:
        daily.Journal.done = real
    t.new_process(w)
    now = w["clock"]["now"] = at + timedelta(days=1, minutes=1)
    state = RunnerState(w["cfg"].state_path)
    assert remote.daily_tick(w["cfg"], lambda: plain(w), now, log=lambda m: None) is True, t.LOG[-3:]
    assert [r[0] for r in rows(w["gateway"])[-3:]] == ["done", "done", "scheduled"], rows(w["gateway"])
    assert state.read()["last_success_date"] == state.read()["watch_attempt_date"]


def test_a_late_start_keeps_its_night_and_the_next_evening():
    w, at = night()
    w["clock"]["now"] = at + timedelta(hours=6)  # the task caught up at 01:00 the next morning
    assert plain(w) == daily.EXIT_OK, t.LOG[-3:]
    state = RunnerState(w["cfg"].state_path).read()
    nxt = next(s for s in w["gateway"].sims.values() if s["status"] == "scheduled")
    assert state["last_success_date"] == daily.today_string(w["cfg"], at), "the success is for the missed night"
    assert nxt["scheduled_at"] == (at + timedelta(days=1)).isoformat(), "this evening stays a sim night"


def test_a_finish_that_changed_nothing_is_not_success():
    w, _ = night()
    w["gateway"].finish_sim = lambda *a: []
    assert plain(w) == daily.EXIT_FAILED
    assert [s["status"] for s in w["gateway"].sims.values()][-2:] == ["running", "scheduled"]
    gw = MemoryGateway()
    sid = gw.schedule_sim("regular", 2030, 1, None)
    gw.begin_sim("regular", 2030, 1)
    assert gw.finish_sim(sid, "done", {})["finished"] is True
    stamp = gw.sims[sid]["finished_at"] = "2030-10-04T00:01:00+00:00"
    try:
        gw.finish_sim(sid, "done", {})
        raise AssertionError("a repeat finish must refuse (not_running)")
    except ClaimRefused:
        pass
    assert gw.sims[sid]["finished_at"] == stamp, "a repeat moves nothing"
    w, _ = night()
    real = w["gateway"].sim_row
    w["gateway"].sim_row = lambda sid: None if w["gateway"].sims[sid]["status"] == "scheduled" else real(sid)
    assert plain(w) == daily.EXIT_FAILED, "a next row that cannot be read back is never given a guessed time"


def test_publish_receipt_must_be_ours():
    with tempfile.TemporaryDirectory() as tmp:
        ev = EventLog(Path(tmp) / "events.jsonl")
        ev.emit("publish_done", pushed=False, message="site data after s1 (run other)")
        ev.emit("sim_failed", step="publish", error="ours failed", message="site data after s2 (run mine)")
        assert daily.wait_for_publish(ev, 0, "site data after s2 (run mine)")["ok"] is False
        start = daily._log_size(ev)
        ev.emit("publish_busy", message="site data after s3 (run mine)")
        assert daily.wait_for_publish(ev, start, "site data after s3 (run mine)")["ok"] is False


def test_claim_includes_the_intended_seq():
    for gw in (RestGateway(FakeRest()), MemoryGateway()):
        gw.schedule_sim("regular", 2030, 2, None, 7)
        try:
            gw.begin_sim("regular", 2030, 2, seq=8)
            raise AssertionError("claimed a row scheduled as another seq")
        except ClaimRefused:
            pass
        assert gw.begin_sim("regular", 2030, 2, seq=7)
    w, _ = night()
    t.run_clean(w)  # the engine passes the seq it scheduled; a normal night claims cleanly
    done_seqs = [s["seq"] for s in w["gateway"].sims.values() if s["status"] == "done" and s.get("seq") is not None]
    assert done_seqs == sorted(set(done_seqs)), done_seqs


def test_untagged_publish_events_are_not_ours():
    with tempfile.TemporaryDirectory() as tmp:
        ev = EventLog(Path(tmp) / "events.jsonl")
        ev.emit("publish_done", pushed=True)
        ev.emit("sim_failed", step="publish", error="ours failed", message="mine")
        assert daily.wait_for_publish(ev, 0, "mine") == {"ok": False, "alerted": True, "error": "ours failed"}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_r5")
