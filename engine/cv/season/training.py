from .constants import POTENTIAL_OF, RATING_MAX
from .util import clamp, ensure

DRIFT_FLOOR = 25
BASE_RANGE = {"lo": -1, "hi": 1}
WIDE_RANGE = {"lo": -2, "hi": 2}


def load_training(raw):
    return {
        "focuses": {f["id"]: f for f in raw["focuses"]},
        "level_mult": raw.get("level_mult", {}),
        "age_mult": [(a["max_age"], a["mult"]) for a in raw.get("age_mult", [])],
        "rating_mult": [(r["below"], r["mult"]) for r in raw.get("rating_mult", [])],
        "bonus_cap": raw.get("bonus_cap", 0.5),
        "unset_mult": raw.get("unset_mult", 1.0),
    }


def load_sliders(raw):
    styles = {s["id"]: {"plus": s.get("plus", {}), "minus": s.get("minus", {})} for s in raw["sliders"]}
    return {"styles": styles, "drift_floor": raw.get("drift_floor", DRIFT_FLOOR)}




def age_mult(rules, age):
    for limit, mult in rules["age_mult"]:
        if age <= limit:
            return mult
    return rules["age_mult"][-1][1] if rules["age_mult"] else 1.0


def rating_mult(rules, rating):
    for limit, mult in rules["rating_mult"]:
        if rating < limit:
            return mult
    return rules["rating_mult"][-1][1] if rules["rating_mult"] else 1.0


def slider_range(player, style):
    return (player.get("slider_ranges") or {}).get(style) or BASE_RANGE


def slider_value(player, style):
    span = slider_range(player, style)
    return int(clamp(player.get("sliders", {}).get(style, 0), span["lo"], span["hi"]))


def resolve_focus(player, rules=None):
    chosen = player.get("week", {}).get("focus")
    focus = chosen or player.get("last_focus")
    player["focus_confirmed"] = bool(chosen)
    if focus:
        player["last_focus"] = focus
    return focus


def focus_bonus(player, rules, focus_id):
    owned = player.get("training_bonus", {})
    return clamp(owned.get(focus_id, 0.0) + owned.get("all", 0.0), 0.0, rules["bonus_cap"])


def _credit(player, rating, amount, floor=1):
    accum = ensure(player, "accum", {})
    accum[rating] = accum.get(rating, 0.0) + amount
    whole = int(accum[rating])
    before = player["ratings"].get(rating, 0)
    if not whole or (whole < 0 and before <= floor):
        return 0
    accum[rating] -= whole
    after = int(clamp(before + whole, floor if whole < 0 else 1, RATING_MAX))
    player["ratings"][rating] = after
    raise_potential(player, rating)
    return after - before


def raise_potential(player, rating):
    name = POTENTIAL_OF.get(rating)
    pots = player.get("potentials")
    if name and pots is not None and player["ratings"][rating] > pots.get(name, 0):
        pots[name] = player["ratings"][rating]


MOOD_NEUTRAL = 50
MOOD_SPAN = 200
MOOD_DRIFT_PER_SIM = 1


def mood_mult(player):
    return clamp(1.0 + (player.get("morale", MOOD_NEUTRAL) - MOOD_NEUTRAL) / MOOD_SPAN, 0.75, 1.25)


def drift_mood(player, sims=1):
    mood = player.get("morale", MOOD_NEUTRAL)
    pull = min(abs(mood - MOOD_NEUTRAL), MOOD_DRIFT_PER_SIM * sims)
    player["morale"] = int(mood - pull if mood > MOOD_NEUTRAL else mood + pull)


def apply_focus(player, rules, sims=1):
    focus_id = resolve_focus(player)
    focus = rules["focuses"].get(focus_id)
    if not focus:
        return {}
    gained = {}
    scale = 1.0 if player.get("focus_confirmed") else rules["unset_mult"]
    level = rules["level_mult"].get(player["level"], 1.0)
    age = age_mult(rules, player.get("age", 20))
    bonus = 1.0 + focus_bonus(player, rules, focus_id)
    mood = mood_mult(player)
    for rating in focus["ratings"]:
        step = focus["per_sim"] * level * age * rating_mult(rules, player["ratings"].get(rating, 50)) * bonus * mood
        change = _credit(player, rating, sims * scale * step)
        if change:
            gained[rating] = change
    return gained


def apply_sliders(player, rules, sliders, sims=1):
    moved = {}
    for style, spec in sliders["styles"].items():
        step = slider_value(player, style)
        if not step:
            continue
        side = spec["plus"] if step > 0 else spec["minus"]
        for rating, per_step in side.get("growth", {}).items():
            gain = sims * per_step * abs(step) * rating_mult(rules, player["ratings"].get(rating, 50))
            moved[rating] = moved.get(rating, 0) + _credit(player, rating, gain)
        for rating, per_step in side.get("drift", {}).items():
            if player["ratings"].get(rating, 0) <= sliders["drift_floor"]:
                continue
            loss = sims * per_step * abs(step) * rating_mult(rules, player["ratings"].get(rating, 50))
            moved[rating] = moved.get(rating, 0) + _credit(player, rating, loss, sliders["drift_floor"])
    return {k: v for k, v in moved.items() if v}


def apply_tendencies(player, sliders):
    base = ensure(player, "base_tendencies", {})
    tendencies = ensure(player, "tendencies", {})
    names = set(base)
    for spec in sliders["styles"].values():
        for side in ("plus", "minus"):
            names |= set(spec[side].get("tendencies", {}))
    changed = {}
    for name in sorted(names):
        total = base.get(name, tendencies.get(name, 50))
        for style, spec in sliders["styles"].items():
            step = slider_value(player, style)
            if step:
                side = spec["plus"] if step > 0 else spec["minus"]
                total += side.get("tendencies", {}).get(name, 0) * abs(step)
        total = int(clamp(round(total), 0, 100))
        if tendencies.get(name) != total:
            tendencies[name] = total
            changed[name] = total
    return changed


def apply_sim_training(player, rules, sliders, sims=1):
    gained = apply_focus(player, rules, sims)
    for rating, change in apply_sliders(player, rules, sliders, sims).items():
        gained[rating] = gained.get(rating, 0) + change
    drift_mood(player, sims)
    return {"ratings": gained, "tendencies": apply_tendencies(player, sliders)}
