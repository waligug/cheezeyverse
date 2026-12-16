"""Review 4, finding 8: the games a friend's team has next sim come from the fixtures his league's save already holds,
counted over the days the next sim will play. The challenge offers and the coach's ask use that count, and the page
may call it scheduled. The playoffs keep the one-game minimum. Checked against what the next sim really played,
with the process restarted from disk between sims."""
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_zengm as z  # noqa: E402
import zfakes  # noqa: E402
from cv.adapters import feed, ingest  # noqa: E402
from cv.export.source import LeagueSource  # noqa: E402


def game(day, home, away, played, phase="regular"):
    return {"day": day, "home": home, "away": away, "played": played, "phase": phase,
            "date": date.fromordinal(date(2030, 10, 15).toordinal() + day - 1)}


def test_upcoming_counts_from_the_save_day_not_the_last_game():
    src = LeagueSource(key="prep", page_date="2030-10-24", games=[
        game(3, "A", "B", True), game(12, "A", "C", False), game(15, "B", "A", False), game(30, "A", "B", False),
        game(11, "C", "B", False, "allstar")])
    out = feed.upcoming(src, lambda name: name, 3, ["A", "B", "C", "D"])
    assert feed.save_day(src, 3) == 10, "the page date says day 10 even though the last game was day 3"
    assert out["A"] == [[2, "regular"], [5, "regular"], [20, "regular"]] and out["D"] == []
    fbpb = LeagueSource(key="prep", page_date="October 24, 2030", games=src.games)
    assert feed.save_day(fbpb, 3) == 10
    assert feed.save_day(LeagueSource(key="prep", games=src.games), 3) == 3, "no page date: the last game day"


def test_games_next_counts_the_days_the_next_sim_plays():
    fixtures = {"prep": {"A": [[2, "regular"], [5, "regular"], [20, "regular"]], "D": []}}
    assert ingest.games_next(fixtures, {"prep": {"phase": "regular", "days": 14}}) == {"prep": {"A": 2, "D": 0}}
    assert ingest.games_next(fixtures, {"prep": {"phase": "playoffs", "days": 14}}) == {}, "playoffs keep the minimum"
    assert ingest.games_next(fixtures, {"prep": {"phase": "preseason", "days": 14}}) == {}, "no preseason fixtures known"
    assert ingest.games_next(fixtures, None) == {}, "an old saved plan without legs"


def team_games(sim, level, team):
    return len({g["id"] for g in sim.get("games", []) if g.get("league") == level and team in (g["home"], g["away"])})


def check_runner(runner, sims=14):
    cfg, hub, gateway, svc, clock = z.setup(runner)
    checked, minimum, before = 0, 0, None
    for _ in range(sims):
        assert z.e2e.run_once(svc, hub, gateway, clock) == 0, z.e2e.LOG[-6:]
        f = z.e2e.friend(hub)
        sim = hub.uni["sims"][hub.uni["planned"]["key"]]
        if before and (f["level"], f["team"]) == before["seat"]:
            played = team_games(sim, *before["seat"])
            want, checks, ask = before["want"], before["checks"], before["ask"]
            if want is not None:
                assert played == want, (before, played)
                assert all(c["games_next"] == want and c["games_basis"] == "scheduled" for c in checks), checks
                assert all(c["games"] == "total" or c["games"] <= want for c in checks), checks
                assert not (ask or {}).get("games") or ask["games"] <= want, ask
                checked += 1
            elif checks and checks[0].get("games_basis") == "minimum":
                assert all(c["games"] in (1, "total") for c in checks) and played >= 1, (checks, played)
                minimum += 1
        before = {"seat": (f["level"], f["team"]), "want": (sim.get("games_next") or {}).get(f["level"], {}).get(f["team"]),
                  "checks": [s["stat_check"] for s in (f.get("challenge_specs") or {}).values()], "ask": f.get("ask")}
        hub._uni, hub.pulled = None, False  # a new process: everything comes back from disk
    assert checked >= 3, f"only {checked} sims compared"
    return checked, minimum


def test_fake_runner_fixtures_match_what_was_played():
    print("  compared", check_runner(zfakes.FakeRunner()))


def test_real_runner_fixtures_match_what_was_played():
    folder = os.environ.get("CV_SIM_DIR")
    if not folder or not (Path(folder) / "dist" / "run.mjs").exists():
        print("skip: CV_SIM_DIR has no built runner")
        return
    from cv.zengm.sim import NodeRunner
    print("  compared", check_runner(NodeRunner(folder)))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
