from .training import _credit
from .util import clamp, rng_for

HEIGHT_MIN, HEIGHT_MAX = 62, 90
OFFSETS = {"giants": (0, 2), "normal": (-1, 1), "short": (-2, 1), "unknown": (-2, 2)}
SHARES = (40, 30, 15, 15)
STAGE_AFTER = {("prep", 2): 0, ("prep", 3): 1, ("prep", 4): 2, ("college", 2): 3}
LAST_STAGE = len(SHARES)


def roll_offset(pid, growth):
    lo, hi = OFFSETS.get(growth, OFFSETS["unknown"])
    return rng_for("height_offset", pid).randint(lo, hi)


def completed_stage(player, season):
    if player.get("moved_season") == season:
        return None
    return STAGE_AFTER.get((player["level"], player["class_year"]))


def upcoming_stage(player, season):
    done = completed_stage(player, season)
    if done is not None:
        return done
    if player["level"] == "college" and player["class_year"] == 1:
        return LAST_STAGE - 1
    return LAST_STAGE


def ensure_plan(player, season):
    plan = player.get("height_plan")
    if plan is not None or not player.get("height_target"):
        return plan
    start = int(player.get("height_start") or player["height"])
    growth = player.get("growth") if player.get("growth") in OFFSETS else "unknown"
    offset = roll_offset(player["id"], growth)
    final = int(clamp(int(player["height_target"]) + offset, HEIGHT_MIN, HEIGHT_MAX))
    plan = {"start": start, "target": int(player["height_target"]), "growth": growth, "offset": offset,
            "final": final, "from": upcoming_stage(player, season), "done": []}
    player["height_plan"] = plan
    return plan


def stage_height(plan, stage):
    gap = max(0, plan["final"] - plan["start"])
    before = sum(SHARES[:plan["from"]])
    share = sum(SHARES[:stage + 1]) - before
    return plan["start"] + (gap * share + 50) // 100


def nudge_ratings(player, inches, per_inch):
    moved = {}
    for rating, per in (per_inch or {}).items():
        if rating in player.get("ratings", {}):
            change = _credit(player, rating, per * inches)
            if change:
                moved[rating] = change
    return moved


def grow(player, season, per_inch=None):
    plan = ensure_plan(player, season)
    stage = completed_stage(player, season)
    if plan is None or stage is None or stage < plan["from"] or stage in plan["done"]:
        return 0
    before = int(player["height"])
    after = max(before, int(clamp(stage_height(plan, stage), HEIGHT_MIN, HEIGHT_MAX)))
    plan["done"].append(stage)
    if after == before:
        return 0
    synced = (player.get("save") or {}).get("synced")
    if synced is not None:
        synced.setdefault("height", before)
    player["height"] = after
    nudge_ratings(player, after - before, per_inch)
    return after - before
