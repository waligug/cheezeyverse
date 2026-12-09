import struct

from .arrays import scan_roster_arrays
from .constants import (DEPTH_BLOCK, DEPTH_PER_TEAM, DEPTH_READ_SCORE, DEPTH_SEARCH_WINDOW, DEPTH_SLOTS,
                        LINEUP_GAP, LINEUP_SLOTS, NATIVE_LINEUP_FROM_ARRAY)
from .errors import CodecError


def _members(players):
    members = {}
    for p in players:
        if p.team >= 1:
            members.setdefault(p.team, set()).add(p.id)
    return members


def _locate_roster_and_lineup(data, members, limit):
    arrays = [(q, n, frozenset(vals)) for q, n, vals in scan_roster_arrays(data, limit, False)]
    teams = {}
    for team, ids in members.items():
        hits = [(q, n) for q, n, s in arrays if s == ids and n - 1 == len(ids)]
        if len(hits) != 1:
            raise CodecError(f"team {team}: {len(hits)} roster arrays match its {len(ids)} players")
        q, n = hits[0]
        # Edited files write the roster at its real length; native offseason saves keep a 20-slot camp area.
        # Accept only a lineup made entirely of this team's ids; real length first.
        candidates = [q + 10 + 2 * n + LINEUP_GAP, q + NATIVE_LINEUP_FROM_ARRAY]
        lineup_at = None
        for at in dict.fromkeys(candidates):
            lineup = struct.unpack_from(f"<{LINEUP_SLOTS}h", data, at)
            if {v for v in lineup if v} <= ids:
                lineup_at = at
                break
        if lineup_at is None:
            raise CodecError(f"team {team}: lineup at {candidates[-1]} holds non-roster ids")
        teams[team] = {"roster_at": q + 12, "size": n - 1, "lineup_at": lineup_at,
                       "ids": set(ids), "depth_at": []}
    return teams


def _score_depth_region(data, start, order, owner):
    hits = total = 0
    for k in range(DEPTH_PER_TEAM * len(order)):
        q = start + DEPTH_BLOCK * k
        if data[q:q + 2] != b"\0\0":
            return None
        values = struct.unpack_from(f"<{DEPTH_SLOTS}h", data, q + 2)
        if not values[0]:
            return None
        want = order[k // DEPTH_PER_TEAM]
        for v in values:
            if v:
                total += 1
                hits += owner.get(v) == want
    return hits / total if total else None


def _locate_depth_region(data, members, order, first_search):
    # A depth block can hold a stale id, or one that free agency moved to another team. That costs a
    # point instead of disqualifying; the true region scored 0.978 on a live save, the best impostor 0.
    owner = {pid: t for t, ids in members.items() for pid in ids}
    span = DEPTH_BLOCK * DEPTH_PER_TEAM * len(order)
    best = None
    for start in range(max(first_search, len(data) - span - DEPTH_SEARCH_WINDOW), len(data) - span + 1):
        score = _score_depth_region(data, start, order, owner)
        if score is not None and (best is None or score > best[0]):
            best = (score, start)
    if best is None or best[0] < DEPTH_READ_SCORE:
        raise CodecError("depth-chart region: nothing scored above 0.95"
                         + (f" (best {best[0]:.3f})" if best else ""))
    return best


def locate_teams(data, players):
    """({team: roster_at, size, lineup_at, ids, depth_at[5 blocks]}, depth_score)."""
    members = _members(players)
    teams = _locate_roster_and_lineup(data, members, players[0].S)
    order = sorted(teams)
    score, start = _locate_depth_region(data, members, order, players[-1].R)
    for k in range(DEPTH_PER_TEAM * len(order)):
        teams[order[k // DEPTH_PER_TEAM]]["depth_at"].append(start + DEPTH_BLOCK * k)
    return teams, score
