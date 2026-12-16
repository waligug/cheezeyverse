"""The mod on our side: coach styles, rivals, signature moves, injuries, game grades, highlights."""
from __future__ import annotations

import hashlib
import random
import re

from ..season import trust
from ..season.challenges import on_floor

STYLES = {
    "Run and gun": {"pace": 1.07, "three": 1.1, "depth": 10},
    "Grit and grind": {"pace": 0.93, "three": 0.85, "depth": 9},
    "Bombs away": {"pace": 1.02, "three": 1.3, "depth": 9},
    "Inside out": {"pace": 0.97, "three": 0.8, "depth": 8},
    "Balanced": {"pace": 1.0, "three": 1.0, "depth": 9},
    "Deep bench": {"pace": 1.03, "three": 1.0, "depth": 11},
}

SIG = {
    "sig.logo-range": {"tend": {"three": 1.25}, "mods": {"acc3": 0.03}},
    "sig.microwave": {"tend": {"shoot": 1.08}, "mods": {"acc3": 0.015, "accMid": 0.02}},
    "sig.posterizer": {"tend": {"rim": 1.2}, "mods": {"accRim": 0.04}},
    "sig.and-one": {"tend": {"draw": 1.4}},
    "sig.puppet-master": {"tend": {"iso": 0.7}, "mods": {"pass": 0.15}},
    "sig.ankle-breaker": {"tend": {"iso": 1.3, "rim": 1.1}, "mods": {"accMid": 0.02}},
    "sig.the-wall": {"mods": {"block": 0.3, "defInt": 0.1}},
    "sig.dream-shake": {"tend": {"post": 1.25}, "mods": {"accPost": 0.05}},
    "sig.clamps": {"mods": {"defPer": 0.12}},
    "sig.thief": {"mods": {"steal": 0.35}},
    "sig.iron-man": {"injury": 0.5},
    "sig.clutch": {"mods": {"accMid": 0.02, "acc3": 0.01}},
    "shooter.deadeye.04": {"mods": {"acc3": 0.02}},
    "shooter.shotmaker.04": {"tend": {"iso": 1.2}, "mods": {"accMid": 0.02}},
    "shooter.three-and-d.04": {"mods": {"defPer": 0.06, "acc3": 0.01}},
    "slasher.highflyer.04": {"mods": {"accRim": 0.02, "reb": 0.1}},
    "slasher.bully.04": {"tend": {"draw": 1.2}, "mods": {"accRim": 0.02}},
    "slasher.three-level.04": {"mods": {"accMid": 0.01, "acc3": 0.01, "accRim": 0.01}},
    "playmaker.maestro.04": {"mods": {"pass": 0.1}},
    "playmaker.shifty.04": {"tend": {"iso": 1.2}, "mods": {"steal": 0.1}},
    "playmaker.combo.04": {"tend": {"shoot": 1.05}, "mods": {"accMid": 0.01}},
    "big.rim-protector.04": {"mods": {"block": 0.2}},
    "big.post-hub.04": {"mods": {"accPost": 0.03}},
    "big.glass-eater.04": {"mods": {"reb": 0.2}},
    "stopper.lockdown.04": {"mods": {"defPer": 0.08}},
    "stopper.pickpocket.04": {"mods": {"steal": 0.2}},
    "stopper.glue-guy.04": {"mods": {"defense": 0.05, "pass": 0.05}},
}

INJURIES = (("Sprained ankle", 1, 4), ("Bruised knee", 1, 3), ("Hamstring strain", 2, 6), ("Back spasms", 1, 4),
            ("Jammed finger", 1, 2), ("Concussion", 2, 5), ("Groin strain", 2, 6), ("Broken wrist", 6, 14),
            ("Torn meniscus", 8, 20))
INJURY_WEIGHTS = (24, 18, 12, 12, 12, 8, 8, 4, 2)
INJURY_RATE = 0.6
GRADES = ((25, "A+"), (20, "A"), (16, "A-"), (13, "B+"), (10, "B"), (8, "B-"), (6, "C+"), (4, "C"), (2, "C-"), (0, "D"))


def _seed(*parts):
    return int(hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()[:12], 16)


def style_for(tid, season):
    names = sorted(STYLES)
    name = names[_seed("style", tid, season // 3) % len(names)]
    return {"name": name, **STYLES[name]}


def rivals(teams):
    """Each division pairs up, first with second, third with fourth; leftovers pair with the team above."""
    out, by_div = {}, {}
    for t in teams:
        by_div.setdefault(t.get("division", 0), []).append(t["id"])
    for ids in by_div.values():
        for i in range(0, len(ids) - 1, 2):
            out[ids[i]], out[ids[i + 1]] = ids[i + 1], ids[i]
        if len(ids) % 2 and len(ids) > 1:
            out[ids[-1]] = ids[-2]
    return out


def is_rivalry(world, g):
    return world.get("rivals", {}).get(g["home"]) == g["away"] or world.get("rivals", {}).get(g["away"]) == g["home"]


def apply_nodes(sp, nodes):
    for node in nodes or []:
        effect = SIG.get(node)
        if not effect:
            continue
        for k, v in effect.get("tend", {}).items():
            sp["tend"][k] = round(sp["tend"].get(k, 1.0) * v, 3)
        mods = sp.setdefault("mods", {})
        for k, v in effect.get("mods", {}).items():
            mods[k] = round(mods.get(k, 0) + v, 3)
    return sp


def node_push(nodes):
    """What his signature nodes add, in the shape traits.apply caps against."""
    push = {"tend": {}, "mods": {}}
    for node in nodes or []:
        for k, v in SIG.get(node, {}).get("tend", {}).items():
            push["tend"][k] = push["tend"].get(k, 1.0) * v
        for k, v in SIG.get(node, {}).get("mods", {}).items():
            push["mods"][k] = push["mods"].get(k, 0) + v
    return push


def injury_scale(nodes, scale=1.0):
    for node in nodes or []:
        scale *= SIG.get(node, {}).get("injury", 1.0)
    return scale


def new_injury(world, sid, gid, level, scale=1.0):
    rng = random.Random(_seed("injury", world["season"], world["league"], gid, sid))
    name, low, high = rng.choices(INJURIES, weights=INJURY_WEIGHTS)[0]
    games = max(1, round(rng.randint(low, high) * scale * (0.7 if level == "prep" else 1.0)))
    return {"type": name, "games": games, "gid": gid}


def tick_injuries(world, game, played_sids):
    """A game the team plays counts down every injured player on it, except whoever got hurt in it."""
    for sid, inj in list(world.get("injuries", {}).items()):
        if inj["gid"] == game["gid"]:
            continue
        team = world["players"].get(sid, {}).get("team")
        if team in (game["home"], game["away"]):
            inj["games"] -= 1
            if inj["games"] <= 0:
                del world["injuries"][sid]


game_score = trust.game_score


def grade(line):
    if not on_floor(line):
        return ""
    score = game_score(line) * min(1.0, 36 / max(12, line.get("min", 0))) ** 0.5
    return next((g for floor, g in GRADES if score >= floor), "F")


def strip(text):
    return re.sub(r"<[^>]+>", "", text or "").strip()


def highlights(world, g, box, clutch, result):
    out = []
    for play in clutch or []:
        out.append({"gid": g["gid"], "day": g["day"], "kind": "clutch", "sids": play.get("pids", []), "text": strip(play.get("text"))})
    for side in box["teams"]:
        for p in side["players"]:
            line = p["line"]
            doubles = sum(1 for k in ("pts", "reb", "ast", "stl", "blk") if line.get(k, 0) >= 10)
            if line.get("pts", 0) >= 40:
                out.append({"gid": g["gid"], "day": g["day"], "kind": "big_night", "sids": [p["sid"]],
                            "text": f"{p['name']} dropped {line['pts']}"})
            if doubles >= 3:
                out.append({"gid": g["gid"], "day": g["day"], "kind": "triple_double", "sids": [p["sid"]],
                            "text": f"{p['name']} triple-double: {line['pts']} pts, {line['reb']} reb, {line['ast']} ast"})
    if result.get("ot", 0) >= 2:
        out.append({"gid": g["gid"], "day": g["day"], "kind": "marathon", "sids": [], "text": f"{result['ot']} overtimes"})
    if is_rivalry(world, g):
        for h in out:
            h["rivalry"] = True
    return out
