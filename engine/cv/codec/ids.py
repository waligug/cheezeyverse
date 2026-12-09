import struct

from .arrays import scan_roster_arrays
from .errors import CodecError
from .player import ID_FROM_MARKER, ID_FROM_ROSTER, ID_INFERRED

MARKER_SCAN_BYTES = 60
MARKER_MIN_TEAM = 5  # smaller teams are not worth the marker check


def has_id_marker(data, player, pid):
    # a record carries its own (id, id) int16 pair shortly before the name; ~94% reliable on aged saves
    for at in range(player.S - MARKER_SCAN_BYTES, player.S - 2, 2):
        a, b = struct.unpack_from("<2h", data, at)
        if a == b == pid:
            return True
    return False


def _team_arrays(data, players, rostered):
    counts = {}
    for p in rostered:
        counts[p.team] = counts.get(p.team, 0) + 1
    team_ids = sorted(counts)
    wanted_sizes = [counts[t] for t in team_ids]
    arrays = scan_roster_arrays(data, players[0].S)
    # The league's own list of team ids looks like a roster; when the first team happens to hold exactly
    # as many players as there are teams it was taken as that team's roster. Drop it by exact id set.
    arrays = [a for a in arrays if sorted(a[2]) != team_ids]
    chosen, i = [], 0
    for size in wanted_sizes:
        while i < len(arrays) and arrays[i][1] - 1 != size:
            i += 1
        if i == len(arrays):
            raise CodecError(f"no roster array of size {size} left ({len(chosen)}/{len(wanted_sizes)} teams matched)")
        chosen.append(arrays[i])
        i += 1
    return counts, chosen


def _assign_rostered(data, rostered, counts, chosen):
    by_team = {t: sorted(a[2]) for t, a in zip(sorted(counts), chosen)}
    ids = sorted(v for a in chosen for v in a[2])
    if len(ids) != len(rostered) or len(set(ids)) != len(ids):
        raise CodecError(f"roster arrays hold {len(ids)} ids for {len(rostered)} rostered players")
    # Per team, in file order. A global zip needed record order to match id order across the league,
    # which broke the day the AI signed eighty free agents in one week.
    cursor = {t: 0 for t in by_team}
    for p in rostered:
        pool = by_team[p.team]
        k = cursor[p.team]
        if k >= len(pool):
            raise CodecError(f"team {p.team} has {len(pool)} ids in its roster array but more rostered records")
        p.id, p.id_source = pool[k], ID_FROM_ROSTER
        cursor[p.team] = k + 1
    # A whole team scoring zero against its own markers means the wrong array was picked, which would
    # silently edit the wrong players. One disagreement means nothing.
    for t, pool in by_team.items():
        mine = [p for p in rostered if p.team == t]
        if len(mine) >= MARKER_MIN_TEAM and not any(has_id_marker(data, p, p.id) for p in mine):
            raise CodecError(f"team {t}'s {len(mine)} players were all assigned ids that their own records "
                             f"do not carry ({pool[:4]}...) - that array is not this team's roster")
    return ids


def _assign_loose(data, players, taken):
    for i, p in enumerate(players):
        if p.id:
            continue
        lo = max((q.id for q in players[:i] if q.id), default=0)
        hi = min((q.id for q in players[i + 1:] if q.id), default=lo + 1000)
        found, source = None, ID_FROM_MARKER
        for at in range(p.S - MARKER_SCAN_BYTES, p.S - 2, 2):
            a, b = struct.unpack_from("<2h", data, at)
            if a == b and lo < a < hi and a not in taken:
                found = a
        if found is None:
            found = next((v for v in range(lo + 1, hi) if v not in taken), None)
            source = ID_INFERRED
        if found is None:
            raise CodecError(f"no id left for {p.name}: the gap between {lo} and {hi} is full. "
                             "The roster arrays are probably not the ones this file uses.")
        p.id, p.id_source = found, source
        taken.add(found)


def assign_ids(data, players, override=None):
    """Player ids are stored at no fixed offset. Rostered ones come from the team roster arrays (records
    ascend by id, arrays ascend by team id, each record's Team picks its array); free agents and draft
    players use their own (id, id) marker, bounded by neighbours, else any free number between them."""
    if not players:
        return {}
    if override and len(override) == len(players):
        for p, (pid, source) in zip(players, override):
            p.id, p.id_source = pid, source
        return {p.id: p for p in players}
    rostered = [p for p in players if p.team >= 1]
    counts, chosen = _team_arrays(data, players, rostered)
    ids = _assign_rostered(data, rostered, counts, chosen)
    _assign_loose(data, players, set(ids))
    return {p.id: p for p in players}
