"""Review 7: a saved claim is checked like a fresh one; the reconcile command reads the sim row first; a Summer refusal
comes before the claim; finish must find the checkpointed next row; a null seq is claimed as null; pauses fail closed."""
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_recovery as t  # noqa: E402
from test_runner_due import plain  # noqa: E402
from test_runner_r4 import rows  # noqa: E402
from test_runner_r6 import dated, killed_before_finish  # noqa: E402
from test_write_acks import FakeRest  # noqa: E402
from cv.runner import cli, daily, remote  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402
from cv.season import summer  # noqa: E402
from cv.store import MemoryGateway  # noqa: E402
from cv.store.gateway import ClaimRefused, RestGateway  # noqa: E402


def interrupted():
    """Killed just before the finish: #2 running and claimed by the saved run, #3 scheduled."""
    w, at = dated()
    killed_before_finish(w)
    return w, w["hub"].uni["db"]["current"]["id"]


def test_a_saved_claim_is_checked_like_a_fresh_one():
    w, sid = interrupted()
    w["gateway"].sims[sid]["seq"] = 44
    assert plain(w) == daily.EXIT_FATAL and w["gateway"].sims[sid]["status"] == "running", "resumed as seq 44"
    w, sid = interrupted()
    w["gateway"]._new_sim(kind="regular", season=2030, number=9, scheduled_at=None, seq=44)
    w["gateway"].sims[max(w["gateway"].sims)]["status"] = "running"
    assert plain(w) == daily.EXIT_FATAL, "resumed beside a second running row"
    w, sid = interrupted()
    run = w["gateway"].sims[sid]["summary"]["run"]
    w["gateway"].sims[sid].update(status="done", summary={"run": run, "games": -123})
    assert plain(w) == daily.EXIT_FATAL, "accepted a done row with another result"


def old_journal(w):
    step = w["svc"].season.next_step(tuple(l.key for l in w["cfg"].leagues))
    j = Journal.create(w["cfg"].journal_path, step, "20301003-190000-s2030-regular-1")
    del j.data["build"], j.data["run_date"]
    j.save()
    return step


def test_reconcile_reads_the_sim_row_first():
    args = SimpleNamespace(reconciled=True)
    w, _ = dated()
    old_journal(w)
    assert cli._journal(args, w["cfg"], w["gateway"]) == daily.EXIT_OK  # still scheduled: nothing claimed
    assert Journal.load(w["cfg"].journal_path).data["reconciled"] and not Journal.load(w["cfg"].journal_path).finished()
    w, _ = dated()
    old_journal(w)
    row = next(s for s in w["gateway"].sims.values() if s["status"] == "scheduled")
    row.update(status="running", summary={})
    assert cli._journal(args, w["cfg"], w["gateway"]) == daily.EXIT_FATAL
    assert not Journal.load(w["cfg"].journal_path).data.get("reconciled"), "an unowned running row is refused"
    w, _ = dated()
    old_journal(w)
    row = next(s for s in w["gateway"].sims.values() if s["status"] == "scheduled")
    row.update(status="done")
    writes = len(w["gateway"].updates)
    assert cli._journal(args, w["cfg"], w["gateway"]) == daily.EXIT_OK
    assert Journal.load(w["cfg"].journal_path).finished(), "a done sim's journal is closed, not resumed"
    t.new_process(w)
    plain(w)
    assert len(w["gateway"].updates) == writes, "no player write was replayed for a sim already done"


def test_summer_refusal_is_known_before_the_claim():
    played = {"id": "p1", "name": "A", "friend": True, "status": "active",
              "summer_run": {"season": 2030, "picks": [{"week": 1}]}}
    assert summer.refusals([played], None, 2030), "no summer content with a played run refuses"
    assert summer.refusals([dict(played, summer_run=None)], None, 2030) == []
    w, at = dated()
    w["svc"].season.summer_preflight = lambda: ["1 summer run(s) cannot be paid"]
    real = w["svc"].season.next_step

    def offseason(*a):
        step = real(*a)
        return step.__class__(**{**step.__dict__, "kind": "offseason"})
    w["svc"].season.next_step = offseason
    assert plain(w) == daily.EXIT_FATAL and rows(w["gateway"])[-1][0] == "scheduled", "refused only after the claim"


def test_finish_requires_the_checkpointed_next_row():
    w, sid = interrupted()
    nxt = next(i for i, s in w["gateway"].sims.items() if s["status"] == "scheduled")
    w["gateway"].sims[nxt]["status"] = "failed"
    assert plain(w) != daily.EXIT_OK and w["gateway"].sims[sid]["status"] == "running", "finished beside a failed next"
    w, sid = interrupted()
    nxt = next(i for i, s in w["gateway"].sims.items() if s["status"] == "scheduled")
    w["gateway"].sims[nxt]["scheduled_at"] = None  # cleared: it gets a real window, not an instant second run
    w["clock"]["now"] = w["clock"]["now"] + t.timedelta(days=1)
    assert plain(w) == daily.EXIT_NOT_DUE, t.LOG[-3:]
    assert w["gateway"].sims[nxt]["status"] == "scheduled" and w["gateway"].sims[nxt]["scheduled_at"]


def test_a_null_seq_row_is_claimed_as_null_then_filled():
    for gw in (MemoryGateway(), RestGateway(FakeRest())):
        gw.claim_as("run-n")
        sid = gw.schedule_sim("regular", 2030, 2, None, None)
        assert gw.begin_sim("regular", 2030, 2, seq=5) == sid
        row = gw.sim_row(sid)
        assert row["status"] == "running" and row["seq"] == 5, row
    gw = MemoryGateway()
    gw.claim_as("run-n")
    gw.schedule_sim("regular", 2030, 2, None, 4)
    try:
        gw.begin_sim("regular", 2030, 2, seq=5)
        raise AssertionError("a row with a different seq was claimed")
    except ClaimRefused:
        pass


def test_an_unreadable_admin_setting_counts_as_paused():
    class Broken:
        def settings(self):
            raise OSError("settings read timed out")
    w, _ = dated()
    assert remote.paused(w["cfg"], Broken()) is True


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_r7")
