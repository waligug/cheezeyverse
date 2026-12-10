import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_season_offseason as off  # noqa: E402
from cv.adapters import friends as fr  # noqa: E402
from cv.season import height  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.store import rows  # noqa: E402

PER_INCH = {"Blocking": 0.8, "Quickness": -0.7}
STAGES = [("prep", 2), ("prep", 3), ("prep", 4), ("college", 2)]


def friend(pid="p_grow", start=70, target=80, growth="normal", level="prep", year=1):
    return {"id": pid, "friend": True, "status": "active", "level": level, "class_year": year, "height": start,
            "height_start": start, "height_target": target, "growth": growth,
            "ratings": {"Blocking": 40, "Quickness": 60}, "potentials": {"PotBlocking": 40}}


def run_stages(p, stages=STAGES, per_inch=None):
    heights = []
    for season, (level, year) in enumerate(stages, start=1):
        p["level"], p["class_year"] = level, year
        height.grow(p, season, per_inch)
        heights.append(p["height"])
    return heights


def test_every_growth_type_lands_on_its_final():
    for growth, (lo, hi) in height.OFFSETS.items():
        seen = set()
        for n in range(60):
            p = friend(pid=f"p_{growth}{n}", growth=growth)
            heights = run_stages(p)
            plan = p["height_plan"]
            assert lo <= plan["offset"] <= hi and plan["final"] == 80 + plan["offset"]
            assert heights[-1] == plan["final"], (growth, heights, plan)
            assert heights == sorted(heights) and heights[0] >= 70
            seen.add(plan["offset"])
        assert seen == set(range(lo, hi + 1)), (growth, seen)


def test_shares_round_to_an_exact_landing():
    for gap in range(0, 15):
        plan = {"start": 70, "final": 70 + gap, "from": 0, "done": []}
        heights = [height.stage_height(plan, s) for s in range(4)]
        assert heights[-1] == 70 + gap and heights == sorted(heights)
    plan = {"start": 70, "final": 80, "from": 0}
    assert [height.stage_height(plan, s) for s in range(4)] == [74, 77, 79, 80]


def test_offset_is_rolled_once_from_the_player_id():
    a, b = friend(pid="p_same", growth="unknown"), friend(pid="p_same", growth="unknown")
    run_stages(a)
    run_stages(b)
    assert a["height_plan"]["offset"] == b["height_plan"]["offset"] == height.roll_offset("p_same", "unknown")
    p = friend(pid="p_keep", year=2)
    height.grow(p, 1)
    kept = dict(p["height_plan"])
    p["growth"], p["height_target"], p["class_year"] = "giants", 88, 3
    height.grow(p, 2)
    assert (p["height_plan"]["offset"], p["height_plan"]["final"]) == (kept["offset"], kept["final"])


def test_same_stage_twice_grows_once():
    p = friend(start=70, target=80)
    p["class_year"] = 2
    first = height.grow(p, 1)
    again = height.grow(p, 1)
    assert first > 0 and again == 0 and p["height_plan"]["done"] == [0]


def test_late_joiner_gets_only_the_remaining_steps():
    p = friend(start=74, target=84, growth="normal", year=3)
    heights = run_stages(p, STAGES[2:])
    plan = p["height_plan"]
    gap = plan["final"] - 74
    assert plan["from"] == 2 and plan["done"] == [2, 3]
    assert heights == [74 + (gap * 15 + 50) // 100, 74 + (gap * 30 + 50) // 100]
    moved = friend(pid="p_moved", start=78, target=82, level="college", year=1)
    moved["moved_season"] = 1
    assert height.grow(moved, 1) == 0 and moved["height_plan"]["from"] == 3
    moved["class_year"] = 2
    height.grow(moved, 2)
    assert moved["height"] == 78 + (max(0, moved["height_plan"]["final"] - 78) * 15 + 50) // 100
    pro = friend(pid="p_pro", start=78, target=82, level="pro", year=3)
    assert height.grow(pro, 1) == 0 and pro["height_plan"]["from"] == 4 and pro["height"] == 78


def test_never_shrinks_and_clamps():
    tall = friend(pid="p_tall", start=86, target=88, growth="giants")
    run_stages(tall)
    assert tall["height_plan"]["final"] <= 90 and tall["height"] == tall["height_plan"]["final"]
    short = friend(pid="p_short", start=70, target=70, growth="short")
    short["height"] = 73
    run_stages(short)
    assert short["height"] == 73
    plain = friend(pid="p_none", start=70, target=None)
    assert run_stages(plain) == [70, 70, 70, 70] and "height_plan" not in plain


def test_growth_nudges_ratings_like_the_creator():
    p = friend(pid="p_nudge", start=70, target=80, growth="giants")
    run_stages(p, per_inch=PER_INCH)
    inches = p["height"] - 70
    assert inches > 0 and abs(p["ratings"]["Blocking"] - (40 + 0.8 * inches)) < 1
    assert abs(p["ratings"]["Quickness"] - (60 - 0.7 * inches)) < 1
    assert p["potentials"]["PotBlocking"] >= p["ratings"]["Blocking"]


def test_offseason_grows_once_and_the_save_gets_the_height():
    uni, _ = off.build_universe()
    cfg = prog.ProgressionConfig(seed="t", height_per_inch=PER_INCH)
    young = next(p for p in uni["players"].values() if not p["friend"] and p["level"] == "prep" and p["class_year"] == 1)
    young.update(friend=True, name="Grower", height=70, height_start=70, height_target=80, growth="normal")
    young["save"] = {"league": "prep", "team": young["team"], "slot": {}, "fid": 9, "name": "Grower", "dob": "1/1/2010",
                     "synced": {"ratings": dict(young["ratings"]), "potentials": dict(young["potentials"]),
                                "tendencies": dict(young.get("tendencies", {}))}}
    off.play_season(uni)
    prog.prepare_offers(uni, cfg, lambda s: None)
    result = prog.run_offseason(uni, cfg, lambda s: None)
    grown = uni["players"][young["id"]]
    assert grown["height"] == height.stage_height(grown["height_plan"], 0) > 70
    assert grown["ratings"]["Blocking"] >= young["ratings"]["Blocking"]
    assert result["journal"]["growth"]["result"]["grew"] == {young["id"]: grown["height"] - 70}
    again = prog.run_offseason(uni, cfg, lambda s: None)
    assert again.get("skipped") and uni["players"][young["id"]]["height"] == grown["height"]
    uni["slots"] = {}
    changes = fr.changes_for(uni, "prep")
    mine = [c for c in changes if c.payload["pid"] == young["id"]]
    assert len(mine) == 1 and mine[0].kind == "sync" and mine[0].payload["height"] == grown["height"]
    fr.finish_change(uni, "sync", mine[0].payload)
    assert grown["save"]["synced"]["height"] == grown["height"]
    assert not [c for c in fr.changes_for(uni, "prep") if c.payload["pid"] == young["id"]]
    assert rows.player_update(grown)["height_in"] == grown["height"]


def test_second_archetype_backs_up_the_default_focus():
    assert rows.default_focus("unicorn", "C", "sniper") == "shooting"
    assert rows.default_focus("lockdown", "C", "sniper") == "perimeter_d"
    assert rows.default_focus("unicorn", "C", None) == "post_d"
    row = {"id": "12345678-0000", "first_name": "A", "last_name": "B", "position": "PG", "height_in": 70, "weight": 180,
           "jersey": 3, "ratings": {}, "archetype": "bully", "archetype2": "glass_cleaner", "height_target": 75, "growth": "giants"}
    p = rows.friend_from_row(row)
    assert p["last_focus"] == "rebounding" and p["height_start"] == 70 and p["height_target"] == 75 and p["growth"] == "giants"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
