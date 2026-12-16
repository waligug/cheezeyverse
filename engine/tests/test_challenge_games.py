"""Review 3, finding 1: every challenge dealt can be finished in the games his team has next sim. Easy that needs
four games with two scheduled is never offered; a tier with nothing playable gets a points total for the sim."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cv.season import challenges, postsim  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
POOL = json.loads((ROOT / "content" / "challenges.json").read_text(encoding="utf-8"))
TEMPLATES = json.loads((ROOT / "content" / "challenge_templates.json").read_text(encoding="utf-8"))
FOCUSES = {f: {"name": f, "ratings": ["Passing"]} for f in ("handles", "passing", "shooting", "finishing")}


def can_finish(spec, games, level):
    """An independent best case: he plays every game and puts up a big but real line in each."""
    best = {"pts": 40, "reb": 20, "ast": 15, "stl": 6, "blk": 6, "tpm": 8, "tpa": 15, "ftm": 14, "fta": 18, "fgm": 16,
            "fga": 28, "oreb": 8, "dreb": 15, "tov": 0, "dd": 1, "td": 1, "wins": 1,
            "min": {"prep": 32, "college": 40, "pro": 48}[level]}
    line = dict(best, win=True, min=best["min"])
    line = {k: v for k, v in line.items() if k not in ("dd", "td", "wins")}
    return challenges.evaluate(spec, [line] * games)["passed"]


def test_every_dealt_offer_fits_the_games_ahead():
    for games in (1, 2, 3, 4):
        for level in ("prep", "college", "pro"):
            for pos in ("PG", "SG", "SF", "PF", "C"):
                history = []
                for n in range(40):
                    p = {"id": f"p{pos}", "pos": pos, "level": level}
                    specs = challenges.deal(POOL, p, f"s{n}", history, games)
                    assert [s["tier"] for s in specs.values()] == ["easy", "medium", "hard"]
                    for cid, spec in specs.items():
                        check = spec["stat_check"]
                        assert check["games_next"] == games, "the page can show how many games are scheduled"
                        if check["games"] != "total":
                            assert check["games"] <= games, (games, cid)
                        assert can_finish(spec, games, level), (games, level, cid, check)
                    history.append(list(specs))


def test_no_games_no_offers():
    assert challenges.deal(POOL, {"id": "p1", "pos": "PG", "level": "prep"}, "s1", [], 0) == {}


def test_four_games_still_get_the_four_game_ones():
    seen = {cid for n in range(200) for cid in challenges.deal(POOL, {"id": "p1", "pos": "SG", "level": "prep"},
                                                                f"s{n}", [], 4)}
    four = {c["id"] for c in POOL if c["stat_check"]["games"] == 4 and not c["positions"]}
    assert seen & four, "a full sim keeps the multi-game goals"
    two = {cid for n in range(200) for cid in challenges.deal(POOL, {"id": "p1", "pos": "SG", "level": "prep"},
                                                               f"s{n}", [], 2)}
    assert not two & four


def test_a_dry_tier_gets_a_points_total():
    pool = [{"id": f"x{t}", "tier": t, "text": "four", "positions": None,
             "stat_check": {"stat": "pts", "op": ">=", "value": 6, "games": 4}} for t in challenges.TIERS]
    specs = challenges.deal(pool, {"id": "p1", "pos": "PG", "level": "prep"}, "s1", [], 2)
    assert list(specs) == ["ch_total_easy_8", "ch_total_medium_16", "ch_total_hard_28"]
    easy = specs["ch_total_easy_8"]
    assert easy["text"] == "Score 8 points across the sim, any way you can."
    assert challenges.evaluate(easy, [{"pts": 5, "min": 20}, {"pts": 3, "min": 18}])["passed"]
    assert specs == challenges.deal(pool, {"id": "p1", "pos": "PG", "level": "prep"}, "s1", [], 2), "same seed, same deal"


def test_unknown_games_keep_the_old_deal():
    p = {"id": "p1", "pos": "PG"}
    assert challenges.deal_offers(POOL, p, "s1", []) == list(challenges.deal(POOL, p, "s1", [], None))


def friend(**kw):
    return dict({"id": "p1", "db_id": "d1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep",
                 "team": "WET", "pos": "PG", "age": 16, "ratings": {"Passing": 50}, "morale": 50, "fans": 0, "points": 0,
                 "challenge_offers": []}, **kw)


def deal_next(games_per_sim, templates=None, next_id="s10", after=None, log=(), **sim_kw):
    p = friend(games_per_sim=games_per_sim, game_log=[dict(l) for l in log])
    uni = {"players": {"p1": p}, "teams": {}, "calendar": {"season": 2030}, "deals": {}}
    if after:
        uni["rec"] = {"s9": {"after": {"phase": after, "leagues": {"prep": {"phase": after, "day": 40}}}}}
    sim = dict({"sim_id": "s9", "next_sim_id": next_id, "sim_no_global": 9, "games": [], "news": []}, **sim_kw)
    content = {"challenges": {c["id"]: c for c in POOL}, "cards": {}, "training": {"focuses": FOCUSES}}
    if templates:
        content["quest_templates"] = templates
    postsim.step_deal_next(uni, sim, {}, {}, content)
    return p


def test_postsim_deals_by_the_games_ahead():
    for games in (1, 2, 3, 4):
        p = deal_next([games, games])
        assert len(p["challenge_offers"]) == 3
        for cid in p["challenge_offers"]:
            spec = postsim.challenge_spec(p, cid, {c["id"]: c for c in POOL})
            assert spec["stat_check"]["games_next"] == games
            assert can_finish(spec, games, "prep"), (games, cid)


LOG = [dict(min=28, pts=11 + d % 7, reb=3 + d % 4, ast=2 + d % 3, stl=d % 2, blk=0, tpm=1, ftm=2, fta=3, fgm=4,
           oreb=1, dreb=2 + d % 3, tov=2, day=d) for d in range(15)]
PLAYOFF = {"league_phases": {"prep": "playoffs"}, "playoff_alive": {"prep": ["WET", "AAA"]},
           "games": [{"id": "g1", "league": "prep", "home": "WET", "away": "AAA", "phase": "playoffs", "day": 38}]}


def test_a_short_playoff_series_only_gets_one_game_goals():
    """Three games in each recent sim, two playoff games next: the estimate says three, the series promises one."""
    for n in range(60):
        p = deal_next([3, 3, 3], TEMPLATES, f"s2030-playoffs-{n}", "playoffs", LOG, **PLAYOFF)
        assert len(p["challenge_offers"]) == 3
        for cid in p["challenge_offers"]:
            check = postsim.challenge_spec(p, cid, {c["id"]: c for c in POOL})["stat_check"]
            assert check["games_next"] == 1 and check["games_basis"] == "minimum", (n, cid, check)
            assert check["games"] in (1, "total"), (n, cid, check)


def test_known_fixtures_are_scheduled():
    p = deal_next([3, 3], TEMPLATES, "s10", "regular", LOG, games_next={"prep": {"WET": 2}})
    checks = [p["challenge_specs"][c]["stat_check"] for c in p["challenge_offers"]]
    assert {(c["games_next"], c["games_basis"]) for c in checks} == {(2, "scheduled")}
    assert all(c["games"] == "total" or c["games"] <= 2 for c in checks)
    p = deal_next([3, 3], None, "s10", "regular")
    assert {p["challenge_specs"][c]["stat_check"]["games_basis"] for c in p["challenge_offers"]} == {"estimate"}


def held(check, lines, games):
    spec = {"tier": "medium", "text": "Get three rebounds in three different games.", "stat_check": check}
    p = friend(challenge_offers=["q"], challenge_specs={"q": spec}, week={"challenge_pick": "q"})
    uni = {"players": {"p1": p}, "teams": {}, "calendar": {"season": 2030}, "deals": {}}
    sim = {"sim_id": "s9", "news": [], "games": [{"id": f"g{i}", "league": "prep", "home": "WET", "away": "AAA",
                                                  "phase": "playoffs", "day": 30 + i} for i in range(games)]}
    postsim.step_challenges(uni, sim, {"p1": lines}, {}, {"challenges": {}})
    return uni, p


def test_a_goal_his_team_ran_out_of_games_for_is_called_off():
    three = {"stat": "reb", "op": ">=", "value": 3, "games": 3, "window": "sim", "games_next": 3, "games_basis": "estimate"}
    uni, p = held(three, [dict(min=30, reb=5, day=30), dict(min=30, reb=6, day=31)], 2)
    assert uni["challenge_results"] == {} and not uni.get("events"), "no failed result, no miss announced"
    assert p["challenge_offers"] == []
    uni, _ = held(three, [dict(min=30, reb=5, day=30 + i) for i in range(3)], 3)
    assert uni["challenge_results"]["s9:p1"]["passed"], "a full schedule still settles"


def test_a_swept_team_settles_one_game_goals_and_gets_no_more():
    one = {"stat": "reb", "op": ">=", "value": 8, "games": 1, "window": "sim", "games_next": 1, "games_basis": "minimum"}
    uni, _ = held(one, [dict(min=30, reb=4, day=30), dict(min=30, reb=5, day=31)], 2)
    assert uni["challenge_results"]["s9:p1"]["passed"] is False, "two games were enough to try: an honest miss"
    swept = dict(PLAYOFF, playoff_alive={"prep": ["AAA"]})
    assert deal_next([3, 3], TEMPLATES, "s10", "playoffs", LOG, **swept)["challenge_offers"] == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
