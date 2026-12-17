"""Review findings 2, 9, 14, 15, 16 and 17: sliders, card growth, honest moments, injury identity, rival pick, fans."""
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters.feed import HtmlFeed  # noqa: E402
from cv.adapters.season import SeasonAdapter  # noqa: E402
from cv.export.teamdir import TeamDirectory  # noqa: E402
from cv.season import cards, fans, moments, postsim, training  # noqa: E402
from cv.store import rows  # noqa: E402
from cv.zengm import mapping  # noqa: E402
from cv.zengm.sim import line_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RULES = training.load_training(json.loads((ROOT / "game" / "training.json").read_text(encoding="utf-8")))
TEAMS = {"ALB": {"name": "Albany Tulips"}}


def line(**kw):
    base = {"min": 10, "pts": 4, "reb": 2, "ast": 1, "stl": 0, "blk": 0, "tov": 1, "pf": 1, "fgm": 2, "fga": 4,
            "tpm": 0, "tpa": 0, "ftm": 0, "fta": 0, "gs": 0, "win": True, "opp": "ALB", "day": 9, "grade": "C"}
    return dict(base, **kw)


def friend(**kw):
    base = {"id": "p1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep", "team": "WET",
            "age": 16, "game_log": [line() for _ in range(6)], "career": {"games": 8, "pts": 40},
            "workload": {"2026": {"gp": 6, "gs": 1}}, "ratings": {"FtShot": 50, "Passing": 50},
            "potentials": {"PotFtShot": 60, "PotPassing": 60}, "morale": 50, "fans": 0, "points": 0}
    return dict(base, **kw)


def option(oid, **effects):
    return {"id": oid, "label": oid, "result": "", "lesson": "", "effects": effects}


def open_deal(n, *options, pid="p1"):
    return {"key": f"s{n}:{pid}:cc_x{n}", "player_id": pid, "card_id": f"cc_x{n}", "sim_id": f"s{n}",
            "deadline_sim_no": n + 3, "status": "open", "safe": "a", "answer": None,
            "filled": {"title": "t", "body": "b", "options": list(options)}}


# 2: card sliders stay inside the range he has unlocked

def test_card_slider_stays_inside_his_unlocked_range():
    p = friend(sliders={"attack_rim": 1})
    cards.apply_effects(p, {"sliders": {"attack_rim": 1}})
    assert p["sliders"]["attack_rim"] == 1, "no tree node opened +2, so a card cannot either"
    p = friend(sliders={"attack_rim": 1}, slider_ranges={"attack_rim": {"lo": -1, "hi": 2}})
    cards.apply_effects(p, {"sliders": {"attack_rim": 1}})
    assert p["sliders"]["attack_rim"] == 2


def test_out_of_range_saved_slider_is_repaired():
    p = friend(sliders={"attack_rim": 2, "threes": -2, "physical": 1},
               slider_ranges={"threes": {"lo": -2, "hi": 1}})
    uni = {"players": {"p1": p}, "deals": {}, "calendar": {"season": 2026}}
    postsim.step_cards_settle(uni, {"sim_no_global": 4, "sim_id": "s4"}, {}, {}, {"cards": {}, "training": RULES})
    assert p["sliders"] == {"attack_rim": 1, "threes": -2, "physical": 1}


def test_zengm_uses_the_clamped_slider():
    assert mapping.sim_tendencies({"sliders": {"attack_rim": 2}})["rim"] == 1.3
    wide = {"sliders": {"attack_rim": 2}, "slider_ranges": {"attack_rim": {"lo": -1, "hi": 2}}}
    assert mapping.sim_tendencies(wide)["rim"] == 1.6


# 9: rating points from cards are capped per season and scale like training

def settle_one(p, n, season, *options, answer="a"):
    deal = open_deal(n, *options)
    deal["pending_answer"] = answer
    cards.settle([deal], {}, {"p1": p}, n, f"s{n}", season=season, rules=RULES)
    return deal


def test_card_rating_points_stop_at_the_season_cap():
    p = friend()
    for n in range(4):
        settle_one(p, n, 2026, option("a", ratings={"FtShot": 1}))
    assert p["ratings"]["FtShot"] == 53, "a young, low rated player gets 3 card points a season"
    assert p["morale"] == 51, "the capped point turns into a small mood lift"
    settle_one(p, 9, 2027, option("a", ratings={"FtShot": 1}))
    assert p["ratings"]["FtShot"] == 54, "a new season opens the cap again"


def test_older_and_better_players_get_less_from_cards():
    vet = friend(age=31, ratings={"FtShot": 85}, potentials={})
    settle_one(vet, 0, 2026, option("a", ratings={"FtShot": 1}))
    assert vet["ratings"]["FtShot"] == 86, "the first card point of a season always fits"
    deal = settle_one(vet, 1, 2026, option("a", ratings={"FtShot": 1}, morale=-1))
    assert vet["ratings"]["FtShot"] == 86 and vet["morale"] == 50
    assert deal["capped"] == {"FtShot": 1}
    settle_one(vet, 2, 2026, option("a", ratings={"FtShot": 1, "Passing": -1}))
    assert vet["ratings"].get("Passing") is None, "a capped trade does not charge its cost either"
    mid = friend(age=25, ratings={"FtShot": 75})
    for n in range(3):
        settle_one(mid, n, 2026, option("a", ratings={"FtShot": 1}))
    assert mid["ratings"]["FtShot"] == 76, "a 25 year old at 75 gets one card point a season"


def test_costs_still_apply_and_potential_follows_the_rating():
    p = friend(ratings={"FtShot": 60, "Passing": 50})
    settle_one(p, 1, 2026, option("a", ratings={"FtShot": 1, "Passing": -1}))
    assert p["ratings"] == {"FtShot": 61, "Passing": 49}
    assert p["potentials"]["PotFtShot"] == 61, "a card point past potential raises it, the same as training"


def test_site_is_told_the_gain_was_capped():
    p = friend(age=31, ratings={"FtShot": 85}, card_growth={"season": 2026, "used": 3.0, "n": 1})
    deal = settle_one(p, 1, 2026, option("a", points=2, ratings={"FtShot": 1}), option("b", points=3))
    shown = rows.deal_result(deal, None, deal["status"])["effects"]
    assert shown.get("ratings", {}).get("FtShot", 0) == 0 and shown["capped"] == {"FtShot": 1}
    assert shown["morale"] == 1 and shown["points"] == 2
    assert deal["filled"]["options"][1]["effects"] == {"points": 3}


def test_old_saves_without_a_season_or_rules_do_not_crash():
    p = friend()
    p.pop("age")
    deal = open_deal(1, option("a", ratings={"FtShot": 1}))
    deal["pending_answer"] = "a"
    cards.settle([deal], {}, {"p1": p}, 1, "s1")
    assert p["ratings"]["FtShot"] == 51


# 14: a card only claims what the engine can know

def test_a_few_seconds_on_the_floor_is_not_a_dnp():
    quick = line_of({"min": 0.4, "pts": 2, "fg": 1, "fga": 1})
    assert quick["min"] == 0 and quick["played"] is True
    assert line_of({"min": 0})["played"] is False
    found = [m["id"] for m in moments.detect(friend(), [dict(line(), **quick)], {}, {}, TEAMS)]
    assert "dnp" not in found


def test_a_short_start_is_not_mop_up():
    p = friend(workload={"2026": {"gp": 6, "gs": 0}})
    found = [m["id"] for m in moments.detect(p, [line(min=3, gs=1)], {}, {}, TEAMS)]
    assert "first_start" in found and "mop_up" not in found


def test_cards_do_not_claim_garbage_time_or_spending_history():
    data = json.loads((ROOT / "content" / "choice_cards.json").read_text(encoding="utf-8"))
    banned = ("garbage", "decided", "at the end", "very end", "last few minutes", "not spent", "never spent")
    for card in data["cards"]:
        if card["when"]["moment"] not in ("mop_up", "points_banked"):
            continue
        texts = [card["title"], card["body"]] + [o[k] for o in card["options"] for k in ("label", "result", "lesson")]
        for text in texts:
            assert not any(b in text.lower() for b in banned), (card["id"], text)
    assert "end" not in moments.CATALOG["mop_up"][1] and data["moments"]["mop_up"]["about"] == moments.CATALOG["mop_up"][1]


# 15: an injury is matched to the right character

class Source:
    rosters = {"7": {"team_name": "Wet Socks", "players": [{"fbpb_id": 41, "name": "Gravy Jones"}],
                     "unavailable": [["Gravy Jones", "Sprained ankle", "2", "6 games"]]}}


def test_injury_news_carries_who_where_and_which_team():
    feed = HtmlFeed.__new__(HtmlFeed)
    teams = TeamDirectory([{"id": "WET", "city": "Wet", "nickname": "Socks", "league": "prep"}])
    item = feed._news(Source, None, teams, "prep")[0]
    assert item["values"]["fid"] == "41" and item["values"]["league"] == "prep" and item["values"]["team_id"] == "WET"


def test_injury_moment_only_reaches_the_hurt_character():
    news = [{"kind": "injury", "values": {"name": "Gravy Jones", "injury": "Sprained ankle", "fid": "41",
                                          "league": "prep", "team_id": "WET"}}]
    hurt = friend(save={"league": "prep", "fid": 41})
    twin = friend(id="p2", team="DRY", save={"league": "college", "fid": 41})
    uni, sim = {}, {"sim_id": "s1", "news": news}
    assert postsim.moment_extra(uni, sim, hurt, {})["injury"] == "sprained ankle"
    assert postsim.moment_extra(uni, sim, twin, {})["hurt"] is False


def test_old_injury_news_without_ids_still_needs_the_same_team():
    news = [{"kind": "injury", "values": {"name": "Gravy Jones", "injury": "Sore back", "team": "Wet Socks"}}]
    uni = {"teams": {"WET": {"name": "Wet Socks"}, "DRY": {"name": "Dry Socks"}}}
    assert postsim.moment_extra(uni, {"sim_id": "s1", "news": news}, friend(), {})["hurt"] is True
    assert postsim.moment_extra(uni, {"sim_id": "s1", "news": news}, friend(team="DRY"), {})["hurt"] is False


# 16: the rival pick does not depend on dict order and is never a teammate

def fill(players):
    teams = {"WET": {"league": "prep", "name": "Wet Socks"}, "DRY": {"league": "prep", "name": "Dry Socks"}}
    uni = {"teams": teams, "players": players, "sim_no_global": 3}
    return SeasonAdapter._fill_values(SimpleNamespace(hub=SimpleNamespace(seed="cv")), players["p1"], uni)


def test_rival_pick_survives_a_save_with_sorted_keys():
    people = {pid: {"id": pid, "name": pid.upper(), "level": "prep", "status": "active", "team": "DRY"}
              for pid in ("p9", "p3", "p7", "p5", "p4")}
    people["p1"] = friend()
    reordered = dict(sorted(people.items(), key=lambda kv: kv[0], reverse=True))
    assert fill(people)["rival"] == fill(reordered)["rival"]


def test_rival_is_never_a_teammate():
    people = {"p1": friend(), "p2": {"id": "p2", "name": "Mate", "level": "prep", "status": "active", "team": "WET"}}
    assert fill(people)["rival"] == "the other guy"
    people["p3"] = {"id": "p3", "name": "Foe", "level": "prep", "status": "active", "team": "DRY"}
    assert fill(people)["rival"] == "Foe"


# 17: fans come from the deal's own options, and old deals keep their old safe option

def test_card_fans_read_the_options_he_was_shown():
    p = friend()
    deal = dict(open_deal(1, option("a", fans=0), option("b", fans=45)), status="answered", answer="b", resolved_sim_no=5)
    catalog = {"cc_x1": {"id": "cc_x1", "options": [option("a"), option("b", fans=60)]}}
    assert fans.card_fans({"deals": {deal["key"]: deal}}, p, {"sim_no_global": 5}, catalog) == 45


def test_legacy_deal_expires_into_its_declared_safe_option():
    old = json.loads(subprocess.run(["git", "show", "1ebfcde:content/choice_cards.json"], cwd=ROOT,
                                    capture_output=True, encoding="utf-8").stdout or "[]")
    old = old["cards"] if isinstance(old, dict) else old
    if not old:
        return
    for card in old:
        legacy = {"card_id": card["id"], "filled": {"options": card["options"]}}
        assert cards.safe_of(legacy, None) == card["safe_option"], card["id"]


def test_choice_cards_checker_opener_rule_applies_to_small_sets():
    import importlib.util
    spec = importlib.util.spec_from_file_location("choice_cards_check", ROOT / "content" / "choice_cards_check.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    base = json.loads((ROOT / "content" / "choice_cards.json").read_text(encoding="utf-8"))
    # Shard with 5 cards (10 non-empty lessons, 2 sharing "you look", plus 5 empty lessons)
    sample = json.loads(json.dumps(base["cards"][:5]))
    lessons = ["You look calmer now.", "You look steadier now.", "Alpha line.", "Beta line.", "Gamma line.",
               "Delta line.", "Epsilon line.", "Zeta line.", "Eta line.", "Theta line."]
    idx = 0
    for c in sample:
        for i, o in enumerate(c["options"]):
            if i < 2 and idx < len(lessons):
                o["lesson"] = lessons[idx]
                idx += 1
            else:
                o["lesson"] = ""
    mod.problems.clear()
    mod.check_set(dict(base, cards=sample), shard=True)
    opener_errs = [p for p in mod.problems if "start with 'you look'" in p]
    empty_errs = [p for p in mod.problems if "lesson is empty" in p or "lesson repeated" in p]
    assert opener_errs, f"expected 10-lesson opener failure, got {mod.problems}"
    assert not empty_errs, f"empty lessons should pass and skip uniqueness: {empty_errs}"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("card fixes ok")
