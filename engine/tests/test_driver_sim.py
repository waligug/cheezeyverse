import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: E402
from cv.driver import simdays  # noqa: E402
from cv.driver.errors import DriverError, LockNotHeld, OffseasonReached, SeasonBoundary, WrongLeague  # noqa: E402
from cv.driver.game import Game  # noqa: E402


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc as caught:
        return caught
    raise AssertionError(f"expected {exc.__name__}")


def main():
    fakes.install_clock()

    s = fakes.FakeSurface()
    assert simdays.sim_days(s, 14, days_left=20) == 14
    assert s.day == 14 and s.sim_clicks() == 14

    s = fakes.FakeSurface()
    raises(SeasonBoundary, simdays.sim_days, s, 14, days_left=10)
    assert s.clicks == [], "nothing may be clicked when the request crosses the season end"

    s = fakes.FakeSurface(drop_clicks=1)
    simdays.sim_days(s, 3, days_left=10)
    assert s.day == 3 and s.sim_clicks() == 4, "one swallowed click gets exactly one retry"

    s = fakes.FakeSurface(drop_clicks=5)
    err = raises(DriverError, simdays.sim_days, s, 3, days_left=10)
    assert "did not advance" in str(err) and s.sim_clicks() == 2, "a day that does not advance raises"

    s = fakes.FakeSurface(season_end_day=4)
    err = raises(OffseasonReached, simdays.sim_days, s, 10, days_left=10)
    assert s.day == 4 and err.days == 4, "stops the moment END SEASON is read, no click past it"

    s = fakes.FakeSurface(season_end_day=6)
    assert simdays.sim_until_offseason(s, limit=30) == 6

    s = fakes.FakeSurface(season_end_day=None)
    raises(DriverError, simdays.sim_until_offseason, s, 5)

    s = fakes.FakeSurface(boxes=["Schedule Warning"], drop_clicks=9)
    err = raises(DriverError, simdays.sim_days, s, 2, days_left=5)

    held = [False]
    s = fakes.FakeSurface()
    game = Game(s, Path(tempfile.mkdtemp()), lambda: held[0], log=lambda *_: None)
    game.active = "CV_Prep"
    raises(LockNotHeld, game.run_phase, "regular", 3, 10)
    held[0] = True
    raises(SeasonBoundary, game.run_phase, "regular", 3, None)
    assert game.run_phase("regular", 3, 10) == 3

    game.active = "CV_Pro"
    raises(WrongLeague, game.verify_active, "CV_Prep")
    game.active = None
    raises(WrongLeague, game.run_phase, "regular", 1, 5)

    root = Path(tempfile.mkdtemp())
    for name in ("CV_Prep", "CV_Pro"):
        (root / name).mkdir()
    game = Game(s, root, lambda: True, log=lambda *_: None)
    game.active = "CV_Prep"
    s.title = "Fast Break Pro Basketball 3 - CV_Pro"
    raises(WrongLeague, game.verify_active, "CV_Prep")
    s.title = "Fast Break Pro Basketball 3"
    game.verify_active("CV_Prep")
    print("ok test_driver_sim")


if __name__ == "__main__":
    main()
