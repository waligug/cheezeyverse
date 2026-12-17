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


def _credit(player, rating, amount, floor=1, collector=None, source=None):
    accum = ensure(player, "accum", {})
    accum[rating] = accum.get(rating, 0.0) + amount
    whole = int(accum[rating])
    before = player["ratings"].get(rating, 0)
    if not whole or (whole < 0 and before <= floor):
        if collector is not None:
            collector.record(rating, source, amount, blocked=bool(whole < 0 and before <= floor), floor_val=floor)
        return 0
    accum[rating] -= whole
    after = int(clamp(before + whole, floor if whole < 0 else 1, RATING_MAX))
    player["ratings"][rating] = after
    raise_potential(player, rating)
    if collector is not None:
        collector.record(rating, source, amount, blocked=False, floor_val=floor)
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


class TrainingCollector:
    """Per-call collector for apply_sim_training. Captures exact unrounded fractional credit without altering math."""

    def __init__(self, player, sim_key=None):
        self.sim_key = sim_key
        self.focus = None
        self.confirmed = False
        self.before = dict(player.get("ratings") or {})
        self.carry_in = {k: float(v) for k, v in (player.get("accum") or {}).items() if v}
        self.touched = []
        self.sums = {}
        self.blocked = {}
        self.loss_floor = {}

    def _touch(self, rating):
        if rating not in self.sums:
            self.touched.append(rating)
            self.sums[rating] = {"focus": 0.0, "slider": 0.0, "drift": 0.0}
            self.blocked[rating] = False
            self.loss_floor[rating] = 1

    def record(self, rating, source, amount, blocked=False, floor_val=1):
        self._touch(rating)
        if source in ("focus", "slider", "drift"):
            self.sums[rating][source] += float(amount)
        if blocked:
            self.blocked[rating] = True
        if source == "drift" or floor_val > self.loss_floor[rating]:
            self.loss_floor[rating] = max(self.loss_floor[rating], int(floor_val))

    def snapshot(self, player):
        ordered = list(self.touched) + sorted(k for k in self.carry_in if k not in self.sums)
        ratings = player.get("ratings") or {}
        accum = player.get("accum") or {}
        rows = []
        for r in ordered:
            before = int(self.before.get(r, ratings.get(r, 0)))
            after = int(ratings.get(r, 0))
            carry_in = float(self.carry_in.get(r, 0.0))
            s = self.sums.get(r) or {"focus": 0.0, "slider": 0.0, "drift": 0.0}
            net = s["focus"] + s["slider"] + s["drift"]
            acc = float(accum.get(r, 0.0))
            floor_hit = bool(self.blocked.get(r, False))
            loss_floor = self.loss_floor.get(r, 1)
            to_up = None if after >= RATING_MAX else max(0.0, 1.0 - acc)
            to_down = None if (floor_hit or after <= loss_floor) else max(0.0, 1.0 + acc)
            rows.append({
                "id": r, "before": before, "after": after, "carry_in": carry_in,
                "focus": s["focus"], "slider": s["slider"], "drift": s["drift"],
                "net": net, "whole": after - before, "accum": acc,
                "to_up": to_up, "to_down": to_down, "floor": floor_hit,
            })
        return {"key": self.sim_key, "focus": self.focus, "confirmed": bool(self.confirmed), "rows": rows}


def apply_focus(player, rules, sims=1, collector=None):
    focus_id = resolve_focus(player)
    if collector is not None:
        collector.focus = focus_id
        collector.confirmed = bool(player.get("focus_confirmed"))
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
        change = _credit(player, rating, sims * scale * step, collector=collector, source="focus")
        if change:
            gained[rating] = change
    return gained


def apply_sliders(player, rules, sliders, sims=1, collector=None):
    moved = {}
    for style, spec in sliders["styles"].items():
        step = slider_value(player, style)
        if not step:
            continue
        side = spec["plus"] if step > 0 else spec["minus"]
        for rating, per_step in side.get("growth", {}).items():
            gain = sims * per_step * abs(step) * rating_mult(rules, player["ratings"].get(rating, 50))
            moved[rating] = moved.get(rating, 0) + _credit(player, rating, gain, collector=collector, source="slider")
        for rating, per_step in side.get("drift", {}).items():
            if player["ratings"].get(rating, 0) <= sliders["drift_floor"]:
                if collector is not None:
                    collector.record(rating, "drift", 0.0, blocked=True, floor_val=sliders["drift_floor"])
                continue
            loss = sims * per_step * abs(step) * rating_mult(rules, player["ratings"].get(rating, 50))
            moved[rating] = moved.get(rating, 0) + _credit(player, rating, loss, sliders["drift_floor"],
                                                           collector=collector, source="drift")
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


def apply_sim_training(player, rules, sliders, sims=1, collector=None):
    gained = apply_focus(player, rules, sims, collector=collector)
    for rating, change in apply_sliders(player, rules, sliders, sims, collector=collector).items():
        gained[rating] = gained.get(rating, 0) + change
    drift_mood(player, sims)
    return {"ratings": gained, "tendencies": apply_tendencies(player, sliders)}
