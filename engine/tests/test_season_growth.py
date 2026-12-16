import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards, tree, training

RULES = training.load_training({
    "focuses": [{"id": "shooting", "ratings": ["3pShot", "JumpShot"], "per_sim": 0.35},
                {"id": "defense", "ratings": ["Stealing"], "per_sim": 0.5}],
    "level_mult": {"prep": 1.2, "college": 1.1, "pro": 1.0},
    "age_mult": [{"max_age": 27, "mult": 1.0}, {"max_age": 33, "mult": 0.5}, {"max_age": 99, "mult": 0.3}],
    "rating_mult": [{"below": 60, "mult": 1.0}, {"below": 80, "mult": 0.6}, {"below": 999, "mult": 0.2}],
    "bonus_cap": 0.5, "unset_mult": 1.0})
SLIDERS = training.load_sliders({"drift_floor": 25, "sliders": [
    {"id": "threes", "plus": {"tendencies": {"3pUsage": 6}, "growth": {"3pShot": 0.2}, "drift": {"InsideScoring": -0.2}},
     "minus": {"tendencies": {"3pUsage": -6}, "growth": {"InsideScoring": 0.2}, "drift": {"3pShot": -0.2}}}]})


def make_player(**extra):
    p = {"id": "p1", "level": "college", "age": 20, "pos": "SG", "friend": True,
         "ratings": {"3pShot": 50, "JumpShot": 50, "Stealing": 50, "InsideScoring": 50},
         "potentials": {"Pot3pShot": 80, "PotJumpShot": 80, "PotStealing": 80, "PotInside": 80},
         "base_tendencies": {"3pUsage": 30}}
    p.update(extra)
    return p


def test_accumulator_and_carry_forward_at_full_rate():
    p = make_player(week={"focus": "shooting"})
    for _ in range(3):
        training.apply_sim_training(p, RULES, SLIDERS)
    assert p["ratings"]["3pShot"] == 51 and p["ratings"]["JumpShot"] == 51 and p["focus_confirmed"]
    assert 0 <= p["accum"]["3pShot"] < 1
    twin = make_player(week={})
    twin["last_focus"] = "shooting"
    confirmed = make_player(week={"focus": "shooting"})
    for _ in range(6):
        training.apply_sim_training(twin, RULES, SLIDERS)
        training.apply_sim_training(confirmed, RULES, SLIDERS)
    assert not twin["focus_confirmed"] and twin["ratings"] == confirmed["ratings"], "carry-over is full rate"
    p["week"] = {"focus": "defense"}
    training.apply_sim_training(p, RULES, SLIDERS)
    p["week"] = {}
    assert training.resolve_focus(p) == "defense"
    assert training.resolve_focus(make_player()) is None


def test_slider_effects_modifiers_and_potential_raise():
    plain = make_player(week={"focus": "shooting"})
    boosted = make_player(week={"focus": "shooting"}, sliders={"threes": 1}, training_bonus={"all": 0.4, "shooting": 0.4})
    for _ in range(10):
        training.apply_sim_training(plain, RULES, SLIDERS)
        training.apply_sim_training(boosted, RULES, SLIDERS)
    assert boosted["ratings"]["3pShot"] > plain["ratings"]["3pShot"]
    assert boosted["tendencies"]["3pUsage"] == 36 and boosted["ratings"]["InsideScoring"] < 50
    capped = make_player(week={"focus": "shooting"}, sliders={"threes": 2})
    assert training.slider_value(capped, "threes") == 1
    capped["slider_ranges"] = {"threes": {"lo": -1, "hi": 2}}
    assert training.slider_value(capped, "threes") == 2
    capped["sliders"]["threes"] = -2
    assert training.slider_value(capped, "threes") == -1, "a +1 node opens +2 only"
    young = make_player(age=15, level="prep", week={"focus": "defense"})
    old = make_player(age=34, level="pro", week={"focus": "defense"})
    for _ in range(8):
        training.apply_sim_training(young, RULES, SLIDERS)
        training.apply_sim_training(old, RULES, SLIDERS)
    assert young["ratings"]["Stealing"] > old["ratings"]["Stealing"]
    ceil = make_player(week={"focus": "defense"})
    ceil["ratings"]["Stealing"] = ceil["potentials"]["PotStealing"] = 80
    for _ in range(40):
        training.apply_sim_training(ceil, RULES, SLIDERS)
    assert ceil["potentials"]["PotStealing"] == ceil["ratings"]["Stealing"] > 80
    floor = make_player(sliders={"threes": 1}, ratings={"3pShot": 50, "InsideScoring": 26})
    for _ in range(40):
        training.apply_sim_training(floor, RULES, SLIDERS)
    assert floor["ratings"]["InsideScoring"] >= 25


TREE = tree.index_tree({"nodes": [
    {"id": "a", "level": "college", "cost": 4, "effects": {"ratings": {"3pShot": 2}, "potentials": {"Pot3pShot": 3},
     "slider_range": {"threes": 1}, "training_bonus": {"shooting": 0.1}, "points_per_sim": 1, "aging": 0.1}},
    {"id": "b", "level": "college", "cost": 6, "effects": {"tendencies": {"3pUsage": 5}}},
    {"id": "n", "level": "college", "cost": 6, "effects": {"slider_range": {"threes": -1}}},
    {"id": "c", "level": "prep", "path": "core", "cost": 2, "effects": {"ratings": {"JumpShot": 1}}},
    {"id": "pp", "level": "prep", "path": "shooter", "cost": 3, "effects": {"ratings": {"FtShot": 1}}},
    {"id": "ps", "level": "prep", "path": "core", "kind": "specialty", "cost": 1, "effects": {}},
    {"id": "big", "level": "pro", "cost": 2, "effects": {"potentials": {"Pot3pShot": 20}}}],
    "respec_cost": {"college": 40, "pro": 80}, "prestige": {"per_points_spent": 0.05, "max": 40},
    "potential_soft_cap": {"above": 100, "keep": 0.35}, "aging_cap": 0.5})


def test_tree_apply_respec_prestige_soft_cap():
    p = make_player(nodes=["a", "b", "c"])
    assert tree.apply_pending(p, TREE) == ["a", "b", "c"]
    assert tree.apply_pending(p, TREE) == []
    assert p["ratings"]["3pShot"] == 52 and p["potentials"]["Pot3pShot"] == 83
    assert p["slider_ranges"]["threes"] == {"lo": -1, "hi": 2}
    assert p["points_per_sim"] == 1 and p["aging"] == 0.1 and p["base_tendencies"]["3pUsage"] == 35
    p["nodes"].append("n")
    tree.apply_pending(p, TREE)
    assert p["slider_ranges"]["threes"] == {"lo": -2, "hi": 2}
    assert tree.points_spent(p, TREE, "college") == 16
    p["nodes"].remove("n")
    tree.apply_pending(p, TREE)
    assert p["slider_ranges"]["threes"]["lo"] == -1
    assert tree.prestige_gain(p, TREE, "college") == 1
    p["nodes"] += ["pp", "ps"]
    tree.apply_pending(p, TREE)
    result = tree.respec(p, TREE, "college")
    assert sorted(result["removed"]) == ["a", "b", "pp", "ps"], "every level's path picks go, like cv2_respec"
    assert result["refund"] == 14 and result["fee"] == 40 and result["net"] == -26
    assert p["ratings"]["3pShot"] == 50 and p["nodes"] == ["c"] and p["points_per_sim"] == 0
    assert p.get("prestige") == 1, "prestige already paid stays paid"
    p["ratings"]["3pShot"] = 99
    p["potentials"]["Pot3pShot"] = 95
    p["nodes"].append("big")
    tree.apply_pending(p, TREE)
    assert p["potentials"]["Pot3pShot"] == 95 + 5 + round(15 * 0.35), p["potentials"]
    high = make_player(nodes=["c"], ratings={"JumpShot": 80}, potentials={"PotJumpShot": 80})
    high["ratings"]["JumpShot"] = 80
    tree.apply_pending(high, TREE)
    assert high["potentials"]["PotJumpShot"] == 81, "potential rises to meet a rating that passes it"


CARDS = [{"id": f"c{i}", "level": ["college"], "path": None, "when": {"moment": "bench"},
          "title": "t", "body": "b", "safe_option": "a",
          "options": [{"id": "a", "label": "A", "result": "r", "effects": {"points": 2, "ratings": {"Stealing": 1}}},
                      {"id": "b", "label": "B", "result": "r", "effects": {"sliders": {"threes": 1}, "morale": 5}}]}
         for i in range(4)] + [
    {"id": "pro-only", "level": ["pro"], "path": None, "when": {"moment": "bench"}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]},
    {"id": "other", "level": ["college"], "path": None, "when": {"moment": "dnp"}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]},
    {"id": "shooter", "level": ["college"], "path": "shooter", "when": {"moment": "career_high"}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]}]
BENCH = [{"id": "bench", "weight": 1, "facts": {}}]


def test_cards_deal_no_repeat_safe_option():
    p = make_player()
    dealt = [cards.deal_card(CARDS, p, f"s{n}", n, BENCH) for n in range(1, 41)]
    assert all(dealt), "one card every sim while a moment has a card for him"
    ids = [d["card_id"] for d in dealt]
    assert set(ids) == {"c0", "c1", "c2", "c3"}
    for i in range(0, len(ids) - 3, 4):
        assert len(set(ids[i:i + 4])) == 4, ids
    again = make_player()
    assert [cards.deal_card(CARDS, again, f"s{n}", n, BENCH)["card_id"] for n in range(1, 41)] == ids
    assert cards.deal_card(CARDS, make_player(), "s1", 1, []) is None
    shooter = make_player(path="shooter")
    high = BENCH + [{"id": "career_high", "weight": 10, "facts": {}}]
    seen = [cards.deal_card(CARDS, shooter, f"q{n}", n, high) for n in range(5)]
    assert "shooter" in {d["card_id"] for d in seen if d}


def test_cards_resolve_and_expire():
    p = make_player(sliders={})
    by_id = {c["id"]: c for c in CARDS}
    answered = {"key": "k1", "card_id": "c0", "player_id": "p1", "status": "open", "deadline_sim_no": 8, "pending_answer": "b"}
    ignored = {"key": "k2", "card_id": "c1", "player_id": "p1", "status": "open", "deadline_sim_no": 8}
    waiting = {"key": "k3", "card_id": "c2", "player_id": "p1", "status": "open", "deadline_sim_no": 12}
    done = cards.settle([answered, ignored, waiting], by_id, {"p1": p}, 9, "s9")
    assert [d["key"] for d in done] == ["k1", "k2"]
    assert answered["status"] == "answered" and p["sliders"]["threes"] == 1 and p["morale"] == 55
    assert ignored["status"] == "expired" and ignored["answer"] == "a" and p["ratings"]["Stealing"] == 51
    assert ignored["points_entries"][0]["amount"] == 2
    assert waiting["status"] == "open"
    assert cards.settle([answered, ignored], by_id, {"p1": p}, 10, "s10") == []


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
