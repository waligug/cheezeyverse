"""Review 4: a surviving watcher never replays a week, acknowledging a run never starts one early, a named run never
plays another, a retry after the sim finished never rewrites what friends did since, and an unpublished site says so."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
import test_recovery as t  # noqa: E402
from test_write_acks import FakeRest  # noqa: E402
from cv.adapters import hub as hubmod  # noqa: E402
from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.adapters.store import EngineStore  # noqa: E402
from cv.runner import control, daily  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402
from cv.store import JsonStore, MemoryGateway  # noqa: E402
from cv.store.gateway import ClaimRefused, RestGateway  # noqa: E402

QUIET = t.QUIET
DB = t.e2e.FRIEND_DB_ID


def rows(g):
    return [(s["status"], s["kind"], s["number"]) for _, s in sorted(g.sims.items())]


def done_once(g):
    done = [(s["season"], s["kind"], s["number"]) for s in g.sims.values() if s["status"] == "done"]
    assert len(done) == len(set(done)), f"a week finished twice: {rows(g)}"


def process(w):
    """Another engine process over the same saved universe and database: its own hub and adapters."""
    cfg, old = w["cfg"], w["hub"]
    hub = hubmod.install_hub(cfg, hubmod.Hub(cfg, kv=JsonStore(cfg.data_dir / "store"), gateway=w["gateway"],
                                             content=old.content, feed=old.feed, clock=old.clock))
    svc = rfakes.make_services(cfg, season=SeasonAdapter(cfg), store=EngineStore(cfg), writer=t.e2e.Writer(),
                               exporter=SiteExporter(cfg))
    hubmod.install_hub(cfg, old)
    return svc


def test_two_engine_lifetimes_share_one_store():
    w = t.world()
    t.run_clean(w)
    manual = process(w)
    t.act(w)
    w["hub"].uni  # the watcher holds the universe in memory, then a separate manual run finishes regular 1
    assert daily.run_daily(manual, force=True, **QUIET) == daily.EXIT_OK
    assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_OK, t.LOG[-3:]
    done_once(w["gateway"])
    assert rows(w["gateway"])[-2:] == [("done", "regular", 2), ("scheduled", "playoff", 1)], rows(w["gateway"])


def test_claim_refuses_a_week_already_done():
    for gw in (MemoryGateway(), RestGateway(FakeRest())):
        first = gw.schedule_sim("regular", 2030, 1, None)
        assert gw.begin_sim("regular", 2030, 1) == first
        gw.finish_sim(first, "done", {})
        nxt = gw.schedule_sim("regular", 2030, 2, None)
        try:
            gw.begin_sim("regular", 2030, 1)
            raise AssertionError(f"{type(gw).__name__}: claimed a finished week again")
        except ClaimRefused:
            pass
        assert gw.begin_sim("regular", 2030, 2) == nxt


def test_conditional_claim_sees_a_row_taken_meanwhile():
    rest = FakeRest()
    gw = RestGateway(rest)
    sid = gw.schedule_sim("regular", 2030, 1, None)
    real = rest.patch

    def racing(table, match, body, extra=None):  # another runner claims the row between our read and our write
        if body.get("status") == "running":
            rest.patch = real
            real(table, {"id": sid}, {"status": "running", "kind": "regular", "season": 2030, "number": 1})
        return real(table, match, body, extra)
    rest.patch = racing
    assert gw.begin_sim("regular", 2030, 1) == sid, "the row running this very sim is ours to resume"
    rest.patch = racing
    rest.rows[0]["status"] = "scheduled"
    rest.rows[0]["number"] = 2
    try:
        gw.begin_sim("regular", 2030, 5)
        raise AssertionError("a row claimed meanwhile for another sim was taken over")
    except ClaimRefused:
        pass


def clock_today(w):
    return lambda cfg, now=None: control.today_string(cfg, now or w["clock"]["now"])


def crash_after_published(w, **kw):
    real = Journal.done

    def done(self, stage, *a, **k):
        real(self, stage, *a, **k)
        if stage == "published":
            raise rfakes.Crash("after published")
    Journal.done = done
    try:
        daily.run_daily(w["svc"], **kw, **QUIET)
        raise AssertionError("the crash must propagate")
    except rfakes.Crash:
        pass
    finally:
        Journal.done = real
    t.new_process(w)


def test_acknowledging_never_starts_a_sim_before_its_time():
    w = t.world()
    t.run_clean(w)
    t.act(w)
    today = daily.today_string
    daily.today_string = clock_today(w)
    try:
        crash_after_published(w, force=True)
        night = control.today_string(w["cfg"], w["clock"]["now"])
        w["clock"]["now"] = w["clock"]["now"] + timedelta(hours=11)  # 01:00 Chicago the next morning
        assert daily.run_daily(w["svc"], **QUIET) == daily.EXIT_NOT_DUE
        assert rows(w["gateway"])[-2:] == [("done", "regular", 1), ("scheduled", "regular", 2)], rows(w["gateway"])
        assert RunnerState(w["cfg"].state_path).read()["last_success_date"] == night, "the success is for its night"
        assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_OK
        assert rows(w["gateway"])[-2] == ("done", "regular", 2), "a deliberate run later plays it"
    finally:
        daily.today_string = today
    done_once(w["gateway"])


def test_plain_daily_waits_for_the_real_scheduled_time():
    w = t.world()
    t.run_clean(w)
    today = daily.today_string
    daily.today_string = clock_today(w)
    try:
        at = datetime.fromisoformat(w["hub"].uni["db"]["next_sim_at"])
        w["clock"]["now"] = at - timedelta(minutes=10)
        t.act(w)
        w["clock"]["now"] = at - timedelta(minutes=10)
        assert daily.run_daily(w["svc"], **QUIET) == daily.EXIT_NOT_DUE
        assert rows(w["gateway"])[-1] == ("scheduled", "regular", 1), "ran before its time"
        w["clock"]["now"] = at + timedelta(minutes=1)
        assert daily.run_daily(w["svc"], **QUIET) == daily.EXIT_OK
        assert rows(w["gateway"])[-2][0] == "done", rows(w["gateway"])
    finally:
        daily.today_string = today


def test_success_is_dated_for_the_night_it_ran_for():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg, crash={("html", "CV_Prep"): True}))
    today = daily.today_string
    try:
        daily.today_string = lambda c, now=None: "2030-10-03"
        try:
            daily.run_daily(svc, **QUIET)
        except rfakes.Crash:
            pass
        daily.today_string = lambda c, now=None: "2030-10-04"  # resumed (and published) after midnight
        svc2 = rfakes.make_services(cfg, season=svc.season, store=svc.store, writer=svc.writer)
        evening = datetime(2030, 10, 5, 0, 0, tzinfo=timezone.utc)  # tonight's sim: 19:00 Chicago on the 4th
        svc.season.next_sim_at = lambda: (evening, evening - timedelta(hours=19))
        assert daily.run_daily(svc2, **QUIET) == daily.EXIT_NOT_DUE, "tonight's sim is still to come"
        assert RunnerState(cfg.state_path).read()["last_success_date"] == "2030-10-03"
    finally:
        daily.today_string = today


def test_named_run_never_resumes_another_sim():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg, crash={("html", "CV_Prep"): True}))
    try:
        daily.run_daily(svc, **QUIET)
    except rfakes.Crash:
        pass
    svc2 = rfakes.make_services(cfg, season=svc.season, store=svc.store, writer=svc.writer)
    assert daily.run_daily(svc2, force=True, sim="s1-offseason-01", **QUIET) == daily.EXIT_FATAL
    assert svc2.game.calls == [] and cfg.journal_path.exists(), "nothing was touched"
    assert daily.run_daily(svc2, force=True, sim="s1-regular-01", **QUIET) == daily.EXIT_OK
    assert svc.season.recorded[-1][0] == "s1-regular-01"


def test_lost_finish_reply_keeps_what_friends_did_since():
    w = t.world()
    t.run_clean(w)
    t.act(w)
    g = w["gateway"]
    finish, writes = g.finish_sim, []
    real_update = g.update_players

    def finished(*a):
        g.finish_sim = finish
        finish(*a)
        g.players[DB]["fans"] -= 30  # the friend files a transfer request the moment the sim is done
        g.players[DB]["mood"] -= 3
        raise ConnectionError("finish reply lost")
    g.finish_sim = finished
    g.update_players = lambda u: (writes.append(dict(u)), real_update(u))[1]
    assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_OK, t.LOG[-3:]
    t.new_process(w)
    engine = t.e2e.friend(w["hub"])
    assert g.players[DB]["fans"] == engine["fans"] - 30 and g.players[DB]["mood"] == engine["morale"] - 3, \
        "the transfer charge was written over"
    assert len(writes) == 1


def test_failed_final_save_does_not_rewrite_friends_or_the_next_time():
    w = t.world()
    t.run_clean(w)
    t.act(w)
    h, g = w["hub"], w["gateway"]
    real = h.save

    def save(holder=None):
        uni = h.uni if holder is None else holder
        if uni["recorded"].get(uni["planned"]["key"]):
            h.save = real
            g.players[DB]["fans"] -= 30  # the sim is done in the database: the friend acts
            w["clock"]["now"] += timedelta(days=1)  # and the retry runs after midnight
            raise ConnectionError("the universe save failed")
        return real(holder)
    h.save = save
    assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_OK, t.LOG[-3:]
    t.new_process(w)
    nxt = next(s for s in g.sims.values() if s["status"] == "scheduled")
    assert h.uni["db"]["next_sim_at"] == nxt["scheduled_at"], "published a recomputed time over the real one"
    assert g.players[DB]["fans"] == t.e2e.friend(h)["fans"] - 30, "the friend's charge was written over"
    done_once(g)


def publisher(events, outcome):
    def spawn(cfg, message):
        if outcome == "done":
            events.emit("publish_done", pushed=True, message=message)
        elif outcome == "failed":
            events.emit("sim_failed", sim_id=None, step="publish", error="git push: rejected", message=message)
        return 4242
    return spawn


def test_run_checks_that_the_site_published():
    wait = daily.PUBLISH_WAIT_SECONDS
    daily.PUBLISH_WAIT_SECONDS = 0
    try:
        for outcome, code in (("done", daily.EXIT_OK), ("failed", daily.EXIT_UNPUBLISHED),
                              ("silent", daily.EXIT_UNPUBLISHED)):
            cfg = rfakes.make_config()
            svc = rfakes.make_services(cfg)
            svc.spawn_publish = publisher(svc.events, outcome)
            assert daily.run_daily(svc, **QUIET) == code, outcome
            state = RunnerState(cfg.state_path).read()
            assert state["last_success_step"] == "s1-regular-01", "the sim itself still succeeded"
            assert state["last_publish"]["ok"] is (outcome == "done"), state
            alerts = [e for e in svc.events.read() if e["type"] == "sim_failed" and e["payload"]["step"] == "publish"]
            assert len(alerts) == (0 if outcome == "done" else 1), (outcome, alerts)
            assert not cfg.journal_path.exists()
    finally:
        daily.PUBLISH_WAIT_SECONDS = wait


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_r4")
