"""Review 8: every retry and read-back checks the claim like a restart; a half-done null-seq claim is finished by its
owner; the Summer preflight runs on every path before a claim; a watcher stopped mid-attempt tries again."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_recovery as t  # noqa: E402
from test_runner_due import plain  # noqa: E402
from test_runner_r6 import dated  # noqa: E402
from test_runner_r7 import interrupted  # noqa: E402
from test_write_acks import FakeRest  # noqa: E402
from cv.runner import daily, remote  # noqa: E402
from cv.runner.control import RunnerState, today_string  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store.gateway import RestGateway  # noqa: E402


def test_the_internal_retry_checks_the_claim():
    w, _ = dated()
    g, real = w["gateway"], w["gateway"].finish_sim

    def changed_then_dropped(sid, *a):
        g.finish_sim = real
        g.sims[sid]["seq"] = 44
        raise OSError("finish request dropped")
    g.finish_sim = changed_then_dropped
    assert plain(w) == daily.EXIT_FATAL, t.LOG[-3:]
    assert [s["status"] for s in g.sims.values()].count("running") == 1, "the retry finished a row changed to seq 44"


def test_a_restart_refuses_a_cleared_seq_and_another_done_row():
    w, sid = interrupted()
    w["gateway"].sims[sid]["seq"] = None
    assert plain(w) == daily.EXIT_FATAL
    w, sid = interrupted()
    row = w["gateway"].sims[sid]
    other = w["gateway"]._new_sim(kind=row["kind"], season=row["season"], number=row["number"], scheduled_at=None, seq=row["seq"])
    w["gateway"].sims[other]["status"] = "done"
    assert plain(w) == daily.EXIT_FATAL


def test_the_owner_finishes_a_half_done_null_seq_claim():
    for gw in (MemoryGateway(), RestGateway(FakeRest())):
        gw.claim_as("run-h")
        sid = gw.schedule_sim("regular", 2030, 2, None, None)
        gw.begin_sim("regular", 2030, 2)  # the claim, with the database's fill standing in as seq 1
        row = gw.sims[sid] if isinstance(gw, MemoryGateway) else gw.rest.rows[0]
        row["seq"] = 1  # stopped before the runner's own seq was written
        assert gw.begin_sim("regular", 2030, 2, seq=2) == sid
        assert gw.sim_row(sid)["seq"] == 2 and gw.sim_row(sid)["status"] == "running"
    rest = FakeRest()
    gw = RestGateway(rest)
    gw.claim_as("run-f")
    sid = gw.schedule_sim("regular", 2030, 3, None, None)
    patches, real = [], rest.patch
    rest.patch = lambda *a, **k: patches.append(a) or real(*a, **k)
    real_rpc = rest.rpc

    def fill(name, args):  # the database fills a null seq with max(seq)+1, which is already the runner's number
        out = real_rpc(name, args)
        rest.rows[0]["seq"] = 7
        return out
    rest.rpc = fill
    assert gw.begin_sim("regular", 2030, 3, seq=7) == sid and not patches, "a matching fill needs no second write"


def test_summer_preflight_runs_on_an_unclaimed_resume():
    w, at = dated()
    step = w["svc"].season.next_step(tuple(l.key for l in w["cfg"].leagues))
    off = step.__class__(**{**step.__dict__, "kind": "offseason"})
    Journal.create(w["cfg"].journal_path, off, "20301003-190000-aaaa-s2030-regular-1", run_date="2030-10-03")
    t.new_process(w)
    w["svc"].season.summer_preflight = lambda: ["1 summer run(s) cannot be paid"]
    assert plain(w) == daily.EXIT_FATAL
    assert next(s for s in w["gateway"].sims.values() if s["kind"] == "regular" and s["number"] == 1)["status"] == "scheduled"


def test_a_watcher_stopped_mid_attempt_tries_again():
    w, at = dated()
    state, calls = RunnerState(w["cfg"].state_path), []
    state.update(watch_attempt_date=today_string(w["cfg"], at), watch_attempt_open=True)  # killed right after saving
    assert remote.daily_tick(w["cfg"], lambda: calls.append(1) or 0, at, log=lambda m: None) is True and calls
    assert not state.read().get("watch_attempt_open")
    assert remote.daily_tick(w["cfg"], lambda: calls.append(1) or 0, at, log=lambda m: None) is False and len(calls) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_r8")
