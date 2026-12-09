import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import cards, tree, training

FOCUSES = {"shooting": {"id": "shooting", "ratings": ["3pShot", "JumpShot"], "per_sim": 0.35},
           "defense": {"id": "defense", "ratings": ["Stealing"], "per_sim": 0.5}}
SLIDERS = training.load_sliders({"styles": [
    {"id": "threes", "tendency_targets": {"3pUsage": [20, 35, 50, 65, 80]}, "growth_bias": {"3pShot": 0.2}}]})


def make_player(**extra):
    p = {"id": "p1", "level": "college", "age": 20, "pos": "SG", "friend": True,
         "ratings": {"3pShot": 50, "JumpShot": 50, "Stealing": 50},
         "potentials": {"Pot3pShot": 80, "PotJumpShot": 80, "PotStealing": 80}}
    p.update(extra)
    return p


def test_accumulator_and_carry_forward():
    p = make_player(week={"focus": "shooting"})
    for _ in range(3):
        training.apply_sim_training(p, FOCUSES, SLIDERS)
    assert p["ratings"]["3pShot"] == 51 and p["ratings"]["JumpShot"] == 51
    assert 0 <= p["accum"]["3pShot"] < 1
    p["week"] = {}
    before = dict(p["ratings"])
    for _ in range(6):
        training.apply_sim_training(p, FOCUSES, SLIDERS)
    assert p["last_focus"] == "shooting" and p["ratings"]["3pShot"] > before["3pShot"]
    p["week"] = {"focus": "defense"}
    training.apply_sim_training(p, FOCUSES, SLIDERS)
    p["week"] = {}
    assert training.resolve_focus(p) == "defense"
    assert training.resolve_focus(make_player()) is None


def test_slider_effects_and_modifiers():
    plain = make_player(week={"focus": "shooting"})
    boosted = make_player(week={"focus": "shooting"}, sliders={"threes": 1}, training_bonus={"shooting": 0.5})
    for _ in range(10):
        training.apply_sim_training(plain, FOCUSES, SLIDERS)
        training.apply_sim_training(boosted, FOCUSES, SLIDERS)
    assert boosted["ratings"]["3pShot"] > plain["ratings"]["3pShot"]
    assert boosted["tendencies"]["3pUsage"] == 65
    capped = make_player(week={"focus": "shooting"}, sliders={"threes": 2})
    assert training.slider_value(capped, "threes") == 1
    capped["slider_reach"] = {"threes": 2}
    assert training.slider_value(capped, "threes") == 2
    young = make_player(age=15, level="prep", week={"focus": "defense"})
    old = make_player(age=34, level="pro", week={"focus": "defense"})
    for _ in range(8):
        training.apply_sim_training(young, FOCUSES, SLIDERS)
        training.apply_sim_training(old, FOCUSES, SLIDERS)
    assert young["ratings"]["Stealing"] > old["ratings"]["Stealing"]
    ceil = make_player(week={"focus": "defense"})
    ceil["ratings"]["Stealing"] = 80
    for _ in range(4):
        training.apply_sim_training(ceil, FOCUSES, SLIDERS)
    assert ceil["ratings"]["Stealing"] <= 81


TREE = tree.index_tree({"nodes": [
    {"id": "a", "level": "college", "cost": 4, "effects": {"ratings": {"3pShot": 2}, "potentials": {"Pot3pShot": 3},
     "slider_range": {"threes": 1}, "training_bonus": {"shooting": 0.1}, "points_per_sim": 1}},
    {"id": "b", "level": "college", "cost": 6, "effects": {"tendencies": {"3pUsage": 5}}},
    {"id": "c", "level": "prep", "cost": 2, "effects": {"ratings": {"JumpShot": 1}}}],
    "respec_cost": {"college": 40, "pro": 80}, "prestige": {"per_points_spent": 0.05, "max": 6}})


def test_tree_apply_respec_prestige():
    p = make_player(nodes=["a", "b", "c"])
    assert tree.apply_pending(p, TREE) == ["a", "b", "c"]
    assert tree.apply_pending(p, TREE) == []
    assert p["ratings"]["3pShot"] == 52 and p["potentials"]["Pot3pShot"] == 83
    assert p["slider_reach"]["threes"] == 2 and p["points_per_sim"] == 1
    assert tree.points_spent(p, TREE, "college") == 10
    gain = tree.prestige_gain(p, TREE, "college")
    assert abs(gain - 0.5) < 1e-9
    result = tree.respec(p, TREE, "college")
    assert result["refund"] == 10 and result["fee"] == 40 and result["net"] == -30
    assert p["ratings"]["3pShot"] == 50 and p["nodes"] == ["c"] and p["points_per_sim"] == 0


CARDS = [{"id": f"c{i}", "level": ["college"], "path": None, "when": {"min_sims_in_season": 0, "role": "any", "context": None},
          "title": "t", "body": "b", "safe_option": "a",
          "options": [{"id": "a", "label": "A", "result": "r", "effects": {"points": 2, "ratings": {"Stealing": 1}}},
                      {"id": "b", "label": "B", "result": "r", "effects": {"sliders": {"threes": 1}, "morale": 5}}]}
         for i in range(4)] + [
    {"id": "pro-only", "level": ["pro"], "path": None, "when": {}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]},
    {"id": "late", "level": ["college"], "path": None, "when": {"min_sims_in_season": 5}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]},
    {"id": "shooter", "level": ["college"], "path": "shooter", "when": {}, "title": "", "body": "", "safe_option": "a", "options": [{"id": "a", "effects": {}}]}]


def test_cards_deal_no_repeat_safe_option():
    p = make_player()
    dealt = []
    for n in range(1, 61):
        deal = cards.deal_card(CARDS, p, f"s{n}", n, {"sims_in_season": 2})
        if deal:
            dealt.append(deal)
    assert 12 <= len(dealt) <= 30
    ids = [d["card_id"] for d in dealt]
    assert set(ids) == {"c0", "c1", "c2", "c3"}
    for i in range(0, len(ids) - 3, 4):
        assert len(set(ids[i:i + 4])) == 4, ids
    again = make_player()
    assert [d["card_id"] for d in (cards.deal_card(CARDS, again, f"s{n}", n, {"sims_in_season": 2}) for n in range(1, 61)) if d] == ids
    shooter = make_player(path="shooter")
    seen = [cards.deal_card(CARDS, shooter, f"q{n}", n, {"sims_in_season": 9}) for n in range(40)]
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
