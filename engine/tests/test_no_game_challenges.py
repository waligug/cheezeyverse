"""Review 3, finding 10: a game challenge needs games. None is dealt for a sim in which his team has no games (the
offseason, a team out of the playoffs, a league already done), and one offered before that rule (already saved by
the friend) is voided: no failed result, no miss, no nag."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_e2e_fake_game as e2e  # noqa: E402
import test_zengm as z  # noqa: E402
import zfakes  # noqa: E402
from cv.season import postsim  # noqa: E402
from cv.store import rows  # noqa: E402

FOCUSES = {f: {"name": f, "ratings": ["Passing"]} for f in ("handles", "passing", "shooting", "finishing")}
POOL = {t: {"id": t, "tier": t, "text": f"{t} one", "stat_check": {"stat": "blk", "op": ">=", "value": 2, "games": "total"}}
        for t in ("easy", "medium", "hard")}
CONTENT = {"challenges": POOL, "cards": {}, "training": {"focuses": FOCUSES}}


def friend(**kw):
    base = {"id": "p1", "db_id": "d1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep",
            "team": "WET", "pos": "PG", "age": 16, "ratings": {"Passing": 50}, "morale": 50, "fans": 0, "points": 0,
            "game_log": [dict(min=30, pts=12, reb=4, ast=6, day=d) for d in range(8)], "games_per_sim": [3, 3],
            "career": {"games": 8, "pts": 96}, "challenge_offers": ["old"]}
    return dict(base, **kw)


def uni_with(p, after=None):
    uni = {"players": {"p1": p}, "teams": {}, "calendar": {"season": 2030}, "deals": {}}
    if after:
        uni["rec"] = {"s9": {"after": {"phase": after, "leagues": {"prep": {"phase": after, "day": 0}}}}}
    return uni


def deal(sim, after=None, **kw):
    p = friend(**kw)
    uni = uni_with(p, after)
    sim = dict({"sim_id": "s9", "next_sim_id": "s10", "sim_no_global": 9, "games": [], "news": []}, **sim)
    postsim.step_deal_next(uni, sim, {}, {}, CONTENT)
    return p


def test_no_challenge_is_dealt_for_the_offseason():
    p = deal({"league_phases": {"prep": "playoffs"}, "champion": {"prep": "WET"}}, after="offseason")
    assert p["challenge_offers"] == [] and "challenge_specs" not in p
    assert rows.challenge_offer_rows(p, POOL) == [], "nothing goes out for the site to turn into a prompt"
    assert p["ask"]["kind"] == "practice", "the coach does not ask for games there are none of"
    assert deal({"contexts": ["offseason"]})["challenge_offers"] == []


def test_a_team_out_of_the_playoffs_or_done_gets_no_challenge():
    other = {"home": "AAA", "away": "BBB", "phase": "playoffs", "league": "prep", "day": 40}
    assert deal({"league_phases": {"prep": "playoffs"}, "games": [other]}, after="playoffs")["challenge_offers"] == []
    alive = deal({"league_phases": {"prep": "playoffs"}, "games": [dict(other, away="WET")]}, after="playoffs")
    assert sorted(alive["challenge_offers"]) == ["easy", "hard", "medium"], "a team still playing gets its three"
    assert deal({"league_phases": {"prep": "playoffs"}, "champion": {"prep": "AAA"}})["challenge_offers"] == []


def test_the_regular_season_still_deals_three():
    assert sorted(deal({"league_phases": {"prep": "regular"}}, after="regular")["challenge_offers"]) == ["easy", "hard", "medium"]


def settle(lines, games=(), offers=("easy", "medium", "hard")):
    p = friend(challenge_offers=list(offers), week={"focus": "passing", "challenge_pick": "hard"})
    uni = uni_with(p)
    sim = {"sim_id": "s9", "games": list(games), "news": []}
    postsim.step_challenges(uni, sim, {"p1": lines}, {}, CONTENT)
    return uni, p


def test_an_offered_challenge_with_no_games_is_voided_without_a_miss():
    uni, p = settle([])
    assert uni["challenge_results"] == {}, "no failed result row"
    assert not uni.get("events"), "no challenge_result event"
    assert p["challenge_offers"] == [], "the moment check does not read it as a no-show"
    extra = postsim.moment_extra(uni, {"sim_id": "s9", "news": []}, p, {})
    assert extra["challenge"] is None and extra["had_offers"] is False


def test_games_he_sat_out_or_played_still_count():
    game = {"home": "WET", "away": "AAA", "league": "prep", "day": 3}
    uni, _ = settle([], games=[game])
    assert uni["challenge_results"]["s9:p1"]["passed"] is False, "his team played, he did not: a miss as before"
    uni, _ = settle([{"min": 20, "blk": 3, "day": 3}], games=[game])
    assert uni["challenge_results"]["s9:p1"]["passed"] is True


def test_the_offseason_sim_deals_and_settles_no_challenge_end_to_end():
    folder = os.environ.get("CV_SIM_DIR")
    if folder and (Path(folder) / "dist" / "run.mjs").exists():
        from cv.zengm.sim import NodeRunner
        runner = NodeRunner(folder)
    else:
        runner = zfakes.FakeRunner()
    cfg, hub, g, svc, clock = z.setup(runner)
    for _ in range(9):
        nxt = next((v for v in g.sims.values() if v["status"] == "scheduled"), {})
        assert e2e.run_once(svc, hub, g, clock) == 0, e2e.LOG[-6:]
        if nxt.get("kind") == "playoff":
            off = next(v for v in g.sims.values() if v["status"] == "scheduled")
            assert off["kind"] == "offseason"
            assert not [k for k in g.offers if k[0] == off["id"]], "no challenge offered for the offseason sim"
        if nxt.get("kind") == "offseason":
            assert not [r for k, r in g.results.items() if k[0] == nxt["id"]], "no challenge result for the offseason"
            return
    raise AssertionError("never reached the offseason sim")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
