"""Our ratings (FBPB3 names) to ZenGM's 15 plus shot tendencies."""
from __future__ import annotations

from ..season.training import slider_value


def _avg(r, *keys):
    return sum(r.get(k, 0) for k in keys) / len(keys)


def _clamp(value, low=0, high=100):
    return max(low, min(high, round(value)))


def height_rating(inches):
    return _clamp((inches - 66) * 100 / 27)


def sim_ratings(p):
    r = p.get("ratings", {})
    out = {
        "hgt": height_rating(p.get("height") or 76),
        "stre": r.get("Strength", 0), "spd": r.get("Quickness", 0), "jmp": r.get("Jumping", 0),
        "endu": r.get("Stamina", 0), "ins": r.get("InsideScoring", 0),
        "dnk": _avg(r, "InsideScoring", "InsideScoring", "Jumping"),
        "ft": r.get("FtShot", 0), "fg": r.get("JumpShot", 0), "tp": r.get("3pShot", 0),
        "oiq": _avg(r, "JumpShot", "InsideScoring", "Handling", "Passing"),
        "diq": _avg(r, "PostDefense", "PerimeterDefense", "PerimeterDefense", "Stealing", "Blocking"),
        "drb": r.get("Handling", 0), "pss": r.get("Passing", 0), "reb": _avg(r, "OReb", "DReb", "DReb"),
    }
    return {k: _clamp(v) for k, v in out.items()}


SLIDER_TEND = {"attack_rim": (("rim", 0.3), ("draw", 0.1)), "post_up": (("post", 0.3),),
               "pass_first": (("shoot", -0.08), ("iso", -0.15)), "physical": (("foul", 0.12), ("draw", 0.05)),
               "gamble_defense": (("foul", 0.15),)}


def sim_tendencies(p):
    t = p.get("tendencies", {})
    tend = {"three": max(0.3, min(2.5, (t.get("3pUsage", 35) or 35) / 35)),
            "foul": max(0.5, min(1.8, (t.get("Fouling", 50) or 50) / 50))}
    for slider, step in (p.get("sliders") or {}).items():
        if isinstance(step, (int, float)):
            step = slider_value(p, slider)
            for key, per in SLIDER_TEND.get(slider, ()):
                tend[key] = tend.get(key, 1.0) + per * step
    tend["shoot"] = max(0.8, min(1.25, tend.get("shoot", 1.0)))
    for key in ("rim", "post", "draw", "iso"):
        if key in tend:
            tend[key] = max(0.3, min(2.5, tend[key]))
    tend["foul"] = max(0.5, min(1.8, tend["foul"]))
    return {k: round(v, 3) for k, v in tend.items()}


def sim_player(p, sim_id):
    return {"id": sim_id, "name": p["name"], "age": p.get("age", 20), "pos": p.get("pos", "F"),
            "ratings": sim_ratings(p), "tend": sim_tendencies(p),
            "injured": bool((p.get("injury") or {}).get("games", 0))}
