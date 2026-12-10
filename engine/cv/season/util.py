import copy
import hashlib
import json
import random


def stable_hash(obj):
    raw = json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def rng_for(*parts):
    digest = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def clamp(value, low, high):
    return max(low, min(high, value))


def clone(obj):
    return copy.deepcopy(obj)


def ensure(player, key, default):
    if key not in player or player[key] is None:
        player[key] = default
    return player[key]


def identity(player):
    save = player.get("save") or {}
    return (save.get("league"), str(save["fid"])) if save.get("fid") is not None else None
