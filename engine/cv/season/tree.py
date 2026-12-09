from .constants import POTENTIAL_OF, RATING_MAX
from .training import BASE_OPEN, FULL_OPEN, raise_potential
from .util import clamp, ensure

SOFT_CAP = {"above": 100, "keep": 0.35}


def index_tree(data):
    return {"nodes": {n["id"]: n for n in data["nodes"]}, "respec_cost": data.get("respec_cost", {}),
            "prestige": data.get("prestige", {"per_points_spent": 0.05, "max": 40}),
            "soft_cap": data.get("potential_soft_cap", SOFT_CAP), "aging_cap": data.get("aging_cap", 0.5)}


def soft_gain(current, delta, soft_cap):
    above, keep = soft_cap["above"], soft_cap["keep"]
    if delta <= 0:
        return delta
    room = max(0, above - current)
    plain = min(delta, room)
    return plain + (delta - plain) * keep


def _shift_potentials(player, deltas, sign, tree):
    pots = ensure(player, "potentials", {})
    frac = ensure(player, "pot_frac", {})
    for name, delta in deltas.items():
        gain = soft_gain(pots.get(name, 50), delta, tree["soft_cap"]) if sign > 0 else -delta
        total = frac.get(name, 0.0) + gain
        whole = round(total) if sign > 0 else int(total)
        frac[name] = round(total - whole, 6)
        pots[name] = int(clamp(pots.get(name, 50) + whole, 1, RATING_MAX))


def _shift(player, effects, sign, tree):
    for name, delta in effects.get("ratings", {}).items():
        player["ratings"][name] = int(clamp(player["ratings"].get(name, 50) + sign * delta, 1, RATING_MAX))
        if sign > 0:
            raise_potential(player, name)
    _shift_potentials(player, effects.get("potentials", {}), sign, tree)
    base = ensure(player, "base_tendencies", {})
    for name, delta in effects.get("tendencies", {}).items():
        base[name] = base.get(name, 50) + sign * delta
    bonus = ensure(player, "training_bonus", {})
    for focus, delta in effects.get("training_bonus", {}).items():
        bonus[focus] = round(bonus.get(focus, 0.0) + sign * delta, 6)
    if effects.get("points_per_sim"):
        player["points_per_sim"] = player.get("points_per_sim", 0) + sign * effects["points_per_sim"]
    if effects.get("aging"):
        player["aging"] = round(min(tree["aging_cap"], max(0.0, player.get("aging", 0.0) + sign * effects["aging"])), 6)


def recompute_slider_open(player, tree):
    opened = {}
    for node_id in player.get("applied_nodes", []):
        for style, delta in tree["nodes"].get(node_id, {}).get("effects", {}).get("slider_range", {}).items():
            side = opened.setdefault(style, {"plus": BASE_OPEN, "minus": BASE_OPEN})
            side["plus" if delta > 0 else "minus"] = FULL_OPEN
    player["slider_open"] = opened


def apply_pending(player, tree):
    applied = ensure(player, "applied_nodes", [])
    owned = player.get("nodes", [])
    removed = [n for n in applied if n not in owned]
    for node_id in removed:
        if node_id in tree["nodes"]:
            _shift(player, tree["nodes"][node_id].get("effects", {}), -1, tree)
        applied.remove(node_id)
    newly = []
    for node_id in owned:
        if node_id in applied:
            continue
        node = tree["nodes"].get(node_id)
        if node is None:
            raise KeyError(f"unknown node {node_id} on {player['id']}")
        _shift(player, node.get("effects", {}), +1, tree)
        applied.append(node_id)
        newly.append(node_id)
    if newly or removed:
        recompute_slider_open(player, tree)
    return newly


def points_spent(player, tree, level=None):
    nodes = [tree["nodes"][n] for n in player.get("nodes", []) if n in tree["nodes"]]
    return sum(n["cost"] for n in nodes if level is None or n["level"] == level)


def respec(player, tree, level):
    fee = tree["respec_cost"].get(level)
    if fee is None:
        raise ValueError(f"no respec at {level}")
    removed = [n for n in player.get("nodes", []) if n in tree["nodes"]
               and tree["nodes"][n]["level"] == level and tree["nodes"][n].get("path") != "core"]
    refund = sum(tree["nodes"][n]["cost"] for n in removed)
    player["nodes"] = [n for n in player["nodes"] if n not in removed]
    apply_pending(player, tree)
    return {"removed": removed, "refund": refund, "fee": fee, "net": refund - fee}


def prestige_gain(player, tree, level):
    cfg = tree["prestige"]
    spent = points_spent(player, tree, level)
    room = max(0, cfg["max"] - player.get("prestige", 0))
    gain = int(min(room, int(spent * cfg["per_points_spent"] + 0.5)))
    player["prestige"] = player.get("prestige", 0) + gain
    return gain
