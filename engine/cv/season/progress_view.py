"""Build the private owner_progress snapshot (WP5) for cv2_players. Never exported publicly."""
from __future__ import annotations

import logging
from fractions import Fraction
from math import ceil

from ..zengm.mapping import sim_ratings
from .constants import RATING_MAX
from .training import DRIFT_FLOOR
from . import traits, trust

LOG = logging.getLogger(__name__)

MAPPED_KEYS = {
    "3pShot": ("tp",),
    "FtShot": ("ft",),
    "JumpShot": ("fg", "oiq"),
    "InsideScoring": ("ins", "dnk", "oiq"),
    "Handling": ("drb", "oiq"),
    "Passing": ("pss", "oiq"),
    "PostDefense": ("diq",),
    "PerimeterDefense": ("diq",),
    "Stealing": ("diq",),
    "Blocking": ("diq",),
    "OReb": ("reb",),
    "DReb": ("reb",),
    "Jumping": ("jmp", "dnk"),
    "Strength": ("stre",),
    "Quickness": ("spd",),
    "Stamina": ("endu",),
}


def project_training(player: dict):
    """Project the completed training_last snapshot with current stored and mapped ZenGM ratings."""
    last = player.get("training_last")
    if not isinstance(last, dict) or not isinstance(last.get("rows"), list):
        return None
    ratings = player.get("ratings") or {}
    sim_r = sim_ratings(player)
    rows = []
    for r in last["rows"]:
        rid = r["id"]
        stored = int(ratings.get(rid, r.get("after", 0)))
        mapped = {k: sim_r[k] for k in MAPPED_KEYS.get(rid, ()) if k in sim_r}
        acc = float(r.get("accum", 0.0))
        floor_hit = bool(r.get("floor"))
        to_up = None if stored >= RATING_MAX else max(0.0, 1.0 - acc)
        to_down = None if stored <= DRIFT_FLOOR else max(0.0, 1.0 + acc)
        rows.append(dict(r, stored=stored, mapped=mapped, to_up=to_up, to_down=to_down))
    return {
        "key": last.get("key"),
        "focus": last.get("focus"),
        "confirmed": bool(last.get("confirmed")),
        "rows": rows,
    }


def project_trust(player: dict):
    """Project trust.public(player).last without side effects. Requires start + sum(amount) == end."""
    pub = trust.public(player)
    last = pub.get("last")
    if not isinstance(last, dict):
        return None
    start = last.get("from")
    end = last.get("trust")
    raw_rows = last.get("rows") if isinstance(last.get("rows"), list) else None
    if (not isinstance(start, int) or isinstance(start, bool)
            or not isinstance(end, int) or isinstance(end, bool) or raw_rows is None):
        LOG.error("Trust snapshot malformed for %s on %s", player.get("id"), last.get("sim_id"))
        return {"key": last.get("sim_id"), "end": pub["trust"], "label": pub["label"], "team": player.get("team")}
    running = start
    rows = []
    for r in raw_rows:
        amt = int(r.get("amount") or 0)
        running += amt
        reason = str(r.get("reason") or "")
        text = "Pull toward 50." if reason == "drift" else str(r.get("text") or "")
        rows.append({"reason": reason, "amount": amt, "text": text, "after": running})
    if running != end:
        LOG.error("Trust sum mismatch for %s on %s: start=%s + delta=%s != end=%s",
                  player.get("id"), last.get("sim_id"), start, running - start, end)
        return {"key": last.get("sim_id"), "end": pub["trust"], "label": pub["label"], "team": player.get("team")}
    return {"key": last.get("sim_id"), "start": start, "rows": rows, "end": end,
            "label": pub["label"], "team": player.get("team")}


def project_traits(player: dict) -> dict:
    """Project private trait loadout and preview state."""
    auto = traits.auto_order(player)
    earned = list(auto)
    slots = traits.slots(player)
    worn = traits.worn(player)
    last_pin = traits.valid_pin(player)
    trial = player.get("trait_trial") if isinstance(player.get("trait_trial"), dict) else {}
    retired = bool(trial.get("retired") or earned)
    preview = trial.get("id") if (trial.get("id") in traits.CATALOG and not retired) else None
    preview_active = traits.active_preview(player) is not None
    has_book = isinstance(player.get("trait_book"), dict)
    next_preview = None
    left_to_preview = None
    preview_units = None
    if has_book and not retired:
        exact = traits.progress(player)
        if preview is not None:
            preview_units = round(float(exact[traits.CATALOG[preview]["stat"]]), 4)
        else:
            best_tid = None
            best_u = None
            for tid, spec in traits.CATALOG.items():
                u = exact[spec["stat"]]
                if best_u is None or u > best_u:
                    best_tid, best_u = tid, u
            if best_tid is not None:
                next_preview = best_tid
                preview_units = round(float(best_u), 4)
                per = traits.unit(player.get("level") or "prep", traits.CATALOG[best_tid]["stat"])
                left_to_preview = max(0, ceil((Fraction(1) - best_u) * per)) if best_u < Fraction(1) else 0
    return {
        "earned": earned,
        "auto": auto,
        "slots": slots,
        "worn": worn,
        "preview": preview,
        "next_preview": next_preview,
        "last_pin": last_pin,
        "preview_active": preview_active,
        "left_to_preview": left_to_preview,
        "preview_units": preview_units,
        "retired": retired,
    }


def build_snapshot(player: dict, sim_key) -> dict:
    """Build the full v1 private owner_progress snapshot for an active friend."""
    return {
        "v": 1,
        "key": sim_key,
        "level": player.get("level"),
        "training": project_training(player),
        "trust": project_trust(player),
        "traits": project_traits(player),
    }


def finalize_friends(uni: dict, sim_key) -> None:
    """Populate private owner_progress for every active friend after phase changes, before outbound push."""
    for p in uni.get("players", {}).values():
        if p.get("friend") and p.get("status") == "active":
            p["owner_progress"] = build_snapshot(p, sim_key)
