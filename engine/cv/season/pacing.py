"""Shared pacing feature flags and claim-time private snapshot routing. No process globals."""
from __future__ import annotations

import logging

LOG = logging.getLogger(__name__)

FLAG_KEYS = (
    "progress_view_v1",
    "trait_loadout_v1",
    "playbook_v1",
    "fork_v1",
    "three_cap_v1",
    "pro_audition_v1",
)


def is_enabled(value) -> bool:
    """Literal JSON true enables. Missing, null, strings, numbers and false are off."""
    return value is True


def legacy_flags() -> dict[str, bool]:
    return {k: False for k in FLAG_KEYS}


def normalize_flags(raw) -> dict[str, bool]:
    if not isinstance(raw, dict):
        raise RuntimeError(f"cv2_settings returned {type(raw).__name__}, expected dict")
    return {k: is_enabled(raw.get(k)) for k in FLAG_KEYS}


def read_flags(gateway) -> dict[str, bool]:
    """Read recognized pacing flags from gateway.settings(). Any read failure propagates to abort claim prep."""
    return normalize_flags(gateway.settings())


def snapshot_flags(uni, key) -> dict[str, bool]:
    """Return the claim-time flag snapshot for logical sim `key`, or legacy (all off) for old in-flight claims."""
    snap = (uni.get("db") or {}).get("pacing_flags")
    if key and isinstance(snap, dict) and snap.get("key") == key and isinstance(snap.get("flags"), dict):
        return normalize_flags(snap["flags"])
    return legacy_flags()


def flag(player, name: str) -> bool:
    """Read one claim-time pacing flag from a friend's private pacing snapshot."""
    if not isinstance(player, dict):
        return False
    return is_enabled(((player.get("pacing") or {}).get("flags") or {}).get(name))


def claim_key(player):
    if not isinstance(player, dict):
        return None
    return (player.get("pacing") or {}).get("key")


def prepare_friend(player: dict, key, flags: dict[str, bool]) -> dict:
    """Prepare one active friend's private claim-time pacing snapshot. Idempotent for the same claim key."""
    clean = normalize_flags(flags)
    state = {"key": key, "flags": clean}
    player["pacing"] = state
    if clean["trait_loadout_v1"]:
        from . import traits
        pin = player.get("pinned_trait")
        if pin is not None:
            if pin in traits.CATALOG and traits._held(player, pin) > 0:
                state["pin"] = pin
            else:
                LOG.warning("Ignoring invalid pinned_trait %r for %s on claim %s", pin, player.get("id"), key)
                state["pin"] = None
        else:
            state["pin"] = None
        traits.settle_trial(player, key)
    return state
