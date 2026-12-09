import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.runner import daily  # noqa: E402
from cv.runner.control import RunnerState  # noqa: E402
from cv.runner.journal import Journal  # noqa: E402

QUIET = dict(sleep=lambda s: None, log=lambda *_: None)


def kinds(svc):
    return [e["type"] for e in svc.events.read()]


def happy_path():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    assert daily.run_daily(svc, **QUIET) == 0
    for name in ("CV_Prep", "CV_College", "CV_Pro"):
        assert rfakes.dat(cfg, name) == f"{name}|day0|applied|simmed", rfakes.dat(cfg, name)
    assert [c for c in svc.game.calls if c[0] == "phase"] == [
        ("phase", n, "regular", 14, 40) for n in ("CV_Prep", "CV_College", "CV_Pro")]
    assert svc.store.applied == {k: [f"{k}-a", f"{k}-b"] for k in ("prep", "college", "pro")}
    assert svc.season.recorded == [("s1-regular-01", {"prep": 14, "college": 14, "pro": 14})]
    assert svc.exporter.calls == ["s1-regular-01"] and len(svc.published) == 1
    assert kinds(svc) == ["sim_started", "sim_finished"], kinds(svc)
    sim_event = svc.events.read()[-1]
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
    assert svc.writer.calls == ["prep", "college", "pro"], "changes are applied exactly once"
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
    assert svc.writer.calls == ["prep", "college", "pro"], "changes were not applied a second time"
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
    assert svc.writer.calls == ["prep", "college", "college", "pro"]


def unverified_writer_is_a_failure():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg, writer=rfakes.FakeWriter(short=True))
    assert daily.run_daily(svc, **QUIET) == daily.EXIT_FAILED
    assert svc.game.count("phase") == 0, "nothing is simmed on top of unverified writes"
    assert not svc.store.applied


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
    assert svc.season.hooked == ["prep", "college", "pro"], "season code reads the pre-rollover save first"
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
    assert svc.game.count("phase") == 3, "a fresh step runs after clearing the finished journal"


def main():
    for test in (happy_path, retry_once_skips_finished_leagues,
                 second_failure_records_and_exits_nonzero_then_resumes, crash_mid_save_restores_and_resims,
                 crash_between_save_and_journal_resims_from_prepared,
                 crash_after_journaled_save_does_not_resim, crash_during_apply_reapplies_cleanly,
                 unverified_writer_is_a_failure, guards, finished_journal_is_cleared_not_rerun):
        test()
    print("ok test_runner_daily")


if __name__ == "__main__":
    main()
