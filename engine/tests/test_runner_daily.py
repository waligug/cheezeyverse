import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402

QUIET = dict(sleep=lambda s: None, log=lambda *_: None)


def kinds(svc):
    return [e["type"] for e in svc.events.read() if e["type"] != "publish_done"]  # the fake publisher's word


def happy_path():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    assert daily.run_daily(svc, **QUIET) == 0
    for name in ("CV_Prep", "CV_College", "CV_Pro"):
        assert rfakes.dat(cfg, name) == f"{name}|day0|applied|simmed", rfakes.dat(cfg, name)
    assert [c for c in svc.game.calls if c[0] == "phase"] == [
        ("phase", n, "regular", 14, 40) for n in ("CV_Prep", "CV_College", "CV_Pro")]
    assert svc.game.leagues_seen == ["prep", "college", "pro"], "the driver is told which league it sims"
    assert svc.store.applied == {k: [f"{k}-a", f"{k}-b"] for k in ("prep", "college", "pro")}
    assert svc.season.recorded == [("s1-regular-01", {"prep": 14, "college": 14, "pro": 14})]
    assert svc.exporter.calls == ["s1-regular-01"] and len(svc.published) == 1
    assert kinds(svc) == ["sim_started", "sim_finished"], kinds(svc)
    sim_event = next(e for e in svc.events.read() if e["type"] == "sim_finished")
    assert sim_event["payload"]["sim_id"] == "s1-regular-01" and sim_event["payload"]["leagues"]["prep"]["days"] == 14
    assert sim_event["payload"]["duration_s"] >= 0 and sim_event["at"] and sim_event["id"]
    assert not cfg.journal_path.exists()
    assert RunnerState(cfg.state_path).read()["last_success_date"]
    backups = list(cfg.backups_dir.glob("*/CV_Prep/league.dat"))
    assert backups and backups[0].read_text() == "CV_Prep|day0", "the backup predates every change"
    assert not list(cfg.backups_dir.glob("*/CV_Prep/html")), "html is regenerable and not backed up"

    calls = len(svc.game.calls)
    assert daily.run_daily(svc, **QUIET) == 0
    assert len(svc.game.calls) == calls, "a second daily run on the same day must do nothing"
    assert daily.run_daily(svc, force=True, **QUIET) == 0
    assert len(svc.season.recorded) == 2


def retry_once_skips_finished_leagues():
    cfg = rfakes.make_config()
    game = rfakes.FakeGame(cfg, fail={("save", "CV_Pro"): 1})
    svc = rfakes.make_services(cfg, game=game)
    assert daily.run_daily(svc, **QUIET) == 0
    assert game.count("phase", "CV_Prep") == 1 and game.count("phase", "CV_College") == 1, \
        "finished sims must never be re-run"
    assert game.count("phase", "CV_Pro") == 2, "the failed league is simmed again from its prepared copy"
    assert svc.writer.calls == ["pro", "college", "prep"], "destinations first, each applied exactly once"
    assert rfakes.dat(cfg, "CV_Pro") == "CV_Pro|day0|applied|simmed"
    assert svc.store.applied["pro"] == ["pro-a", "pro-b"]
    assert len(svc.season.recorded) == 1


def second_failure_records_and_exits_nonzero_then_resumes():
    cfg = rfakes.make_config()
    game = rfakes.FakeGame(cfg, fail={("phase", "CV_College"): 2})
    svc = rfakes.make_services(cfg, game=game)
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_FAILED
    failed = [e["payload"] for e in svc.events.read() if e["type"] == "sim_failed"]
    assert len(failed) == 1 and failed[0]["resumable"] and failed[0]["sim_id"] == "s1-regular-01"
    assert "college" in failed[0]["error"].lower() and failed[0]["step"]
    assert game.count("phase", "CV_College") == 2, "retry once, not forever"
    assert cfg.journal_path.exists() and not svc.season.recorded
    assert RunnerState(cfg.state_path).read()["last_failure"]["step"] == "s1-regular-01"

    assert daily.run_daily(svc, **QUIET) == 0
    assert game.count("phase", "CV_Prep") == 1, "prep finished before the failure and is not re-simmed"
    assert "run_repaired" in kinds(svc)
    assert len(svc.season.recorded) == 1 and not cfg.journal_path.exists()


def crash_mid_save_restores_and_resims():
    cfg = rfakes.make_config()
    game = rfakes.FakeGame(cfg, crash={("save-partial", "CV_College"): True})
    svc = rfakes.make_services(cfg, game=game)
    try:
        daily.run_daily(svc, **QUIET)
        raise AssertionError("the crash must propagate")
    except rfakes.Crash:
        pass
    assert rfakes.dat(cfg, "CV_College") == "CV_Co", "the half-written save is on disk"
    svc2 = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg), season=svc.season, store=svc.store,
                                writer=svc.writer)
    assert daily.run_daily(svc2, **QUIET) == 0
    assert rfakes.dat(cfg, "CV_College") == "CV_College|day0|applied|simmed"
    assert svc2.game.count("phase", "CV_Prep") == 0, "prep was saved before the crash: never re-simmed"
    assert svc2.game.count("phase", "CV_College") == 1 and svc2.game.count("phase", "CV_Pro") == 1
    assert svc.writer.calls == ["pro", "college", "prep"], "changes were not applied a second time"
    assert svc.store.applied["prep"] == ["prep-a", "prep-b"], "and the store was told once"
    assert len(svc.season.recorded) == 1


def crash_between_save_and_journal_resims_from_prepared():
    cfg = rfakes.make_config()
    game = rfakes.FakeGame(cfg, crash={("after-save", "CV_Prep"): True})
    svc = rfakes.make_services(cfg, game=game)
    try:
        daily.run_daily(svc, **QUIET)
    except rfakes.Crash:
        pass
    svc2 = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg), season=svc.season, store=svc.store,
                                writer=svc.writer)
    assert daily.run_daily(svc2, **QUIET) == 0
    assert rfakes.dat(cfg, "CV_Prep") == "CV_Prep|day0|applied|simmed", "restored first, so simmed once"
    assert len(svc.season.recorded) == 1


def crash_after_journaled_save_does_not_resim():
    cfg = rfakes.make_config()
    game = rfakes.FakeGame(cfg, crash={("html", "CV_Prep"): True})
    svc = rfakes.make_services(cfg, game=game)
    try:
        daily.run_daily(svc, **QUIET)
    except rfakes.Crash:
        pass
    svc2 = rfakes.make_services(cfg, game=rfakes.FakeGame(cfg), season=svc.season, store=svc.store,
                                writer=svc.writer)
    assert daily.run_daily(svc2, **QUIET) == 0
    assert svc2.game.count("phase", "CV_Prep") == 0, "a journaled save is never re-simmed"
    assert rfakes.dat(cfg, "CV_Prep") == "CV_Prep|day0|applied|simmed"
    assert svc2.game.count("html", "CV_Prep") == 1, "only its unfinished html export is redone"


def crash_during_apply_reapplies_cleanly():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, writer=rfakes.FakeWriter(crash_on="college"))
    try:
        daily.run_daily(svc, **QUIET)
    except rfakes.Crash:
        pass
    assert rfakes.dat(cfg, "CV_College").endswith("|half")
    assert daily.run_daily(svc, **QUIET) == 0
    assert rfakes.dat(cfg, "CV_College") == "CV_College|day0|applied|simmed", "half-applied state undone"
    assert svc.writer.calls == ["pro", "college", "college", "prep"]


def unverified_writer_rolls_back_that_league_and_alerts():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, writer=rfakes.FakeWriter(short=True))
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert rfakes.dat(cfg, "CV_Prep") == "CV_Prep|day0|simmed", "unproven writes are undone from the pre-run backup"
    assert svc.game.count("phase") == 3, "every league still sims"
    assert not any(svc.store.applied.values())
    failed = [e for e in svc.events.read() if e["type"] == "sim_failed"]
    assert len(failed) == 6 and all(e["payload"]["step"] == "apply" for e in failed), failed


def one_league_failing_to_apply_does_not_stop_the_others():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, writer=rfakes.FakeWriter(fail_on="pro"))
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert rfakes.dat(cfg, "CV_Pro") == "CV_Pro|day0|simmed"
    assert rfakes.dat(cfg, "CV_College") == "CV_College|day0|applied|simmed"
    assert svc.store.applied == {"college": ["college-a", "college-b"], "prep": ["prep-a", "prep-b"]}
    errors = [e["payload"]["error"] for e in svc.events.read() if e["type"] == "sim_failed"]
    assert len(errors) == 2 and all("pro save" in e for e in errors), errors


def held_vacate_waits_for_its_stamp():
    cfg = rfakes.make_config()
    store = rfakes.FakeStore(extra={"college": [("vacate:f1:college", {"needs": "stamp:f1:pro:"})],
                                    "pro": [("stamp:f1:pro:T1", {})]})
    svc = rfakes.make_services(cfg, store=store, writer=rfakes.FakeWriter(fail_on="pro"))
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert "vacate:f1:college" not in svc.store.applied["college"], "the old seat is kept while the new one failed"
    svc = rfakes.make_services(cfg, store=store)
    assert daily.run_daily(svc, force=True, **QUIET) == daily.EXIT_OK
    assert "stamp:f1:pro:T1" in store.applied["pro"] and "vacate:f1:college" in store.applied["college"]


class Guard:
    def __init__(self):
        self.calls = []

    def protect(self, save_dir, league, when, before_write=None):
        self.calls.append((league, when))
        if league == "pro" and when == "after":
            return {"failed": [{"player_id": "p_1", "name": "Cheezey", "error": "Cheezey is off his pro roster"}]}
        return {"restored": ["x"] if league == "prep" else []}


def guard_runs_before_apply_and_after_each_sim():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    svc.guard = Guard()
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_OK
    assert svc.guard.calls == [("pro", "before"), ("college", "before"), ("prep", "before"),
                               ("prep", "after"), ("college", "after"), ("pro", "after")], svc.guard.calls
    failed = [e for e in svc.events.read() if e["type"] == "sim_failed"]
    assert len(failed) == 1 and failed[0]["payload"]["name"] == "Cheezey" and failed[0]["payload"]["step"] == "guard"


def guards():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, season=rfakes.FakeSeason(kind="regular"))
    assert daily.run_daily(svc, require_kind="preseason", force=True, **QUIET) == daily.EXIT_FATAL
    assert svc.game.calls == [] and not cfg.journal_path.exists(), "a wrong-kind request touches nothing"

    cfg = rfakes.make_config()
    cfg.data_dir.mkdir(parents=True)
    cfg.journal_path.write_text("{not json")
    svc = rfakes.make_services(cfg)
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_FATAL
    assert svc.game.calls == [] and kinds(svc) == ["sim_failed"]

    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, season=rfakes.FakeSeason(kind="offseason"))
    assert daily.run_daily(svc, **QUIET) == 0
    assert svc.game.count("html") == 0 and kinds(svc)[-1] == "sim_finished"

    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, season=rfakes.FakeSeason(kind="preseason", days=0))
    assert daily.run_daily(svc, require_kind="preseason", force=True, **QUIET) == 0
    assert kinds(svc)[-1] == "sim_finished"


def finished_journal_is_cleared_not_rerun():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    step = svc.season.next_step(("prep", "college", "pro"))
    journal = Journal.create(cfg.journal_path, step, "old")
    for stage in ("exported", "season_recorded", "notified", "published"):
        journal.done(stage)
    assert daily.run_daily(svc, **QUIET) == 0
    assert svc.game.count("phase") == 0 and not cfg.journal_path.exists(), \
        "a finished but unacknowledged run is acknowledged, never followed by the next sim (review 3, finding 4)"
    assert daily.run_daily(svc, force=True, **QUIET) == 0
    assert svc.game.count("phase") == 3, "a later deliberate run runs the next step"


def main():
    for test in (happy_path, retry_once_skips_finished_leagues,
                 second_failure_records_and_exits_nonzero_then_resumes, crash_mid_save_restores_and_resims,
                 crash_between_save_and_journal_resims_from_prepared,
                 crash_after_journaled_save_does_not_resim, crash_during_apply_reapplies_cleanly,
                 unverified_writer_rolls_back_that_league_and_alerts, one_league_failing_to_apply_does_not_stop_the_others,
                 held_vacate_waits_for_its_stamp, guard_runs_before_apply_and_after_each_sim,
                 guards, finished_journal_is_cleared_not_rerun):
        test()
    print("ok test_runner_daily")


if __name__ == "__main__":
    main()
