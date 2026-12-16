"""The runner only reports success once the run's result is on disk, a retry starts from what is on disk, and a
finished run that was never acknowledged is acknowledged on restart instead of running the next sim."""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
import test_recovery as t  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.runner.control import RunnerState, today_string  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402

QUIET = t.QUIET
DB = t.e2e.FRIEND_DB_ID


def finished_journal(cfg, svc, run_id="old", **extra):
    journal = Journal.create(cfg.journal_path, svc.season.next_step(("prep", "college", "pro")), run_id)
    journal.data.update(extra)
    for stage in ("exported", "season_recorded", "notified", "published"):
        journal.done(stage)
    return journal


def test_finished_but_unacknowledged_run_is_acknowledged_not_followed():
    for force in (False, True):
        cfg = rfakes.make_config()
        svc = rfakes.make_services(cfg)
        journal = finished_journal(cfg, svc)
        assert daily.run_daily(svc, force=force, **QUIET) == daily.EXIT_OK
        assert svc.game.count("phase") == 0, f"force={force}: the next sim ran on top of a finished one"
        state = RunnerState(cfg.state_path).read()
        assert state["last_success_step"] == journal.step.key and state["last_success_run"] == "old"
        assert state["last_success_date"] == today_string(cfg, datetime.fromisoformat(journal.data["started_at"]))
        assert not cfg.journal_path.exists()
        assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK and svc.game.count("phase") == 0, "already ran today"
        assert daily.run_daily(svc, force=True, **QUIET) == daily.EXIT_OK and svc.game.count("phase") == 3, \
            "a later deliberate run does run the next sim"


def test_run_finished_on_an_earlier_night_does_not_cost_tonight():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    journal = finished_journal(cfg, svc)
    journal.data["started_at"] = "2000-01-01T01:00:00+00:00"  # it ran for an earlier night
    journal.save()
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert svc.game.count("phase") == 3, "last night's run is acknowledged and tonight's sim still runs"


def test_journal_names_its_night():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg, crash={("html", "CV_Prep"): True}))
    try:
        daily.run_daily(svc, **QUIET)
    except rfakes.Crash:
        pass
    journal = Journal.load(cfg.journal_path)
    assert journal.data["run_date"] == today_string(cfg) and journal.data["step"]["key"] == "s1-regular-01"


def test_named_forced_run():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    finished_journal(cfg, svc)
    assert daily.run_daily(svc, force=True, sim="s1-regular-02", **QUIET) == daily.EXIT_FATAL
    assert svc.game.count("phase") == 0, "a named run refuses a sim it did not name"
    assert daily.run_daily(svc, force=True, sim="s1-regular-01", **QUIET) == daily.EXIT_OK
    assert svc.game.count("phase") == 3 and svc.season.recorded[-1][0] == "s1-regular-01"


def test_old_journal_without_run_date():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    journal = finished_journal(cfg, svc)
    data = json.loads(cfg.journal_path.read_text())
    data.pop("run_date")
    cfg.journal_path.write_text(json.dumps(data))
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK and svc.game.count("phase") == 0
    state = RunnerState(cfg.state_path).read()
    started = datetime.fromisoformat(journal.data["started_at"])
    assert state["last_success_date"] == today_string(cfg, started) and state["last_success_step"] == journal.step.key


def test_acknowledged_journal_is_cleared_and_the_day_goes_on():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    journal = finished_journal(cfg, svc)
    RunnerState(cfg.state_path).update(last_success_date="2000-01-01", last_success_step=journal.step.key,
                                       last_success_run="old")
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert svc.game.count("phase") == 3, "the success was already written; only the clear was lost"


def scheduled(g):
    return next(i for i, s in sorted(g.sims.items()) if s["status"] == "scheduled")


def test_crash_after_publish_runs_one_sim_per_night():
    w = t.world()
    t.run_clean(w)
    t.act(w)
    real = Journal.done

    def done(self, stage, *a, **kw):
        real(self, stage, *a, **kw)
        if stage == "published":
            raise rfakes.Crash("after published")
    Journal.done, today = done, daily.today_string
    daily.today_string = lambda cfg, now=None: "2099-01-01"  # the next night, after yesterday's success
    try:
        try:
            daily.run_daily(w["svc"], force=True, **QUIET)
            raise AssertionError("the crash must propagate")
        except rfakes.Crash:
            pass
        finally:
            Journal.done = real
        t.new_process(w)
        assert daily.run_daily(w["svc"], **QUIET) == daily.EXIT_OK
        assert RunnerState(w["cfg"].state_path).read()["last_success_date"] == "2099-01-01"
    finally:
        daily.today_string = today
    assert [s["status"] for _, s in sorted(w["gateway"].sims.items())] == ["done", "done", "scheduled"]


def test_failed_universe_save_is_not_a_success():
    for mode in ("fail", "lost", "twice"):
        w = t.world()
        t.run_clean(w)
        t.act(w)
        h, key = w["hub"], None
        real = h.save
        hits = []

        def save(holder=None):
            uni = h.uni if holder is None else holder
            planned = uni["planned"]["key"]
            last = uni["recorded"].get(planned)
            if last and len(hits) < (2 if mode == "twice" else 1):
                hits.append(planned)
                if mode == "lost":
                    real(holder)
                raise ConnectionError("the universe save failed")
            return real(holder)
        h.save = save
        code = daily.run_daily(w["svc"], force=True, **QUIET)
        h.save = real
        key = hits[0]
        on_disk = lambda: h.kv.get("state", "uni")["recorded"].get(key)
        if mode == "twice":
            assert code == daily.EXIT_FAILED and not on_disk(), "a lost result must not be a success"
            assert daily.run_daily(w["svc"], **QUIET) == daily.EXIT_OK, "the same process (the watcher) resumes"
        else:
            assert code == daily.EXIT_OK, (mode, t.LOG[-3:])
        assert on_disk(), f"{mode}: success reported but the result is not on disk"
        t.new_process(w)
        assert [s["status"] for _, s in sorted(w["gateway"].sims.items())] == ["done", "done", "scheduled"], mode
        assert w["gateway"].players[DB]["fans"] == t.e2e.friend(h)["fans"], mode


def test_retry_sends_what_the_first_attempt_lost():
    for name in ("put_college_offers", "update_players"):
        for mode in ("fail", "lost"):
            w = t.world()
            t.run_clean(w)
            t.act(w)
            h, g = w["hub"], w["gateway"]
            team = sorted(t for t, v in h.uni["teams"].items() if v["league"] == "college")[0]
            h.uni["offers"]["p_3f98e277"] = {"options": [{"team": team, "score": 1}]}
            h.save()
            fans = t.e2e.friend(h)["fans"]
            real = getattr(g, name)

            def once(rows, real=real, name=name, mode=mode):
                setattr(g, name, real)
                if mode == "lost":
                    real(rows)
                raise ConnectionError(f"{name} failed")
            setattr(g, name, once)
            assert daily.run_daily(w["svc"], force=True, **QUIET) == daily.EXIT_OK, t.LOG[-3:]
            t.new_process(w)
            p = t.e2e.friend(h)
            assert [k[1] for k in g.college] == [team], f"{name} {mode}: the offer was lost {g.college}"
            assert g.players[DB]["fans"] == p["fans"] != fans, f"{name} {mode}: player row is stale"
            assert h.uni["offers"]["p_3f98e277"].get("pushed")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok test_runner_acks")
