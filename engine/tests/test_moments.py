import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards, moments, trust  # noqa: E402
from cv.store import rows  # noqa: E402

TEAMS = {"ALB": {"name": "Albany Tulips"}}


def line(**kw):
    base = {"min": 10, "pts": 4, "reb": 2, "ast": 1, "stl": 0, "blk": 0, "tov": 1, "pf": 1, "fgm": 2, "fga": 4,
            "tpm": 0, "tpa": 0, "ftm": 0, "fta": 0, "oreb": 0, "gs": 0, "win": True, "opp": "ALB", "day": 9, "grade": "C"}
    return dict(base, **kw)


def friend(**kw):
    base = {"id": "p1", "name": "Gravy Jones", "friend": True, "level": "prep", "pos": "PF", "team": "WET",
            "game_log": [line() for _ in range(6)], "career": {"games": 8, "pts": 40, "best_pts": 9},
            "workload": {"2026": {"gp": 6, "gs": 0}}, "ratings": {}, "fans": 0, "points": 0}
    return dict(base, **kw)


def ids(found):
    return [m["id"] for m in found]


def by_id(found):
    return {m["id"]: m["facts"] for m in found}


def test_career_high_quotes_the_real_game():
    p = friend(career={"games": 8, "pts": 54, "best_pts": 14})
    found = moments.detect(p, [line(pts=3), line(pts=14, reb=5, fgm=6, fga=9)], {"career_high": 9}, {}, TEAMS)
    assert ids(found)[0] == "career_high"
    facts = by_id(found)["career_high"]
    assert facts["points"] == "14 points" and facts["old_high"] == "9 points" and facts["opp"] == "Albany Tulips"
    assert facts["shooting"] == "6 of 9" and facts["line"] == "14 points, 5 rebounds and 1 assist"


def test_a_dnp_is_only_ever_a_dnp():
    found = moments.detect(friend(), [line(min=0, pts=0), line(min=0, pts=0)], {}, {}, TEAMS)
    assert by_id(found)["dnp"] == {"games": "2 games"}
    assert not {"scoreless", "after_win", "after_loss", "mop_up"} & set(ids(found))


def test_singular_facts_read_right():
    facts = moments.game_facts(line(pts=1, reb=1, ast=0, min=1), TEAMS)
    assert facts["points"] == "1 point" and facts["minutes"] == "1 minute" and facts["line"] == "1 point and 1 rebound"


def test_scoreless_needs_real_minutes():
    assert "scoreless" in ids(moments.detect(friend(), [line(pts=0, min=9, fgm=0)], {}, {}, TEAMS))
    short = moments.detect(friend(), [line(pts=0, min=3, fgm=0)], {}, {}, TEAMS)
    assert "scoreless" not in ids(short) and "mop_up" in ids(short)


def test_first_start_only_once():
    assert "first_start" in ids(moments.detect(friend(), [line(gs=1)], {}, {}, TEAMS))
    veteran = friend(workload={"2026": {"gp": 6, "gs": 3}})
    found = ids(moments.detect(veteran, [line(gs=1)], {}, {}, TEAMS))
    assert "first_start" not in found and "spot_start" in found


def test_minutes_swing_against_his_own_usual():
    up = by_id(moments.detect(friend(), [line(min=22), line(min=20)], {}, {}, TEAMS))
    assert up["minutes_up"]["usual_minutes"] == "10 minutes" and up["minutes_up"]["sim_minutes"] == "21 minutes"
    assert "minutes_down" in ids(moments.detect(friend(), [line(min=5), line(min=0)], {}, {}, TEAMS))


def test_state_moments_and_no_false_fan_milestone():
    p = friend(fans=3000, morale=80, points=55, depth={"gp": 6, "role": "bench", "mpg": 10.0, "minutes_rank": 8, "tier": "bench"})
    found = by_id(moments.detect(p, [line()], {}, {"contexts": ["playoffs"]}, TEAMS,
                                 {"challenge": {"passed": True, "text": "Score ten", "points": 6}, "gains": {"Passing": 2}}))
    assert "fans_milestone" not in found, "fans he already had are not a new milestone"
    assert found["quest_hit"] == {"quest": "Score ten", "quest_points": "6 points"}
    assert found["rating_up"] == {"skill": "passing", "gain": "2 points"} and found["points_banked"] == {"bank": "55 points"}
    assert found["bench"] == {"mpg": "10 minutes a game", "rank": "8th"} and "mood_high" in found and "playoffs" in found
    p["fans"] = 5200
    assert by_id(moments.detect(p, [line()], {}, {}, TEAMS))["fans_milestone"] == {"fans": "5,000 fans"}


def test_every_moment_only_offers_catalogued_facts():
    p = friend(depth={"gp": 6, "role": "bench", "mpg": 10.0, "minutes_rank": 8})
    big = line(pts=22, reb=11, ast=5, stl=2, blk=1, tov=4, pf=5, fgm=8, fga=10, tpm=3, tpa=4, ftm=1, fta=6, gs=1, pog=True, min=30)
    for found in (moments.detect(p, [big], {"career_high": 9, "player_of_week": True}, {}, TEAMS),
                  moments.detect(friend(), [line(min=9, pts=0, fgm=0, fga=6, tpa=3, grade="F", win=False)], {}, {}, TEAMS)):
        for m in found:
            assert set(m["facts"]) <= set(moments.CATALOG[m["id"]][2]), (m["id"], m["facts"])
        assert [m["weight"] for m in found] == sorted((m["weight"] for m in found), reverse=True)


CARD = {"id": "cc_900", "level": ["prep"], "path": None, "when": {"moment": "career_high"}, "title": "New High",
        "body": "{points} against the {opp}. {coach} wants a word.", "safe_option": "a", "options": [
            {"id": "a", "label": "Shrug", "result": "Fine.", "lesson": "Small.", "effects": {"points": 2}},
            {"id": "b", "label": "Ask {coach} for more", "result": "{coach} nods.", "lesson": "Trust up 2.",
             "effects": {"points": 1, "trust": 2}}]}


def test_card_is_filled_with_the_moment_and_resolves_from_its_own_copy():
    p = friend(career={"games": 8, "pts": 54, "best_pts": 14})
    found = moments.detect(p, [line(pts=14)], {"career_high": 9}, {}, TEAMS)
    deal = cards.deal_card([CARD], p, "s1", 4, found, fill=lambda c, pl: {"coach": "Coach Hale"})
    assert deal["moment"] == "career_high" and deal["safe"] == "a"
    assert deal["filled"]["body"] == "14 points against the Albany Tulips. Coach Hale wants a word."
    assert deal["filled"]["options"][1]["label"] == "Ask Coach Hale for more"
    rewritten = dict(CARD, options=[{"id": "a", "label": "x", "result": "y", "lesson": "z", "effects": {"points": 99}}])
    deal["pending_answer"] = "b"
    cards.settle([deal], {"cc_900": rewritten}, {"p1": p}, 5, "s2")
    assert deal["status"] == "answered" and p["trust"] == 52
    out = rows.deal_result(deal, rewritten, "answered")
    assert out["text"] == "Coach Hale nods." and out["effects"]["trust"] == 2
    legacy = {"key": "k", "card_id": "gone", "player_id": "p1", "status": "open", "deadline_sim_no": 1,
              "filled": {"options": [{"id": "a", "effects": {"points": 9, "morale": -2}}, {"id": "b", "effects": {"points": 3}}]}}
    cards.settle([legacy], {}, {"p1": p}, 9, "s3")
    assert legacy["status"] == "expired" and legacy["answer"] == "b", "an old open card expires to its harmless option"


FOCUSES = {"finishing": {"ratings": ["InsideScoring"]}, "rebounding": {"ratings": ["DReb", "OReb"]},
           "post_d": {"ratings": ["PostDefense"]}, "shooting": {"ratings": ["JumpShot"]}}


def test_trust_moves_playing_time_only_for_friends():
    assert trust.pt_factor({"friend": False, "trust": 100}) == 1.0 and trust.pt_factor({"friend": True}) == 1.0
    assert trust.pt_factor({"friend": True, "trust": 100}) == 1.06 and trust.pt_factor({"friend": True, "trust": 0}) == 0.94
    assert trust.pt_factor({"friend": True, "trust": 50}) == 1.0


def test_ask_is_built_from_his_own_games_and_judged_on_them():
    varied = [line(reb=n % 4, tov=n % 3, ast=n % 2, pf=(n * 2) % 4, fgm=1 + n % 3, fga=4 + n % 3) for n in range(12)]
    p = friend(game_log=varied, ratings={"InsideScoring": 30, "DReb": 50, "OReb": 50, "PostDefense": 60})
    for n in range(40):
        ask = trust.deal_ask(p, f"s{n}", FOCUSES, 2)
        assert ask and ask["sim_id"] == f"s{n}"
        if ask["kind"] == "game":
            assert 0.45 <= ask["odds"] <= 0.78 and ask["games"] == 2
    kinds = {trust.deal_ask(p, f"t{n}", FOCUSES, 2)["kind"] for n in range(40)}
    assert kinds == {"game", "practice"}
    rookie = friend(game_log=[line(min=2)], ratings={"InsideScoring": 30, "DReb": 50, "OReb": 50, "PostDefense": 60})
    ask = trust.deal_ask(rookie, "s1", FOCUSES, 2)
    assert ask["kind"] == "practice" and ask["focus"] == "finishing", "a man who barely plays is asked to work on his weakest part"
    assert trust.judge_ask(ask, [], {"focus": "finishing"})[0] is True and trust.judge_ask(ask, [], {"focus": "shooting"})[0] is False
    game = {"kind": "game", "stat": "tov", "op": "<=", "value": 2, "text": "x"}
    assert trust.judge_ask(game, [line(tov=1), line(tov=1)], {})[0] is True
    assert trust.judge_ask(game, [line(tov=3), line(tov=0)], {})[0] is False
    assert trust.judge_ask(game, [line(min=0), line(min=0)], {})[0] is None, "sitting out cannot pass or fail an ask"


def test_hurt_player_is_not_told_he_sat():
    sat = [line(min=0, pts=0), line(min=0, pts=0)]
    assert "dnp" in ids(moments.detect(friend(), sat, {}, {}, TEAMS))
    found = ids(moments.detect(friend(), sat, {}, {}, TEAMS, {"hurt": True, "injury": "sprained ankle"}))
    assert "dnp" not in found and "injured" in found


def test_card_file_lists_the_same_moments_as_the_engine():
    import json
    data = json.loads((Path(__file__).resolve().parents[2] / "content" / "choice_cards.json").read_text(encoding="utf-8"))
    assert list(data["moments"]) == list(moments.CATALOG)
    used = {c["when"]["moment"] for c in data["cards"]}
    assert used == set(moments.CATALOG), "every moment needs cards, or a friend can get a sim with no card"


def test_settle_logs_every_reason_with_real_numbers():
    p = friend()
    p["ask"] = {"kind": "game", "id": "reb", "stat": "reb", "op": ">=", "value": 5, "text": "Grab at least 5 rebounds", "sim_id": "s1"}
    peers = [line(pts=2, reb=1, fgm=1, fga=3) for _ in range(12)]
    got, pay = trust.settle_sim(p, [line(pts=12, reb=4, fgm=5, fga=7), line(pts=9, reb=3)], peers, {"focus": "finishing"}, "s1")
    reasons = {r["reason"]: r for r in got}
    assert reasons["ask"]["passed"] is True and reasons["ask"]["amount"] == trust.ASK_HIT and "You had 7 in 2 games" in reasons["ask"]["text"]
    assert reasons["form"]["amount"] > 0 and "practice" not in reasons and pay == trust.ASK_POINTS
    assert p["trust"] == 50 + sum(r["amount"] for r in got) and p["trust_last"]["trust"] == p["trust"]
    assert trust.public(p)["label"] and trust.public(p)["lean"] == 1
    p["team"] = "ALB"
    before = p["trust"]
    trust.settle_sim(p, [], None, None, "s2")
    assert 50 < p["trust"] < before, "a new team keeps only part of the old coach's trust"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("moments tests ok")
