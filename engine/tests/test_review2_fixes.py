"""Review 2 findings 13 (same-name teammates' injuries) and 5 (season events from the world's box scores)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters.feed import HtmlFeed  # noqa: E402
from cv.export.teamdir import TeamDirectory  # noqa: E402
import json  # noqa: E402

from cv.season import cards, postsim, traits, training, trust  # noqa: E402
from cv.zengm import extras, source  # noqa: E402
from cv.zengm.sim import line_of  # noqa: E402

TEAMS = TeamDirectory([{"id": "WET", "city": "Wet", "nickname": "Socks", "league": "prep"},
                       {"id": "DRY", "city": "Dry", "nickname": "Socks", "league": "prep"}])


def stat(**kw):
    return dict({"min": 20, "pts": 4, "fg": 2, "fga": 5, "tp": 0, "tpa": 1, "ft": 0, "fta": 0, "orb": 0, "drb": 2,
                 "ast": 1, "stl": 0, "blk": 0, "tov": 1, "pf": 1, "pm": 0, "gs": 1}, **kw)


def world():
    players = {"41": {"uni": "p_a", "name": "Gravy Jones", "team": "WET", "ratings": {}},
               "42": {"uni": "p_b", "name": "Gravy Jones", "team": "WET", "ratings": {}},
               "43": {"uni": "p_c", "name": "Dee Fender", "team": "DRY", "ratings": {}}}
    sched = [{"gid": 1, "day": 1, "phase": "preseason", "home": "WET", "away": "DRY"},
             {"gid": 2, "day": 5, "phase": "regular", "home": "WET", "away": "DRY"},
             {"gid": 3, "day": 6, "phase": "regular", "home": "DRY", "away": "WET"},
             {"gid": 4, "day": 9, "phase": "playoffs", "home": "WET", "away": "DRY"}]
    big = stat(pts=12, drb=10, fg=5, fga=8)
    boxes = {}
    for g in sched:
        boxes[str(g["gid"])] = {"teams": [
            {"tid": "WET", "qtrs": [], "players": [{"sid": 41, "pos": "G", "line": line_of(big)},
                                                   {"sid": 42, "pos": "G", "line": line_of(stat(min=0.4, pts=2, fg=1))}]},
            {"tid": "DRY", "qtrs": [], "players": [{"sid": 43, "pos": "C", "line": line_of(stat(min=0, pts=0))}]}]}
    stats = {"41": {"gp": 2, "gs": 2, "min": 40, "pts": 24, "reb": 20, "team": "WET"},
             "43": {"gp": 0, "gs": 0, "min": 0, "pts": 0, "team": "DRY"}}
    return {"league": "prep", "season": 2026, "day": 9, "teams": [{"id": "WET", "ref": "1", "name": "Wet Socks"},
            {"id": "DRY", "ref": "2", "name": "Dry Socks"}], "schedule": sched, "results": {str(g["gid"]): {"home": 50, "away": 40}
            for g in sched}, "boxes": boxes, "stats": stats, "players": players, "injuries": {"41": {"type": "Sprained ankle", "games": 6}}}


def test_same_name_teammates_keep_their_own_injury():
    built = source.build(world())
    news = HtmlFeed.__new__(HtmlFeed)._news(type("S", (), {"rosters": built["rosters"]}), None, TEAMS, "prep")
    assert [n["values"]["fid"] for n in news] == ["41"], news
    hurt = {"id": "p1", "name": "Gravy Jones", "team": "WET", "save": {"league": "prep", "fid": 41}}
    twin = {"id": "p2", "name": "Gravy Jones", "team": "WET", "save": {"league": "prep", "fid": 42}}
    sim = {"sim_id": "s1", "news": news}
    assert postsim.moment_extra({}, sim, hurt, {})["injury"] == "sprained ankle"
    assert postsim.moment_extra({}, sim, twin, {})["hurt"] is False


def test_old_source_without_seats_never_guesses_between_twins():
    roster = {"team_name": "Wet Socks", "players": [{"fbpb_id": 41, "name": "Gravy Jones"}, {"fbpb_id": 42, "name": "Gravy Jones"}],
              "unavailable": [["Gravy Jones", "Sprained ankle", "2", "6 games"]]}
    news = HtmlFeed.__new__(HtmlFeed)._news(type("S", (), {"rosters": {"7": roster}}), None, TEAMS, "prep")
    assert news[0]["values"]["fid"] == "?", "ambiguous: nobody gets it rather than the wrong man"
    for fid in (41, 42):
        p = {"id": "p1", "name": "Gravy Jones", "team": "WET", "save": {"league": "prep", "fid": fid}}
        assert postsim.moment_extra({}, {"sim_id": "s1", "news": news}, p, {})["hurt"] is False
    roster["players"] = roster["players"][:1]
    news = HtmlFeed.__new__(HtmlFeed)._news(type("S", (), {"rosters": {"7": roster}}), None, TEAMS, "prep")
    assert news[0]["values"]["fid"] == "41", "a unique name still resolves"


def test_world_box_scores_give_season_events_and_playoff_lines():
    built = source.build(world())
    rows = {p["uni"]: p["totals"] for r in built["rosters"].values() for p in r["players"]}
    a = rows["p_a"]
    assert a["gp"] == 2 and a["dd"] == 2 and a["money"] == 2 and a["ev_gp"] == 2, "preseason box is skipped"
    assert a["post"]["gp"] == 1 and a["post"]["pts"] == 12 and a["post"]["dd"] == 1
    assert rows["p_b"]["ev_gp"] == 2 and rows["p_b"]["post"]["pts"] == 2, "a few seconds on the floor count"
    assert "ev_gp" not in rows["p_c"]
    p = {"id": "x", "level": "prep", "game_log": []}
    traits.settle(p, [], "s1", dict(a, team="WET"), playoffs=True)
    assert p["tally"]["dd"] == 3 and p["tally"]["pts"] == 36 and not p["trait_book"].get("est")


RULES = training.load_training(json.loads((Path(__file__).resolve().parents[2] / "game" / "training.json").read_text(encoding="utf-8")))


def card_points(age, rating, tries=6, season=2026, **kw):
    p = dict({"id": "p1", "age": age, "ratings": {"FtShot": rating}, "potentials": {}, "morale": 50}, **kw)
    for _ in range(tries):
        cards.apply_effects(p, cards.card_growth(p, {"ratings": {"FtShot": 1}}, season, RULES))
    return p["ratings"]["FtShot"] - rating, p


def test_every_player_not_maxed_gets_one_card_point_a_season_and_never_a_fourth():
    want = {25: {50: 3, 75: 1, 85: 1, 90: 1}, 31: {50: 1, 75: 1, 85: 1, 90: 1}, 34: {50: 1, 75: 1, 85: 1, 90: 1}}
    for age, row in want.items():
        for rating, n in row.items():
            assert card_points(age, rating)[0] == n, (age, rating)
    assert card_points(15, 20, tries=9)[0] == 3, "never a fourth"
    got, p = card_points(31, 85)
    assert p["card_growth"]["used"] <= cards.SEASON_GROWTH and p["card_growth"]["n"] == 1
    assert card_points(31, 85, season=2027, card_growth={"season": 2026, "used": 3.0, "n": 1})[0] == 1


def test_a_maxed_rating_costs_nothing_and_turns_into_mood():
    p = {"id": "p1", "age": 31, "ratings": {"FtShot": 125, "Passing": 60}, "potentials": {}, "morale": 50}
    fx = cards.card_growth(p, {"ratings": {"FtShot": 1}}, 2026, RULES)
    assert fx["capped"] == {"FtShot": 1} and fx["morale"] == 1 and not p["card_growth"]["used"]
    cards.apply_effects(p, cards.card_growth(p, {"ratings": {"Passing": 1}}, 2026, RULES))
    assert p["ratings"]["Passing"] == 61


def test_an_old_budget_without_a_count_is_not_a_first_point():
    got, _ = card_points(31, 85, card_growth={"season": 2026, "used": 2.0})
    assert got == 0
    got, _ = card_points(25, 50, tries=2, card_growth={"season": 2026, "used": 2.0})
    assert got == 1


def test_preview_says_before_the_pick_which_options_turn_into_mood():
    p = {"id": "p1", "age": 31, "ratings": {"FtShot": 85, "Passing": 40}, "potentials": {}, "morale": 50}
    view = cards.budget_view(p, 2026, RULES)
    assert view == {"season": 2026, "max": 3, "used": 0, "points": 0, "room": {"FtShot": True, "Passing": True}}, view
    cards.apply_effects(p, cards.card_growth(p, {"ratings": {"FtShot": 1}}, 2026, RULES))
    view = cards.budget_view(p, 2026, RULES)
    assert view["points"] == 1 and view["room"]["FtShot"] is False and view["room"]["Passing"] is False
    assert cards.budget_view(p, 2027, RULES)["room"]["FtShot"] is True, "a new season opens it again"
    assert cards.budget_view({}, None, None)["room"] == {}


def coach_friend(**kw):
    return dict({"id": "p1", "name": "Gravy Jones", "friend": True, "level": "prep", "pos": "PF", "team": "WET",
                 "game_log": [], "ratings": {}, "trust": 50, "trust_team": "WET"}, **kw)


def amounts(view):
    return [(r["reason"], r["amount"]) for r in view["last"]["rows"]]


def test_card_trust_shows_in_the_breakdown_with_its_real_change():
    p = coach_friend()
    trust.settle_sim(p, [], None, {"focus": "shooting"}, "s1")
    cards.apply_effects(p, {"trust": 2}, "s1", "cc_001", title="Media day")
    view = trust.public(p)
    assert view["trust"] == 52 and view["last"]["trust"] == 52 and amounts(view) == [("card", 2)]
    assert view["last"]["rows"][0]["text"] == "Choice card: Media day"
    p["trust"] = 99
    cards.apply_effects(p, {"trust": 5}, "s1", "cc_002")
    assert amounts(trust.public(p))[-1] == ("card", 1), "the clamped change, not the card's number"


def test_a_new_coach_shows_once_in_the_sim_it_followed():
    p = coach_friend()
    trust.settle_sim(p, [], None, {"focus": "shooting"}, "s1")
    p["trust"], p["team"] = 80, "ALB"
    preview = trust.public(p)
    assert amounts(preview)[-1] == ("new_team", -18) and preview["trust"] == 62 and p["trust"] == 80
    trust.sync_team(p)
    assert amounts(trust.public(p)) == amounts(preview), "the real change replaces the preview, it is not added"
    rows, _ = trust.settle_sim(p, [], None, {"focus": "shooting"}, "s2")
    assert "new_team" not in [r["reason"] for r in rows], "not shown again in the next sim"
    assert all(r["reason"] != "new_team" for r in trust.public(p)["last"]["rows"])


def test_summer_and_old_pending_rows_are_attributed():
    p = coach_friend()
    trust.settle_sim(p, [], None, {"focus": "shooting"}, "s1")
    trust.bump(p, 3, "summer", "Camp")
    assert amounts(trust.public(p))[-1] == ("summer", 3)
    old = coach_friend(trust=40, trust_pending=[{"reason": "new_team", "amount": -4, "text": "x"}])
    rows, _ = trust.settle_sim(old, [], None, {"focus": "shooting"}, "s2")
    assert rows[0]["reason"] == "new_team" and "trust_pending" not in old
    last = old["trust_last"]
    assert last["trust"] - last["from"] == sum(r["amount"] for r in last["rows"])


def gold(*ids, **kw):
    return dict({"level": "pro", "traits": {t: {"tier": 3, "n": i} for i, t in enumerate(ids)}}, **kw)


def test_stacked_golds_stop_at_a_quarter_over_the_biggest_single_gold():
    sp = traits.apply({"tend": {"three": 1.0}, "mods": {}}, gold("sniper", "money", "putback", "glass"))
    assert sp["mods"] == {"acc3": 0.026, "accMid": 0.005, "accRim": 0.005, "reb": 0.083}, sp["mods"]
    assert sp["tend"]["three"] == 1.09, "volume is not shooting, so Sniper keeps all of it"
    two = traits.apply({"tend": {}, "mods": {}}, gold("sniper", "money"))
    assert two["mods"]["acc3"] == 0.026, "two shooting Golds share 1.25 Golds of shooting, the first one keeps all of his"
    mixed = traits.apply({"tend": {}, "mods": {}}, gold("sniper", "money", level="pro", traits={"sniper": {"tier": 2}, "money": {"tier": 1}}))
    assert mixed["mods"]["acc3"] == 0.021, "a Silver and a Bronze make one Gold: nothing is cut"
    one = traits.apply({"tend": {}, "mods": {}}, gold("glass"))
    assert one["mods"]["reb"] == 0.066, "a single Gold is never cut"


def test_the_cap_covers_signature_nodes_that_push_the_same_thing():
    nodes = ["sig.logo-range", "big.glass-eater.04"]
    base = {"tend": {"three": 1.0}, "mods": {}}
    plain = extras.apply_nodes(json.loads(json.dumps(base)), nodes)
    sp = traits.apply(extras.apply_nodes(json.loads(json.dumps(base)), nodes), gold("sniper", "money", "glass"),
                      extras.node_push(nodes))
    assert sp["mods"]["acc3"] == plain["mods"]["acc3"], "the node alone is over the cap, so threes get nothing more"
    assert sp["tend"]["three"] == plain["tend"]["three"] == 1.25
    assert sp["mods"]["reb"] == plain["mods"]["reb"], "nodes are never cut"
    assert sp["mods"]["accMid"] == sp["mods"]["accRim"] == 0.005, "what nodes do not push only shares the shooting cap"
    clutch = traits.apply(extras.apply_nodes({"tend": {}, "mods": {}}, ["sig.clutch"]), gold("sniper"), extras.node_push(["sig.clutch"]))
    assert clutch["mods"]["acc3"] == round(0.01 + (traits.CAPS["mods"]["acc3"] - 0.01), 3) == 0.026, "fills up to the cap"


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print("FAIL", name, type(e).__name__, e)
    sys.exit(1 if failed else 0)
