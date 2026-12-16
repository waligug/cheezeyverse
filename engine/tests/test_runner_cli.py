import contextlib
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.runner import cli  # noqa: E402
from cv.runner.lock import SaveLock  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402


def run(argv, cfg):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = cli.main(argv, config=cfg)
    return code, out.getvalue()


def main():
    cfg = rfakes.make_config(CV_SEASON="off", CV_STORE="off", CV_SAVE_WRITER="off", CV_EXPORTER="off",
                             CV_GUARD="off")
    code, out = run(["status"], cfg)
    state = json.loads(out)
    assert code == 0 and state["paused"] is False and state["journal"] is None

    assert run(["pause", "going", "away"], cfg)[0] == 0
    assert json.loads(run(["status"], cfg)[1])["paused"] is True
    code, out = run(["daily"], cfg)
    assert code == 0 and "paused" in out, "a paused daily run exits cleanly and does nothing"
    assert [e["type"] for e in EventLog(cfg.events_path).read()] == ["paused"]
    assert run(["resume"], cfg)[0] == 0 and not cfg.pause_path.exists()

    code, out = run(["daily"], cfg)
    assert code == 2 and "CV_SEASON" in out, "unconfigured adapters refuse to run, loudly"

    lock = SaveLock(cfg.lock_path)
    assert lock.acquire()
    assert run(["daily"], cfg)[0] == 3, "a held save lock means busy"
    assert json.loads(run(["status"], cfg)[1])["save_lock_busy"] is True
    lock.release()

    code, out = run(["backup"], cfg)
    assert code == 0
    made = json.loads(out)
    assert set(made) == {"prep", "college", "pro"}
    assert (Path(made["pro"]) / "league.dat").read_text() == "CV_Pro|day0"
    assert [e["type"] for e in EventLog(cfg.events_path).read()][-1] == "backup_done"

    cfg.journal_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.journal_path.write_text("garbage")
    assert "corrupt" in json.loads(run(["status"], cfg)[1])["journal"]
    assert run(["repair", "--discard-journal"], cfg)[0] == 0
    assert not cfg.journal_path.exists() and list(cfg.journal_path.parent.glob("*.discarded"))

    assert run(["probe", "labels", "--save", "CV_Prep"], cfg)[0] == 2, "probes refuse live leagues"
    print("ok test_runner_cli")


def now_names_its_sim():
    cfg = rfakes.make_config()
    svc = rfakes.make_services(cfg)
    real, cli.build_services = cli.build_services, lambda config, lock, strict=True: svc
    try:
        assert run(["now", "--sim", "s1-regular-02"], cfg)[0] == 2 and svc.game.count("phase") == 0, \
            "a named run refuses any other sim"
        assert run(["now", "--sim", "s1-regular-01"], cfg)[0] == 0 and svc.season.recorded[-1][0] == "s1-regular-01"
    finally:
        cli.build_services = real
    print("ok now --sim")


if __name__ == "__main__":
    main()
    now_names_its_sim()
