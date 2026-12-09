import math

from .constants import POTENTIAL_OF, RATING_MAX
from .util import clamp, ensure

LEVEL_MOD = {"prep": 1.2, "college": 1.0, "pro": 0.8}
AGE_MOD = ((17, 1.2), (20, 1.1), (24, 1.0), (28, 0.8), (32, 0.5), (999, 0.2))
ABOVE_POTENTIAL_FACTOR = 0.25
TENDENCY_STEP = 3
BASE_REACH = 1
MAX_REACH = 2


def age_mod(age, table=AGE_MOD):
    for limit, mod in table:
        if age <= limit:
            return mod
    return table[-1][1]


def load_sliders(raw):
    """Accepts styles as list or dict. Per style: tendency_targets {rating: [5 values] | {"-2".."2": v}},
    growth_bias {rating: bias per step}."""
    styles = raw.get("styles", raw)
    if isinstance(styles, list):
        styles = {s["id"]: s for s in styles}
    out = {}
    for sid, style in styles.items():
        if not isinstance(style, dict):
            continue
        targets = {}
        for name, spec in (style.get("tendency_targets") or style.get("tendencies") or {}).items():
            if isinstance(spec, list):
                spec = {str(step): value for step, value in zip(range(-2, 3), spec)}
            targets[name] = {int(k): v for k, v in spec.items()}
        out[sid] = {"targets": targets, "growth_bias": style.get("growth_bias", {})}
    return out


def slider_value(player, style):
    reach = player.get("slider_reach", {}).get(style, BASE_REACH)
    reach = clamp(reach, 0, MAX_REACH)
    value = player.get("sliders", {}).get(style, 0)
    return int(clamp(value, -reach, reach))


def growth_multiplier(player, sliders, rating):
    total = 0.0
    for style, spec in sliders.items():
        total += spec["growth_bias"].get(rating, 0.0) * slider_value(player, style)
    return clamp(1.0 + total, 0.25, 2.0)


def resolve_focus(player, week_focus=None):
    focus = week_focus or player.get("week", {}).get("focus") or player.get("last_focus")
    if focus:
        player["last_focus"] = focus
    return focus


def rating_gain(player, rating, per_sim, sliders, level_mod=LEVEL_MOD, age_table=AGE_MOD):
    pot_name = POTENTIAL_OF.get(rating)
    gain = per_sim * level_mod.get(player["level"], 1.0) * age_mod(player.get("age", 20), age_table)
    gain *= growth_multiplier(player, sliders, rating)
    if pot_name and player["ratings"].get(rating, 0) >= player.get("potentials", {}).get(pot_name, 999):
        gain *= ABOVE_POTENTIAL_FACTOR
    return gain


def apply_focus(player, focuses, sliders, sims=1, level_mod=LEVEL_MOD, age_table=AGE_MOD):
    focus_id = resolve_focus(player)
    gained = {}
    if not focus_id or focus_id not in focuses:
        return gained
    focus = focuses[focus_id]
    bonus = 1.0 + player.get("training_bonus", {}).get(focus_id, 0.0)
    accum = ensure(player, "accum", {})
    for rating in focus["ratings"]:
        accum[rating] = accum.get(rating, 0.0) + sims * bonus * rating_gain(
            player, rating, focus["per_sim"], sliders, level_mod, age_table)
        whole = math.floor(accum[rating] + 1e-9)
        if whole >= 1:
            accum[rating] -= whole
            before = player["ratings"].get(rating, 0)
            player["ratings"][rating] = int(clamp(before + whole, 1, RATING_MAX))
            gained[rating] = player["ratings"][rating] - before
    return gained


def apply_tendencies(player, sliders):
    moved = {}
    tendencies = ensure(player, "tendencies", {})
    names = {n for spec in sliders.values() for n in spec["targets"]}
    for name in sorted(names):
        targets = []
        for style, spec in sliders.items():
            step = slider_value(player, style)
            if step != 0 and name in spec["targets"] and step in spec["targets"][name]:
                targets.append(spec["targets"][name][step])
        if not targets:
            continue
        goal = sum(targets) / len(targets)
        current = tendencies.get(name, 50)
        change = clamp(goal - current, -TENDENCY_STEP, TENDENCY_STEP)
        if change:
            tendencies[name] = round(current + change, 2)
            moved[name] = tendencies[name]
    return moved


def apply_sim_training(player, focuses, sliders, sims=1, **mods):
    gained = apply_focus(player, focuses, sliders, sims, **mods)
    return {"ratings": gained, "tendencies": apply_tendencies(player, sliders)}
