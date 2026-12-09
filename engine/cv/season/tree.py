from .constants import RATING_MAX
from .util import clamp, ensure


def index_tree(data):
    return {"nodes": {n["id"]: n for n in data["nodes"]}, "respec_cost": data.get("respec_cost", {}),
            "prestige": data.get("prestige", {"per_points_spent": 0.05, "max": 6})}


def _shift(player, effects, sign):
    for name, delta in effects.get("ratings", {}).items():
        player["ratings"][name] = int(clamp(player["ratings"].get(name, 50) + sign * delta, 1, RATING_MAX))
    pots = ensure(player, "potentials", {})
    for name, delta in effects.get("potentials", {}).items():
        pots[name] = int(clamp(pots.get(name, 50) + sign * delta, 1, RATING_MAX))
    tend = ensure(player, "tendencies", {})
    for name, delta in effects.get("tendencies", {}).items():
        tend[name] = tend.get(name, 50) + sign * delta
    reach = ensure(player, "slider_reach", {})
    for style, delta in effects.get("slider_range", {}).items():
        reach[style] = max(0, reach.get(style, 1) + sign * delta)
    bonus = ensure(player, "training_bonus", {})
    for focus, delta in effects.get("training_bonus", {}).items():
        bonus[focus] = round(bonus.get(focus, 0.0) + sign * delta, 6)
    if effects.get("points_per_sim"):
        player["points_per_sim"] = player.get("points_per_sim", 0) + sign * effects["points_per_sim"]


def apply_pending(player, tree):
    applied = ensure(player, "applied_nodes", [])
    newly = []
    for node_id in player.get("nodes", []):
        if node_id in applied:
            continue
        node = tree["nodes"].get(node_id)
        if node is None:
            raise KeyError(f"unknown node {node_id} on {player['id']}")
        _shift(player, node.get("effects", {}), +1)
        applied.append(node_id)
        newly.append(node_id)
    return newly


def points_spent(player, tree, level=None):
    nodes = [tree["nodes"][n] for n in player.get("nodes", []) if n in tree["nodes"]]
    return sum(n["cost"] for n in nodes if level is None or n["level"] == level)


def respec(player, tree, level):
    fee = tree["respec_cost"].get(level)
    if fee is None:
        raise ValueError(f"no respec at {level}")
    removed = [n for n in player.get("nodes", [])
               if n in tree["nodes"] and tree["nodes"][n]["level"] == level]
    refund = sum(tree["nodes"][n]["cost"] for n in removed)
    for node_id in removed:
        if node_id in player.get("applied_nodes", []):
            _shift(player, tree["nodes"][node_id].get("effects", {}), -1)
            player["applied_nodes"].remove(node_id)
        player["nodes"].remove(node_id)
    return {"removed": removed, "refund": refund, "fee": fee, "net": refund - fee}


def prestige_gain(player, tree, level):
    cfg = tree["prestige"]
    spent = points_spent(player, tree, level)
    room = cfg["max"] - player.get("prestige", 0)
    gain = round(clamp(spent * cfg["per_points_spent"], 0, max(room, 0)), 4)
    player["prestige"] = round(player.get("prestige", 0) + gain, 4)
    return gain
