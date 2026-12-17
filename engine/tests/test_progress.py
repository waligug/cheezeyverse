"""WP5 engine tests: fractional training, trust projection, trait trial preview and pin."""
from __future__ import annotations

import copy
import json
import logging
import sys
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine"))

from cv.season import pacing, progress_view, training, traits, trust  # noqa: E402
from cv.zengm import mapping  # noqa: E402


def _rules():
    raw_train = json.loads((REPO / "game" / "training.json").read_text(encoding="utf-8"))
    raw_sliders = json.loads((REPO / "game" / "sliders.json").read_text(encoding="utf-8"))
    return training.load_training(raw_train), training.load_sliders(raw_sliders)


def _player(**over):
    p = {
        "id": "p_wp5", "name": "Test Wing", "friend": True, "status": "active",
        "level": "prep", "team": "ALB", "age": 16, "pos": "SG", "height": 76, "weight": 190,
        "ratings": {"3pShot": 58, "JumpShot": 54, "InsideScoring": 48, "FtShot": 60, "Handling": 50,
                    "Passing": 50, "PerimeterDefense": 50, "PostDefense": 45, "Stealing": 48,
                    "Blocking": 40, "OReb": 42, "DReb": 46, "Quickness": 52, "Jumping": 50,
                    "Strength": 48, "Stamina": 55},
        "potentials": {"3pShotPot": 75, "JumpShotPot": 75},
        "tendencies": {"3pUsage": 40, "Fouling": 40},
        "base_tendencies": {"3pUsage": 40, "Fouling": 40},
        "sliders": {}, "slider_ranges": {}, "week": {"focus": "shooting"},
        "last_focus": "shooting", "morale": 50, "trust": 60, "trust_team": "ALB",
        "accum": {},
    }
    p.update(over)
    return p


def _enable_loadout(p, on=True):
    flags = pacing.legacy_flags()
    flags["trait_loadout_v1"] = on
    p["pacing"] = {"key": "s1", "flags": flags}
    return p


def test_training_four_credits_and_sources():
    # Four +0.3125 credits -> after 4 expect +1 whole and 0.25 carry
    p = _player()
    for i in range(4):
        col = training.TrainingCollector(p, f"sim-{i}")
        training._credit(p, "3pShot", 0.3125, collector=col, source="focus")
        snap = col.snapshot(p)
    row = next(r for r in snap["rows"] if r["id"] == "3pShot")
    assert p["ratings"]["3pShot"] == 59
    assert abs(p["accum"]["3pShot"] - 0.25) < 1e-12
    assert row["whole"] == 1
    assert abs(row["carry_in"] - 0.9375) < 1e-12
    assert abs(row["accum"] - 0.25) < 1e-12
    assert abs(row["to_up"] - 0.75) < 1e-12

    # +0.20 focus, +0.03 slider, -0.09 drift -> +0.14 net
    p2 = _player()
    col2 = training.TrainingCollector(p2, "sim-mix")
    training._credit(p2, "3pShot", 0.20, collector=col2, source="focus")
    training._credit(p2, "3pShot", 0.03, collector=col2, source="slider")
    training._credit(p2, "3pShot", -0.09, floor=25, collector=col2, source="drift")
    s2 = col2.snapshot(p2)
    r2 = s2["rows"][0]
    assert abs(r2["net"] - 0.14) < 1e-12
    assert r2["whole"] == 0

    # Negative carry -0.25 -> to_up 1.25, to_down 0.75
    p3 = _player(accum={"3pShot": -0.25})
    col3 = training.TrainingCollector(p3, "sim-neg")
    s3 = col3.snapshot(p3)
    r3 = s3["rows"][0]
    assert abs(r3["to_up"] - 1.25) < 1e-12
    assert abs(r3["to_down"] - 0.75) < 1e-12


def test_training_floor_storage_cap_mapping_and_idle():
    rules, sliders = _rules()
    # Drift floor 25
    p = _player(sliders={"threes": 1})
    p["ratings"]["InsideScoring"] = 25
    col = training.TrainingCollector(p, "sim-floor")
    training.apply_sliders(p, rules, sliders, collector=col)
    s = col.snapshot(p)
    ins = next((r for r in s["rows"] if r["id"] == "InsideScoring"), None)
    if ins is not None:
        assert ins["floor"] is True
        assert ins["to_down"] is None

    # Drift arrival 26 -> 25 (floor=False, to_down=None) then next blocked tick (floor=True, to_down=None)
    p_arr = _player(sliders={"threes": 1}, accum={"InsideScoring": -0.98})
    p_arr["ratings"]["InsideScoring"] = 26
    col_a = training.TrainingCollector(p_arr, "sim-arr-25")
    training._credit(p_arr, "InsideScoring", -0.035, floor=25, collector=col_a, source="drift")
    p_arr["training_last"] = col_a.snapshot(p_arr)
    proj_a = progress_view.project_training(p_arr)
    ins_a = next(r for r in proj_a["rows"] if r["id"] == "InsideScoring")
    assert ins_a["before"] == 26 and ins_a["after"] == 25 and ins_a["whole"] == -1
    assert ins_a["floor"] is False
    assert ins_a["to_down"] is None, f"expected None to_down at 25, got {ins_a['to_down']}"
    # Next tick at 25 is blocked by slider floor
    col_b = training.TrainingCollector(p_arr, "sim-blk-25")
    training.apply_sliders(p_arr, rules, sliders, collector=col_b)
    p_arr["training_last"] = col_b.snapshot(p_arr)
    proj_b = progress_view.project_training(p_arr)
    ins_b = next(r for r in proj_b["rows"] if r["id"] == "InsideScoring")
    assert ins_b["stored"] == 25 and ins_b["floor"] is True and ins_b["to_down"] is None
    # Positive training at 25 keeps to_up visible while to_down stays None
    p_pos25 = _player()
    p_pos25["ratings"]["InsideScoring"] = 25
    col_p25 = training.TrainingCollector(p_pos25, "sim-pos-25")
    training._credit(p_pos25, "InsideScoring", 0.20, collector=col_p25, source="focus")
    p_pos25["training_last"] = col_p25.snapshot(p_pos25)
    ins_p25 = progress_view.project_training(p_pos25)["rows"][0]
    assert ins_p25["to_up"] is not None and abs(ins_p25["to_up"] - 0.80) < 1e-12
    assert ins_p25["to_down"] is None

    # Storage limit 125 -> to_up is None; mapped direct rating 103 -> 100
    p2 = _player()
    p2["ratings"]["3pShot"] = 125
    col2 = training.TrainingCollector(p2, "sim-cap")
    training._credit(p2, "3pShot", 0.30, collector=col2, source="focus")
    p2["training_last"] = col2.snapshot(p2)
    proj = progress_view.project_training(p2)
    row = proj["rows"][0]
    assert row["to_up"] is None
    assert row["stored"] == 125
    assert row["mapped"] == {"tp": 100}

    # Late card pushes 124 -> 125 after training: project_training must clear stale to_up while keeping credit
    p3 = _player()
    p3["ratings"]["3pShot"] = 124
    col3 = training.TrainingCollector(p3, "sim-124")
    training._credit(p3, "3pShot", 0.14224, collector=col3, source="focus")
    p3["training_last"] = col3.snapshot(p3)
    assert p3["training_last"]["rows"][0]["to_up"] is not None
    p3["ratings"]["3pShot"] = 125  # late card gain after growth
    proj_125 = progress_view.project_training(p3)
    assert proj_125["rows"][0]["stored"] == 125
    assert proj_125["rows"][0]["to_up"] is None
    assert abs(proj_125["rows"][0]["net"] - 0.14224) < 1e-12
    assert proj_125["rows"][0]["mapped"] == {"tp": 100}

    # Late card rating bump updates stored/mapped without altering original training key or net
    p2["ratings"]["3pShot"] = 103
    proj_after = progress_view.project_training(p2)
    assert proj_after["key"] == "sim-cap"
    assert proj_after["rows"][0]["stored"] == 103
    assert proj_after["rows"][0]["mapped"] == {"tp": 100}
    assert abs(proj_after["rows"][0]["net"] - 0.30) < 1e-12


def test_trust_projection_cases_and_no_side_effects():
    # 60 + 2 - 1 = 61
    p = _player(trust=60, ask={"kind": "practice", "focus": "shooting", "text": "Work on shooting", "sim_id": "s1", "team": "ALB"})
    trust.settle_sim(p, [], None, {"focus": "shooting"}, "s1")
    snap = progress_view.project_trust(p)
    assert snap["start"] == 60 and snap["end"] == 61 and snap["label"] == "Proving it" and snap["team"] == "ALB"
    assert [r["reason"] for r in snap["rows"]] == ["ask", "drift"]
    assert snap["rows"][0]["amount"] == 2 and snap["rows"][0]["after"] == 62
    assert snap["rows"][1]["amount"] == -1 and snap["rows"][1]["after"] == 61
    assert snap["rows"][1]["text"] == "Pull toward 50."

    # Zero no-show double penalty when practice ask missed
    p_miss = _player(trust=60, ask={"kind": "practice", "focus": "shooting", "text": "Work on shooting", "sim_id": "s1", "team": "ALB"})
    trust.settle_sim(p_miss, [], None, {"focus": None}, "s1")
    snap_miss = progress_view.project_trust(p_miss)
    assert [r["reason"] for r in snap_miss["rows"]].count("practice") == 0

    # Capped 62 + 0 with subsequent pull
    p_cap = _player(trust=62, ask={"kind": "practice", "focus": "shooting", "text": "Work on shooting", "sim_id": "s1", "team": "ALB"})
    trust.settle_sim(p_cap, [], None, {"focus": "shooting"}, "s1")
    snap_cap = progress_view.project_trust(p_cap)
    assert snap_cap["start"] == 62 and snap_cap["rows"][0]["amount"] == 0 and snap_cap["end"] == 61

    # Late card after drift keeps real order
    trust.bump(p_cap, 3, "card", "Big moment.")
    snap_card = progress_view.project_trust(p_cap)
    assert [r["reason"] for r in snap_card["rows"]] == ["ask", "drift", "card"]
    assert snap_card["end"] == 64

    # Team change 80 -> 62 without mutating player on repeated renders
    p_team = _player(trust=80, trust_team="OLD", team="NEW",
                     trust_last={"sim_id": "s2", "from": 80, "rows": [], "trust": 80})
    before_copy = copy.deepcopy(p_team)
    s_a = progress_view.project_trust(p_team)
    s_b = progress_view.project_trust(p_team)
    assert s_a == s_b
    assert p_team == before_copy
    assert s_a["start"] == 80 and s_a["end"] == 62 and s_a["rows"][0]["reason"] == "new_team"

    # Missing log
    p_empty = _player(trust=50)
    assert progress_view.project_trust(p_empty) is None

    # Sum mismatch logs error and falls back to current trust alone
    p_bad = _player(trust=70, trust_last={"sim_id": "s3", "from": 50, "rows": [{"reason": "ask", "amount": 2, "text": "x"}], "trust": 70})
    records = []
    handler = logging.Handler()
    handler.emit = lambda rec: records.append(rec.getMessage())
    progress_view.LOG.addHandler(handler)
    try:
        bad_snap = progress_view.project_trust(p_bad)
    finally:
        progress_view.LOG.removeHandler(handler)
    assert bad_snap == {"key": "s3", "end": 70, "label": "Trusted", "team": "ALB"}
    assert any("Trust sum mismatch" in m for m in records)


def test_trait_trial_thresholds_and_effects():
    # Prep Sniper: 33/34 -> no trial
    p = _enable_loadout(_player(), True)
    traits.settle(p, [{"day": 1, "min": 20, "tpm": 33, "played": True}], "s1", seq=1)
    traits.settle_trial(p, "s1")
    assert traits.active_preview(p) is None
    st = progress_view.project_traits(p)
    assert st["next_preview"] == "sniper" and st["left_to_preview"] == 1

    # 34/34 -> trial active, half of Bronze (0.5): acc3 +0.0035, three factor 1.015
    traits.settle(p, [{"day": 2, "min": 10, "tpm": 1, "played": True}], "s2", seq=2)
    traits.settle_trial(p, "s2")
    assert traits.active_preview(p) == "sniper"
    assert traits.worn(p) == ["sniper"]
    assert traits.effective_strength(p, "sniper") == 0.5
    sp = traits.apply({"tend": {"three": 1.0}, "mods": {}}, p)
    assert sp["tend"]["three"] == 1.015
    assert sp["mods"]["acc3"] == 0.004  # round(0.0035, 3) == 0.004
    # Public traits must NOT leak preview as worn
    pub = traits.public(p)
    assert pub["worn"] == []
    assert not any(r["worn"] for r in pub["list"])

    # 67/34 -> still half
    traits.settle(p, [{"day": 3, "min": 20, "tpm": 33, "played": True}], "s3", seq=3)
    traits.settle_trial(p, "s3")
    assert traits.active_preview(p) == "sniper"
    assert traits.effective_strength(p, "sniper") == 0.5

    # 68/34 -> official Bronze only, retires preview permanently
    traits.settle(p, [{"day": 4, "min": 10, "tpm": 1, "played": True}], "s4", seq=4)
    traits.settle_trial(p, "s4")
    assert traits.active_preview(p) is None
    assert p["trait_trial"]["retired"] is True
    assert traits.effective_strength(p, "sniper") == 1
    sp_b = traits.apply({"tend": {"three": 1.0}, "mods": {}}, p)
    assert sp_b["tend"]["three"] == 1.03
    assert sp_b["mods"]["acc3"] == 0.007

    # Cross-level exact Fraction: 17 Prep + 25 College = 17/34 + 25/50 = 1.0
    p_cross = _enable_loadout(_player(level="prep"), True)
    traits.settle(p_cross, [{"day": 1, "min": 20, "tpm": 17, "played": True}], "c1", seq=1)
    traits.settle_trial(p_cross, "c1")
    assert traits.active_preview(p_cross) is None
    p_cross["level"] = "college"
    traits.settle(p_cross, [{"day": 2, "min": 20, "tpm": 25, "played": True}], "c2", seq=2)
    traits.settle_trial(p_cross, "c2")
    assert traits.active_preview(p_cross) == "sniper"

    # Simultaneous crossing uses CATALOG insertion order even if second has more surplus
    p_tie = _enable_loadout(_player(level="prep"), True)
    traits.settle(p_tie, [{"day": 1, "min": 20, "tpm": 34, "pts": 600, "played": True}], "t1", seq=1)
    traits.settle_trial(p_tie, "t1")
    assert traits.active_preview(p_tie) == "sniper"

    # Correction below 1 suspends without rotating
    p_tie["trait_book"]["lv"]["prep"]["reg"]["tpm"] = 30
    assert traits.active_preview(p_tie) is None
    assert p_tie["trait_trial"]["id"] == "sniper"

    # Iron Man preview injury_scale 0.95 vs Bronze 0.90
    p_iron = _enable_loadout(_player(level="prep"), True)
    traits.settle(p_iron, [{"day": 1, "min": 680, "played": True}], "i1", seq=1)
    traits.settle_trial(p_iron, "i1")
    assert traits.active_preview(p_iron) == "ironman"
    assert abs(traits.injury_scale(p_iron) - 0.95) < 1e-9
    traits.settle(p_iron, [{"day": 2, "min": 680, "played": True}], "i2", seq=2)
    traits.settle_trial(p_iron, "i2")
    assert abs(traits.injury_scale(p_iron) - 0.90) < 1e-9


def test_trait_pin_and_rollback():
    # Four earned, three slots (college), pin fourth -> keeps first two and drops third
    p = _enable_loadout(_player(level="college", traits={
        "sniper": {"tier": 2, "n": 0},
        "bucket": {"tier": 2, "n": 1},
        "glass": {"tier": 1, "n": 2},
        "general": {"tier": 1, "n": 3},
    }), True)
    assert traits.worn(p) == ["sniper", "bucket", "glass"]
    p["pinned_trait"] = "general"
    assert traits.worn(p) == ["general", "sniper", "bucket"]

    # Rollback (flag off) restores automatic wear while keeping pinned_trait stored
    _enable_loadout(p, False)
    assert traits.worn(p) == ["sniper", "bucket", "glass"]
    assert p["pinned_trait"] == "general"

    # Re-enable restores the held pin
    _enable_loadout(p, True)
    assert traits.worn(p) == ["general", "sniper", "bucket"]

    # Clear restores automatic
    p["pinned_trait"] = None
    assert traits.worn(p) == ["sniper", "bucket", "glass"]

    # Two Gold shooters share at most 1.25 even with pin
    p_shoot = _enable_loadout(_player(level="prep", traits={
        "sniper": {"tier": 3, "n": 0},
        "bucket": {"tier": 3, "n": 1},
    }, pinned_trait="bucket"), True)
    on = traits.worn(p_shoot)
    assert on == ["bucket", "sniper"]
    room = traits.shooting_room(p_shoot, on)
    assert abs(room["sniper"] - 1.0) < 1e-9 and abs(room["bucket"] - 0.25) < 1e-9

    # Qualifying old save gets preview on FIRST enabled claim via prepare_friend (before games)
    p_old = _player(level="prep")
    traits.settle(p_old, [{"day": 1, "min": 20, "tpm": 34, "played": True}], "pre-1", seq=1)
    assert "trait_trial" not in p_old
    on_flags = dict(pacing.legacy_flags(), trait_loadout_v1=True)
    pacing.prepare_friend(p_old, "claim-1", on_flags)
    assert traits.active_preview(p_old) == "sniper"
    assert traits.worn(p_old) == ["sniper"]
    # Rollback via prepare_friend disables preview, re-enable restores it
    pacing.prepare_friend(p_old, "claim-2", pacing.legacy_flags())
    assert traits.active_preview(p_old) is None and traits.worn(p_old) == []
    pacing.prepare_friend(p_old, "claim-3", on_flags)
    assert traits.active_preview(p_old) == "sniper"

    # traits.valid_pin consumes validated claim pin from p.pacing
    p_claim_pin = _player(level="college", traits={"sniper": {"tier": 2, "n": 0}, "bucket": {"tier": 2, "n": 1},
                                                   "glass": {"tier": 1, "n": 2}, "general": {"tier": 1, "n": 3}},
                          pinned_trait="general")
    pacing.prepare_friend(p_claim_pin, "claim-4", on_flags)
    assert p_claim_pin["pacing"]["pin"] == "general"
    assert traits.worn(p_claim_pin) == ["general", "sniper", "bucket"]
    p_claim_pin["pinned_trait"] = "sniper"  # mid-claim mutation ignored until next claim
    assert traits.worn(p_claim_pin) == ["general", "sniper", "bucket"]


if __name__ == "__main__":
    test_training_four_credits_and_sources()
    print("ok test_training_four_credits_and_sources")
    test_training_floor_storage_cap_mapping_and_idle()
    print("ok test_training_floor_storage_cap_mapping_and_idle")
    test_trust_projection_cases_and_no_side_effects()
    print("ok test_trust_projection_cases_and_no_side_effects")
    test_trait_trial_thresholds_and_effects()
    print("ok test_trait_trial_thresholds_and_effects")
    test_trait_pin_and_rollback()
    print("ok test_trait_pin_and_rollback")
