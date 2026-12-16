"""Follow-ups after the review fixes: applied card effects, slider repair on load, coach asks with no games ahead,
injuries inside one sim."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards, moments, postsim, training  # noqa: E402
from cv.store import rows  # noqa: E402
from cv.zengm import world as wd  # noqa: E402
from cv.zengm.game import ZenGMGame  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RULES = training.load_training(json.loads((ROOT / "game" / "training.json").read_text(encoding="utf-8")))


def friend(**kw):
    base = {"id": "p1", "db_id": "d1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep",
            "team": "WET", "age": 16, "ratings": {"FtShot": 50, "Passing": 50},
            "potentials": {"PotFtShot": 60, "PotPassing": 60}, "morale": 50, "fans": 0, "points": 0}
    return dict(base, **kw)


def option(oid, **effects):
    return {"id": oid, "label": oid, "result": "r", "lesson": "", "effects": effects}


def answered(p, n, season, *options, answer="a"):
    deal = {"key": f"s{n}:p1:cc_x{n}", "player_id": "p1", "card_id": f"cc_x{n}", "sim_id": f"s{n}",
            "deadline_sim_no": n + 3, "status": "open", "safe": "a", "answer": None, "pending_answer": answer,
            "filled": {"title": "t", "body": "b", "options": [dict(o) for o in options]}}
    cards.settle([deal], {}, {"p1": p}, n, f"s{n}", season=season, rules=RULES)
    return deal


# 5: the card result tells what really changed

def test_deal_result_reports_the_capped_effects_and_keeps_the_card_he_saw():
    vet = friend(age=31, ratings={"FtShot": 85}, card_growth={"season": 2026, "used": 3.0, "n": 1})
    deal = answered(vet, 1, 2026, option("a", points=2, ratings={"FtShot": 1}), option("b", points=3))
    out = rows.deal_result(deal, None, deal["status"])["effects"]
    assert out.get("ratings", {}).get("FtShot", 0) == 0 and out["capped"] == {"FtShot": 1} and out["morale"] == 1
    assert out["points"] == 2
    assert deal["filled"]["options"][0]["effects"] == {"points": 2, "ratings": {"FtShot": 1}}, "the shown card stays as shown"


def test_deal_result_leaves_out_a_slider_step_the_range_stopped():
    p = friend(sliders={"attack_rim": 1})
    deal = answered(p, 1, 2026, option("a", sliders={"attack_rim": 1, "threes": 1}, morale=2))
    out = rows.deal_result(deal, None, deal["status"])["effects"]
    assert p["sliders"] == {"attack_rim": 1, "threes": 1}
    assert out["sliders"] == {"threes": 1} and out["morale"] == 2


def test_old_answered_deal_without_applied_effects_reads_the_shown_option():
    old = {"answer": "a", "status": "answered", "filled": {"options": [option("a", points=4)]}}
    assert rows.deal_result(old, None, "answered")["effects"] == {"points": 4}
    assert rows.deal_result({"answer": "a"}, {"options": [option("a", fans=3)]}, "expired")["effects"] == {"fans": 3}


# 4: a saved slider outside his unlocked range is repaired when the row loads

def row(**kw):
    base = {"id": "d1", "first_name": "Gravy", "last_name": "Jones", "position": "PG", "points": 0, "nodes": []}
    return dict(base, **kw)


def test_load_clamps_saved_sliders_to_the_ranges_on_his_row():
    p = friend(sliders={})
    wide = {"attack_rim": {"lo": -1, "hi": 2}, "threes": {"lo": -1, "hi": 1}}
    rows.sync_from_row(p, row(sliders={"threes": 2, "attack_rim": 1}, slider_ranges=wide), {"sliders": {"attack_rim": 2}})
    assert p["sliders"] == {"threes": 1, "attack_rim": 2}, "a node bought this week counts before the engine applies it"


def test_load_without_ranges_on_the_row_keeps_the_saved_sliders():
    p = friend(sliders={})
    rows.sync_from_row(p, row(sliders={"threes": 2}), None)
    assert p["sliders"] == {"threes": 2}
    rows.sync_from_row(p, row(sliders={"threes": 2}, slider_ranges=None), {})
    assert p["sliders"] == {"threes": 2}


# 6: no game ask when his team has no games in the next sim

def asked(sim, uni_extra=None, team="WET", level="prep"):
    p = friend(team=team, level=level, pos="PG", game_log=[dict(min=30, pts=12, reb=4, ast=6, day=d) for d in range(8)],
               games_per_sim=[3, 3], career={"games": 8, "pts": 96}, challenge_offers=[])
    uni = dict({"players": {"p1": p}, "teams": {}, "calendar": {"season": 2026}, "deals": {}}, **(uni_extra or {}))
    sim = dict({"sim_id": "s9", "next_sim_id": "s10", "sim_no_global": 9, "games": [], "news": []}, **sim)
    content = {"challenges": {t: {"id": t, "tier": t} for t in ("easy", "medium", "hard")}, "cards": {},
               "training": {"focuses": FOCUSES}}
    postsim.step_deal_next(uni, sim, {}, {}, content)
    return postsim.games_ahead(uni, sim, p), p["ask"]


FOCUSES = {f: {"name": f, "ratings": ["Passing"]} for f in ("handles", "passing", "shooting", "finishing")}


def rec(**leagues):
    return {"rec": {"s9": {"after": {"phase": "playoffs", "leagues": {k: {"phase": v, "day": 0} for k, v in leagues.items()}}}}}


def test_offseason_ahead_means_no_game_ask():
    ahead, ask = asked({"league_phases": {"prep": "playoffs"}, "champion": {"prep": "WET"}},
                       rec(prep="offseason", pro="playoffs"))
    assert ahead == 0 and ask["kind"] == "practice"


def test_a_team_out_of_the_playoffs_gets_no_game_ask():
    other = {"home": "AAA", "away": "BBB", "phase": "playoffs", "league": "prep", "day": 40}
    ahead, ask = asked({"league_phases": {"prep": "playoffs"}, "games": [other]}, rec(prep="playoffs"))
    assert ahead == 0 and ask["kind"] == "practice"
    mine = dict(other, away="WET")
    assert asked({"league_phases": {"prep": "playoffs"}, "games": [mine]}, rec(prep="playoffs"))[0] == 3


def test_regular_season_ahead_keeps_the_usual_count_and_old_saves_load():
    assert asked({"league_phases": {"prep": "regular"}}, rec(prep="regular"))[0] == 3
    assert asked({})[0] == 3, "no plan saved (an old universe): the usual guess"
    assert asked({"contexts": ["offseason"]})[0] == 0


# 7: an injury that starts and heals inside one sim still reads as an injury, not a benching

def side(tid, players):
    stat = lambda mins: {"min": mins, "pts": 2 if mins else 0}
    return {"id": tid, "pts": 50, "qtrs": [10, 10, 10, 20],
            "players": [dict({"id": sid, "name": f"P{sid}", "stat": stat(mins)}, **({"injured": True} if hurt else {}))
                        for sid, mins, hurt in players]}


def filed_lines(world, gid, day, home, away):
    g = {"gid": gid, "day": day, "home": "T0", "away": "T1", "phase": "regular"}
    ZenGMGame.__new__(ZenGMGame).file_game(world, g, {"teams": [side("T0", home), side("T1", away)], "overtimes": 0})
    return {p["sid"]: p["line"] for s in world["boxes"][str(gid)]["teams"] for p in s["players"]}


def test_box_lines_say_who_was_hurt_and_which_games_he_missed():
    world = wd.new_season("prep", 2026, [{"id": "T0", "name": "T0"}, {"id": "T1", "name": "T1"}], {"preseason": 14, "regular": 60})
    world["players"].update({"1": {"team": "T0", "pos": "G"}, "2": {"team": "T0", "pos": "F"}, "3": {"team": "T1", "pos": "C"}})
    world.update(injuries={"2": {"type": "Sore back", "games": 1, "gid": 0}}, highlights=[])
    first = filed_lines(world, 1, 15, [(1, 20, True), (2, 0, False)], [(3, 30, False)])
    assert first[1]["injury"] == world["injuries"]["1"]["type"], "hurt in this game"
    assert first[2]["injury"] == "Sore back" and first[2]["min"] == 0, "out with an old injury"
    assert "injury" not in first[3] and "2" not in world["injuries"], "the back healed after this game"
    still_out = "1" in world["injuries"]
    second = filed_lines(world, 2, 16, [(1, 0, False), (2, 25, False)], [(3, 30, False)])
    assert still_out and second[1]["injury"] == first[1]["injury"], "the game after he got hurt he sits, hurt"
    assert "injury" not in second[2], "back and healthy"


def test_a_hurt_line_keeps_the_coach_sat_you_cards_away():
    hurt_line = {"min": 0, "pts": 0, "day": 15, "team": "WET", "injury": "Sprained ankle"}
    p = friend(save={"league": "prep", "fid": 41}, game_log=[{"min": 30, "pts": 10}] * 6)
    sim = {"sim_id": "s1", "news": [], "boxes": {"p1": [hurt_line, dict(hurt_line, day=16, injury=None)]}}
    extra = postsim.moment_extra({}, sim, p, {})
    assert extra["hurt"] is True and extra["injury"] == "sprained ankle"
    found = {m["id"] for m in moments.detect(p, sim["boxes"]["p1"], {}, sim, {}, extra)}
    assert "dnp" not in found and "minutes_down" not in found and "injured" in found
    assert postsim.moment_extra({}, sim, p, {})["injury"] is None, "the same injury is not news twice"
    healthy = {"sim_id": "s2", "news": [], "boxes": {"p1": [dict(hurt_line, injury=None)]}}
    assert postsim.moment_extra({}, healthy, p, {})["hurt"] is False


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
