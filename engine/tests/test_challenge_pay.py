"""Review 5, findings 4 and 5: a win always pays, a call-off is only for a real fixture shortfall, both generators
deal only reachable targets, and every stat a challenge uses reads right off a real ZenGM box line."""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cv.season import challenges, postsim, quests  # noqa: E402
from cv.zengm.sim import line_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
POOL = json.loads((ROOT / "content" / "challenges.json").read_text(encoding="utf-8"))
TEMPLATES = json.loads((ROOT / "content" / "challenge_templates.json").read_text(encoding="utf-8"))
BIG = dict(min=48, pts=45, orb=8, drb=15, ast=15, stl=6, blk=6, fg=16, fga=28, tp=8, tpa=15, ft=14, fta=18, tov=0)


def zengm(**stat):
    """A box line the way the feed hands it over: ZenGM's line plus the win flag."""
    return dict(line_of(stat), win=True)


def settle(spec, lines, games):
    p = {"id": "p1", "db_id": "d1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep",
         "team": "WET", "pos": "PG", "points": 0, "challenge_offers": ["q"], "challenge_specs": {"q": spec},
         "week": {"challenge_pick": "q"}}
    uni = {"players": {"p1": p}, "teams": {}, "calendar": {"season": 2030}, "deals": {}}
    sim = {"sim_id": "s9", "news": [], "games": [{"id": f"g{i}", "league": "prep", "home": "WET", "away": "AAA",
                                                  "phase": "playoffs", "day": 30 + i} for i in range(games)]}
    postsim.step_challenges(uni, sim, {"p1": lines}, {}, {"challenges": {}})
    return uni, p


def old_offer(stat, value, games=1, tier="hard"):
    return {"tier": tier, "text": "dealt under the old rule", "stat_check": {
        "stat": stat, "op": ">=", "value": value, "games": games, "window": "sim", "games_next": 1,
        "games_basis": "minimum"}}


def test_a_win_beyond_the_old_limits_still_pays():
    for stat, value, line in (("pts", 42, zengm(min=36, pts=46)), ("stl", 8, zengm(min=36, stl=9)),
                              ("min", 34, zengm(min=36))):
        uni, p = settle(old_offer(stat, value), [line], 1)
        result = uni["challenge_results"].get("s9:p1")
        assert result and result["passed"] and result["points"] == 10, (stat, result)
        assert p["points"] == 10
        assert any(e["type"] == "challenge_result" and e["payload"]["passed"] for e in uni["events"])


def test_a_miss_on_a_full_schedule_is_a_miss_not_a_call_off():
    uni, p = settle(old_offer("pts", 42), [zengm(min=30, pts=20)], 1)
    assert uni["challenge_results"]["s9:p1"]["passed"] is False


def test_only_a_fixture_shortfall_calls_it_off():
    two = old_offer("reb", 5, games=2, tier="medium")
    uni, p = settle(two, [zengm(min=30, orb=1, drb=6)], 1)
    assert uni["challenge_results"] == {} and p["challenge_offers"] == []
    uni, _ = settle(two, [zengm(min=30, orb=1, drb=6), zengm(min=30, orb=1, drb=6)], 2)
    assert uni["challenge_results"]["s9:p1"]["passed"]


def test_defensive_boards_come_from_a_zengm_line():
    line = zengm(min=20, orb=2, drb=9)
    assert "dreb" not in line
    assert challenges.stat_of(line, "dreb") == quests.stat_of(line, "dreb") == 9
    total = {"stat": "dreb", "op": ">=", "value": 6, "games": "total", "window": "sim"}
    each = dict(total, games=2)
    assert challenges.evaluate({"stat_check": total}, [line]) == {"passed": True, "progress": 9, "target": 6}
    assert challenges.evaluate({"stat_check": each}, [line, line])["passed"]
    assert not challenges.evaluate({"stat_check": each}, [line, zengm(min=20, orb=5, drb=3)])["passed"]
    told = {"min": 20, "reb": 20, "oreb": 2, "dreb": 7}
    assert challenges.stat_of(told, "dreb") == 7, "an explicit count wins over the difference"
    assert challenges.evaluate({"stat_check": total}, [told, told])["progress"] == 14


def check_of(spec):
    return spec["stat_check"] if "stat_check" in spec else spec


def winning_lines(check, level="pro"):
    line = zengm(**BIG)
    assert check["op"] in ("<=", ">=", ">"), check
    if check["op"] != "<=":
        assert challenges.stat_of(line, check["stat"]) > 0, f"{check['stat']} reads as zero off a ZenGM line"
    need = check.get("games", 1)
    if need == "total":
        per = max(challenges.stat_of(line, check["stat"]), 1)
        return [line] * max(1, math.ceil((check["value"] + 1) / per))
    return [line] * need


def test_every_pool_challenge_can_be_won_on_zengm_lines():
    for c in POOL:
        assert challenges.evaluate(c, winning_lines(c["stat_check"]))["passed"], c["id"]


def test_every_template_target_can_be_won_on_zengm_lines():
    for tpl in TEMPLATES:
        for games in (1, 2, 3, 4):
            for n, g, _ in quests.targets(tpl, {v: 1 / 16 for v in range(16)}, games):
                check = {"stat": tpl["stat"], "op": tpl["op"], "value": n,
                         "games": "total" if tpl["mode"] == "total" else (g if tpl["mode"] == "games" else 1)}
                if not challenges.playable({"stat_check": check}, {"level": "pro"}, games):
                    continue
                assert challenges.evaluate({"stat_check": check}, winning_lines(check))["passed"], (tpl["id"], n, g)


def test_both_generators_deal_only_reachable_targets():
    for games in range(1, 9):
        for i in range(60):
            p = {"id": str(i), "pos": "PG", "level": "prep", "team": "A",
                 "game_log": [dict(pts=n, min=27, reb=5, oreb=1, stl=2, ast=3, blk=1) for n in (23, 31, 41, 44)]}
            for spec in quests.deal(TEMPLATES, p, "s2030-regular-1", [], games=games, basis="scheduled").values():
                assert challenges.playable(spec, p, games), (games, i, spec)
            for spec in challenges.deal(POOL, p, f"s{i}", [], games).values():
                assert challenges.playable(spec, p, games), (games, i, spec)



def test_a_few_seconds_on_the_floor_is_a_game_and_a_dnp_is_not():
    from cv.adapters import ingest
    for minutes in (0.4, 0.6):
        small = zengm(min=minutes, drb=1, stl=1)
        assert small["min"] == round(minutes) and small["played"] is True
        uni, p = settle(old_offer("dreb", 6, "total"), [zengm(min=24, drb=5), small], 2)
        assert uni["challenge_results"]["s9:p1"]["progress"] == 6 and p["points"] == 10, minutes
        uni, p = settle(old_offer("stl", 1), [small], 1)
        assert uni["challenge_results"]["s9:p1"]["passed"] and p["points"] == 10, minutes
        assert None not in quests.game_dist([small], "stl") and quests._avg([small], "stl") == 1.0
        friend = {}
        ingest.book_career(friend, [small])
        assert friend["career"]["games"] == 1
    dnp = zengm(min=0)
    assert dnp["played"] is False
    uni, p = settle(old_offer("dreb", 6, "total"), [zengm(min=24, drb=5), dnp], 2)
    assert uni["challenge_results"]["s9:p1"]["progress"] == 5 and p["points"] == 0
    few = {"stat": "tov", "op": "<=", "value": 1, "games": 1, "window": "sim"}
    assert not challenges.evaluate({"stat_check": few}, [dnp])["passed"], "sitting out cannot pass a <= goal"
    assert quests.game_dist([dnp], "stl") == {None: 1.0}
    friend = {}
    ingest.book_career(friend, [dnp])
    assert friend["career"]["games"] == 0
    assert challenges.evaluate({"stat_check": few}, [{"min": 12, "tov": 0}])["passed"], "old lines without the flag"

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
