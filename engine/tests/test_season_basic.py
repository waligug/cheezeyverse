import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import calendar as cal
from cv.season import journal as jr
from cv.season import points
from cv.season.challenges import deal_offers, evaluate

CHALLENGES = (
    [{"id": f"e{i}", "tier": "easy", "stat_check": {"stat": "pts", "op": ">=", "value": 10}, "positions": None} for i in range(6)]
    + [{"id": f"m{i}", "tier": "medium", "stat_check": {"stat": "reb", "op": ">=", "value": 8}, "positions": None} for i in range(6)]
    + [{"id": f"h{i}", "tier": "hard", "stat_check": {"stat": "td", "op": ">=", "value": 1}, "positions": None} for i in range(5)]
    + [{"id": "big", "tier": "hard", "stat_check": {"stat": "blk", "op": ">=", "value": 3}, "positions": ["C"]}]
)


def test_pay_idempotent_and_capped():
    uni = {"players": {"p1": {"id": "p1"}}}
    summary = points.summarize([{"pts": 31, "reb": 12, "ast": 10}], {"career_high": 25, "player_of_week": True})
    entries = points.sim_pay("s1", "p1", summary)
    amounts = {e["reason"]: e["amount"] for e in entries}
    assert amounts["sim_pay"] == 10
    assert sum(v for k, v in amounts.items() if k != "sim_pay") == 10, amounts
    assert "double_double" not in amounts
    assert len(points.post(uni, entries)) == len(entries)
    assert points.post(uni, entries) == []
    assert uni["players"]["p1"]["points"] == 20
    assert points.balance(uni, "p1") == 20


def test_small_bonuses():
    s = points.summarize([{"pts": 12, "reb": 11}], {"career_high": 30})
    got = {e["reason"]: e["amount"] for e in points.sim_pay("s2", "p", s)}
    assert got == {"sim_pay": 10, "double_double": 2}
    benched = points.sim_pay("s2", "p", points.summarize([], {"player_of_week": True}))
    assert [(e["reason"], e["amount"]) for e in benched] == [("sim_pay", 10)], "flat pay every sim, bonuses need games"


def test_challenge_payout_outside_cap():
    uni = {"players": {"p1": {"id": "p1"}}}
    s = points.summarize([{"pts": 40, "reb": 10, "ast": 10}], {"career_high": 20, "player_of_week": True})
    entries = points.sim_pay("s3", "p1", s) + [points.challenge_entry("s3", "p1", "h1", "hard")]
    points.post(uni, entries)
    assert uni["players"]["p1"]["points"] == 30


def test_deal_offers():
    player = {"id": "p1", "pos": "PG"}
    history = []
    for n in range(15):
        offers = deal_offers(CHALLENGES, player, f"sim{n}", history)
        assert [o[0] for o in offers] == ["e", "m", "h"]
        assert "big" not in offers
        assert offers == deal_offers(CHALLENGES, player, f"sim{n}", history)
        recent = {c for h in history[-10:] for c in h}
        assert not recent & set(offers) or n >= 4
        history.append(offers)
    seen = {o for n in range(40) for o in deal_offers(CHALLENGES, {"id": "p2", "pos": "C"}, f"z{n}", [])}
    assert "big" in seen


def test_evaluate():
    total = {"stat_check": {"stat": "pts", "op": ">=", "value": 30, "games": "total", "window": "sim"}}
    assert evaluate(total, [{"pts": 12}, {"pts": 20}])["passed"]
    assert not evaluate(total, [{"pts": 12}, {"pts": 10}])["passed"]
    each = {"stat_check": {"stat": "pts", "op": ">=", "value": 15, "games": 2, "window": "sim"}}
    assert evaluate(each, [{"pts": 15}, {"pts": 9}, {"pts": 22}])["passed"]
    assert not evaluate(each, [{"pts": 15}, {"pts": 9}])["passed"]
    assert not evaluate(each, [{"pts": 40}])["passed"]
    dd = {"stat_check": {"stat": "dd", "op": ">=", "value": 1, "games": 1}}
    assert evaluate(dd, [{"pts": 10, "reb": 10}])["passed"]
    wins = {"stat_check": {"stat": "wins", "op": ">=", "value": 2, "games": "total"}}
    assert evaluate(wins, [{"win": True}, {"win": True}, {"win": False}])["passed"]
    assert not evaluate(dd, [])["passed"]


def test_at_most_checks_need_a_game_played():
    careful = {"stat_check": {"stat": "tov", "op": "<=", "value": 2, "games": "total", "window": "sim"}}
    assert not evaluate(careful, [])["passed"], "no games, no pass"
    assert not evaluate(careful, [{"min": 0, "tov": 0}])["passed"], "a bench seat with no minutes is not a game"
    assert evaluate(careful, [{"min": 0, "tov": 9}, {"min": 20, "tov": 1}])["passed"], "only played games count"
    three = {"stat_check": {"stat": "tov", "op": "<=", "value": 0, "games": 3, "window": "sim"}}
    assert not evaluate(three, [{"min": 20, "tov": 0}, {"min": 0, "tov": 0}, {"min": 15, "tov": 0}])["passed"]


def test_calendar_flow():
    cfg = cal.CalendarConfig(leagues=(("prep", 14, 30), ("pro", 14, 30)))
    state = cal.CalendarState(season=1)
    plan = cal.plan_sim(state, cfg)
    assert plan.days == 14 and plan.completes_phase and set(plan.legs) == {"prep", "pro"}
    state = cal.apply_sim(state, plan)
    try:
        cal.plan_sim(state, cfg)
        raise AssertionError("should need advance")
    except cal.PhaseComplete:
        pass
    state = cal.advance_phase(state, cfg)
    days = []
    while state.phase == "regular":
        plan = cal.plan_sim(state, cfg)
        days.append(plan.days)
        state = cal.apply_sim(state, plan)
        if plan.completes_phase:
            break
    assert days == [14, 16], days
    try:
        cal.apply_sim(state, plan)
        raise AssertionError("stale")
    except cal.StaleSim:
        pass
    assert state.sims_in_season == 2
    for expected in ("playoffs", "offseason", "preseason"):
        state = cal.advance_phase(state, cfg)
        assert state.phase == expected
        if expected != "preseason":
            state = cal.apply_sim(state, cal.plan_sim(state, cfg))
    assert state.season == 2 and state.sims_in_season == 0 and cal.league_phases(state, cfg) == {"prep": "preseason", "pro": "preseason"}


def test_journal_resume():
    holder, saves, calls = {"n": 0}, [], []

    def save(h):
        saves.append(1)

    def step_a(work):
        work["n"] += 1
        calls.append("a")
        return {"v": 1}

    def step_b(work):
        calls.append("b")
        if calls.count("b") == 1:
            raise RuntimeError("boom")
        work["n"] += 10

    jr.run_step(holder, "r", "a", {}, step_a, save)
    try:
        jr.run_step(holder, "r", "b", {}, step_b, save)
        raise AssertionError
    except RuntimeError:
        pass
    assert holder["n"] == 1 and holder["journal"]["r"]["b"]["status"] == "failed"
    assert jr.first_unfinished(holder["journal"], "r", ["a", "b"]) == "b"
    jr.run_step(holder, "r", "a", {}, step_a, save)
    jr.run_step(holder, "r", "b", {}, step_b, save)
    jr.run_step(holder, "r", "b", {}, step_b, save)
    assert holder["n"] == 11 and calls == ["a", "b", "b"]
    assert jr.first_unfinished(holder["journal"], "r", ["a", "b"]) is None


def test_depth_info_names_the_spot():
    from cv.season.roles import depth_info
    info = depth_info(2, 10, 12, 22.5, 3)
    assert info["spot"] == "No. 3 in minutes" and info["role"] == "sixth_man" and info["role_name"] == "6th man"
    assert depth_info(0, 0, 12, 0.0, 9)["spot"] is None


def test_recent_games_for_my_player():
    from cv.adapters.ingest import recent_games
    uni = {"teams": {"T2": {"abbr": "BRI"}}}
    games = recent_games(uni, [{"pts": 9, "reb": 2, "ast": 1, "opp": "T2", "win": False, "day": 3},
                               {"pts": 21, "reb": 5, "ast": 4, "opp": "T2", "win": True, "day": 5}])
    assert games[0] == {"result": "W", "opp": "BRI", "day": 5, "line": "21 pts, 5 reb, 4 ast"} and len(games) == 2


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
