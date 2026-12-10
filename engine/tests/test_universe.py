import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import rfakes  # noqa: E402
from cv.adapters.bootstrap import new_universe  # noqa: E402
from cv.adapters.exporter import carry_by_universe  # noqa: E402
from cv.adapters.feed import last_day  # noqa: E402
from cv.export.build_players import career_from_seasons  # noqa: E402
from cv.export.idmap import IdMap  # noqa: E402
from cv.export.source import LeagueSource  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.season.audit import rating_audit, stat_audit  # noqa: E402
from cv.season.generate import overall  # noqa: E402
from cv.season.names import make_name, pools  # noqa: E402


def fresh():
    return new_universe(rfakes.make_config(CV_ENGINE="zengm"), seed="t")


def test_fresh_universe_is_full_varied_and_passes_the_audit():
    uni = fresh()
    ai = [p for p in uni["players"].values() if not p["friend"]]
    assert len(ai) == 12 * len(uni["teams"]) and len({p["name"] for p in ai}) == len(ai)
    assert len({p["name"].split(" ")[0] for p in ai}) > 150 and len({p["nationality"] for p in ai}) > 15
    assert all(p["height"] and p["weight"] and p["hometown"] and p["dob"] for p in ai)
    assert rating_audit(uni) == []
    mean = lambda lv: sum(overall(p) for p in ai if p["level"] == lv) / sum(1 for p in ai if p["level"] == lv)
    assert mean("prep") + 5 < mean("college") < mean("pro") - 5


def test_audit_catches_junk_and_twins():
    uni = fresh()
    pro = [p for p in uni["players"].values() if p["level"] == "pro"]
    for p in pro:
        p["ratings"] = {k: 9 for k in p["ratings"]}
    pro[1]["name"] = pro[0]["name"]
    found = " | ".join(rating_audit(uni))
    assert "junk" in found and "pro average overall" in found and "both named" in found


def test_ratings_hold_steady_over_ten_offseasons():
    uni, cfg = fresh(), prog.ProgressionConfig(seed="t")
    rng = random.Random(1)
    for _ in range(10):
        uni["calendar"]["phase"] = "offseason"
        for team in uni["teams"].values():
            team["wins"] = rng.randint(5, 25)
            team["losses"] = 30 - team["wins"]
        prog.run_offseason(uni, cfg, save=lambda *a: None)
        uni["calendar"]["season"] += 1
        uni["calendar"]["phase"] = "preseason"
    assert rating_audit(uni) == [], rating_audit(uni)


def test_names_avoid_real_players_and_repeats():
    rng, taken = random.Random(3), {"full": set(), "firsts": {}}
    names = [make_name(rng, "US", taken) for _ in range(500)]
    assert len(set(names)) == 500 and not set(names) & pools()[1]


def test_last_day_starts_over_each_season():
    uni = {"calendar": {"season": 2031}, "last_day": {"pro": 245}, "last_day_season": {"pro": 2030}}
    assert last_day(uni, "pro") == 0
    uni["last_day_season"]["pro"] = 2031
    assert last_day(uni, "pro") == 245


def test_one_page_per_player_across_leagues():
    ids = IdMap()
    prep = LeagueSource(key="prep", rosters={"1": {"players": [{"fbpb_id": "100001", "name": "Ann Lee", "uni": "p_a"}]}})
    pid = ids.get("prep", "100001", "Ann Lee")
    carry_by_universe(ids, [prep])
    college = LeagueSource(key="college", rosters={"1": {"players": [{"fbpb_id": "100777", "name": "Ann Lee", "uni": "p_a"}]}})
    carry_by_universe(ids, [college])
    assert ids.get("college", "100777", "Ann Lee") == pid
    rows = [{"gp": 30, "pts": 10.0, "fgm": 4.0, "fga": 9.0}, {"gp": 20, "pts": 20.0, "fgm": 8.0, "fga": 16.0}]
    career = career_from_seasons(rows, {"gp": 20})
    assert career["gp"] == 50 and career["pts_total"] == 700 and career["pts"] == 14.0


def test_stat_audit_flags_silly_lines():
    world = {"league": "pro", "teams": [{"id": "A"}, {"id": "B"}], "results": {str(i): {"home": 60, "away": 58} for i in range(20)},
             "stats": {"1": {"gp": 20, "pts": 1200, "reb": 100, "ast": 100, "fgm": 400, "fga": 800}},
             "boxes": {"1": {"teams": [{"players": [{"name": "X", "line": {"pts": 99}}]}]}}}
    found = " | ".join(stat_audit(world))
    assert "teams average" in found and "pts leader" in found and "99 pts" in found


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
