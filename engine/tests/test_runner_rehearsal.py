import argparse
import contextlib
import io
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rfakes  # noqa: E402
from cv.config import REPO  # noqa: E402
from cv.runner import cli, rehearsal  # noqa: E402
from cv.runner.lock import SaveLock  # noqa: E402

COPIES = {"prep": "CV_Test", "college": "CV_TestCollege", "pro": "CV_TestPro"}


class DayGame(rfakes.FakeGame):
    """Moves each save's day the way FBPB3 does. Prep keeps day 245 after its offseason, the others restart
    on day 1, so both rollovers are covered."""

    def __init__(self, cfg, days):
        super().__init__(cfg)
        self.days = days

    def run_phase(self, kind, days=0, days_left=None, on_day=None, league=None):
        super().run_phase(kind, days, days_left, on_day, league)
        day = self.days[league]
        if kind == "regular":
            assert days <= days_left
            self.days[league] = day + days
        else:
            self.days[league] = {"preseason": 15, "playoffs": 245}.get(kind, 245 if league == "prep" else 1)
        return days


def copies_config():
    cfg = rfakes.make_config(CV_LEAGUES=",".join(f"{k}:{v}" for k, v in COPIES.items()))
    for name in COPIES.values():
        d = cfg.leaguedata / name
        d.mkdir(parents=True)
        (d / "league.dat").write_bytes(f"{name}|day245".encode())
        (d / "html").mkdir()
    return cfg


def test_full_cycle_from_day_245():
    cfg = copies_config()
    days = {k: 245 for k in COPIES}
    game = DayGame(cfg, days)
    season = rehearsal.RehearsalSeason(cfg, read_day=days.get, log=lambda *_: None)
    svc = rehearsal.services(cfg, game, season)
    assert svc.config.publish is False and svc.spawn_publish is None
    assert rehearsal.rehearse(svc, 16, log=lambda *_: None, sleep=lambda s: None) == 0
    history = season.load()["history"]
    steps = []
    for row in history:
        if not steps or steps[-1][0] != row["step"]:
            steps.append((row["step"], row["kind"], row["planned"]))
    kinds = [k for _, k, _ in steps]
    assert kinds == ["offseason", "preseason"] + ["regular"] * 12 + ["playoffs", "offseason"], kinds
    assert [d for _, k, d in steps if k == "regular"] == [14] * 11 + [18]
    assert [d for _, k, d in steps if k == "playoffs"] == [58]
    assert days == {"prep": 245, "college": 1, "pro": 1}
    assert game.leagues_seen[:3] == ["prep", "college", "pro"] and set(game.leagues_seen) == set(COPIES)
    assert game.count("html") == 14 * 3, "no HTML export after an offseason sim"
    assert not cfg.journal_path.exists()


def test_last_regular_sim_is_clipped_and_offseason_waits_for_all():
    cfg = copies_config()
    days = {"prep": 180, "college": 187, "pro": 245}
    season = rehearsal.RehearsalSeason(cfg, read_day=days.get, log=lambda *_: None)
    step = season.next_step(tuple(COPIES))
    assert step.kind == "regular" and step.leagues == ("prep", "college")
    assert step.kinds == {"prep": "regular", "college": "playoffs"}
    assert step.league_days == {"prep": 7, "college": 58} and step.days_left["prep"] == 7
    days["prep"] = 401
    try:
        season.next_step(tuple(COPIES))
        raise AssertionError
    except RuntimeError as exc:
        assert "day 401" in str(exc)


def test_a_schedule_that_ends_early_goes_to_the_playoffs_not_a_zero_day_sim():
    cfg = copies_config()
    days = {"prep": 183, "college": 100, "pro": 100}
    season = rehearsal.RehearsalSeason(cfg, read_day=days.get, log=lambda *_: None)
    real = rehearsal.lc.read_clock
    rehearsal.lc.read_clock = lambda config, key: {"first_playoff": 181 if key == "prep" else 187}
    try:
        step = season.next_step(tuple(COPIES))
    finally:
        rehearsal.lc.read_clock = real
    assert step.kinds == {"prep": "playoffs", "college": "regular", "pro": "regular"}
    assert step.league_days["prep"] == 58 and all(d > 0 for d in step.league_days.values())


def test_refuses_live_saves_and_the_live_data_dir():
    args = argparse.Namespace(sims=1)
    live = rfakes.make_config()
    lock = SaveLock(live.lock_path)
    with contextlib.redirect_stderr(io.StringIO()):
        assert cli._rehearse(args, live, lock, game=object()) == 2
    assert "live saves" in rehearsal.refusal(live)
    copies = copies_config()
    assert rehearsal.refusal(replace(copies, data_dir=REPO / "var")).startswith("rehearse needs its own")
    assert rehearsal.refusal(copies) is None


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
