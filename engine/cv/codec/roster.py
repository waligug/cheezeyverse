import struct

from .binary import encode_string, skip_strings, valid_name_part
from .constants import DEPTH_SLOTS, LINEUP_SLOTS, POTENTIALS, RATINGS
from .contracts import SIGNING_YEARS, ensure_paid
from .errors import CodecError
from .guards import require_safe_depth_write
from .player import ID_INFERRED


def _replace_ids(data, start, count, old, new):
    for k in range(count):
        at = start + 2 * k
        if struct.unpack_from("<h", data, at)[0] == old:
            struct.pack_into("<h", data, at, new)


def _lineup(data, info):
    return list(struct.unpack_from(f"<{LINEUP_SLOTS}h", data, info["lineup_at"]))


def _write_lineup(data, info, lineup):
    struct.pack_into(f"<{LINEUP_SLOTS}h", data, info["lineup_at"], *lineup)


def _depth(data, block):
    return list(struct.unpack_from(f"<{DEPTH_SLOTS}h", data, block + 2))


def _bump_roster_count(data, info, delta):
    at = info["roster_at"] - 12 + 2
    struct.pack_into("<i", data, at, struct.unpack_from("<i", data, at)[0] + delta)


def swap_teams(league, a, b):
    ta, tb = a.team, b.team
    if ta < 1 or tb < 1 or ta == tb:
        raise CodecError(f"swap needs two rostered players on different teams (got {ta}, {tb})")
    teams = league.teams()
    data = league.data
    for team, old, new in ((ta, a.id, b.id), (tb, b.id, a.id)):
        info = teams[team]
        _replace_ids(data, info["roster_at"], info["size"], old, new)
        _replace_ids(data, info["lineup_at"], LINEUP_SLOTS, old, new)
        for block in info["depth_at"]:
            _replace_ids(data, block + 2, DEPTH_SLOTS, old, new)
    for name in ("Team", "Team1", "Team2"):
        league.set(a, name, tb)
        league.set(b, name, ta)


def rename_many(league, changes):
    edits = []
    for player, first, last in changes:
        for part in (first, last):
            if not valid_name_part(part):
                raise CodecError(f"unusable name part {part!r}")
        end = skip_strings(league.data, player.S, 3)
        value = b"".join(encode_string(s) for s in (f"{first} {last}", first, last))
        edits.append((player.S, end - player.S, value))
    league.apply_edits(edits)


IDENTITY = ("Height", "Weight", "BirthMonth", "BirthDay", "BirthYear", "Position", "Exp", *RATINGS, *POTENTIALS)


def swap_identity(league, a, b):
    """Trade names, bio and ratings between two records without touching rosters or depth charts."""
    ida, idb = a.id, b.id
    va, vb = ({k: p.values[k] for k in IDENTITY} for p in (a, b))
    rename_many(league, [(a, b.first, b.last), (b, a.first, a.last)])
    a, b = league.by_id[ida], league.by_id[idb]
    for name in IDENTITY:
        league.set(a, name, vb[name])
        league.set(b, name, va[name])
    return a, b


def release_many(league, players):
    players = list(players)
    teams = {p.team for p in players}
    if not players:
        return
    if len(teams) != 1 or next(iter(teams)) < 1:
        raise CodecError("release_many needs rostered players from one team")
    release_groups(league, {next(iter(teams)): players})


def release_groups(league, groups):
    """Free agents the listed players. Depth minutes go to the most-used teammate in each block, the
    lineup is compacted, Team and Team1 become -1 and Team2 keeps the former team, as the game does."""
    require_safe_depth_write(league, "release players")
    groups = {int(t): list(ps) for t, ps in groups.items() if ps}
    if not groups:
        return
    infos = league.teams()
    data = league.data
    edits = []
    for team, players in groups.items():
        if team < 1 or any(p.team != team for p in players):
            raise CodecError("release_groups contains a player on the wrong team")
        info = infos[team]
        remove = {p.id for p in players}
        current = struct.unpack_from(f"<{info['size']}h", data, info["roster_at"])
        others = [i for i in current if i not in remove]
        if not others:
            raise CodecError(f"team {team} would be empty")
        for block in info["depth_at"]:
            values = _depth(data, block)
            used = [v for v in values if v and v not in remove]
            sub = max(set(used), key=used.count) if used else others[0]
            struct.pack_into(f"<{DEPTH_SLOTS}h", data, block + 2, *[sub if v in remove else v for v in values])
        kept = [v for v in _lineup(data, info) if v not in remove]
        _write_lineup(data, info, kept + [0] * (LINEUP_SLOTS - len(kept)))
        for p in players:
            league.set(p, "Team", -1)
            league.set(p, "Team1", -1)
        _bump_roster_count(data, info, -len(remove))
        edits.append((info["roster_at"], 2 * info["size"], struct.pack(f"<{len(others)}h", *others)))
    league.apply_edits(edits)


def _dress_new_signing(league, info, player, minutes):
    # a signed player never appears in a box score unless he also takes the depth minutes of the
    # least-used man at his position (depth block k holds position k+1)
    data = league.data
    lineup = _lineup(data, info)
    block = info["depth_at"][player.values["Position"] - 1]
    used = [v for v in _depth(data, block) if v]
    weakest = min(set(used), key=used.count) if used else None
    if minutes and weakest is not None:
        _replace_ids(data, block + 2, DEPTH_SLOTS, weakest, player.id)
    if 0 in lineup:  # the 14-slot lineup is the active list; outside it a player dresses as Inactive
        lineup[lineup.index(0)] = player.id
    elif minutes and weakest in lineup:
        lineup[lineup.index(weakest)] = player.id
    _write_lineup(data, info, lineup)


def sign_many(league, assignments, minutes=True, years=SIGNING_YEARS):
    """Put free agents or draft-pool players on teams; each is paid (the game releases the unpaid on load)."""
    require_safe_depth_write(league, "sign players")
    assignments = list(assignments)
    if not assignments:
        return
    teams = league.teams()
    added = {}
    for player, team in assignments:
        if player.team >= 1:
            raise CodecError(f"{player.name} is already on team {player.team}")
        if player.id_source == ID_INFERRED:
            raise CodecError(f"{player.name}: id {player.id} was inferred from a gap, not read; "
                             "refusing to put it on a roster")
        if team not in teams:
            raise CodecError(f"no team {team} in this save")
        info = teams[team]
        _dress_new_signing(league, info, player, minutes)
        for name in ("Team", "Team1", "Team2"):
            league.set(player, name, team)
        if minutes:
            league.set(player, "Inactive", 0)
        ensure_paid(league.data, player, years)
        added.setdefault(team, []).append(player.id)
    edits = []
    for team, ids in added.items():
        info = teams[team]
        _bump_roster_count(league.data, info, len(ids))
        edits.append((info["roster_at"] + 2 * info["size"], 0, struct.pack(f"<{len(ids)}h", *ids)))
    league.apply_edits(edits)


def dress(league, player, take_minutes_from_weakest=True):
    """Put an already-rostered player in the lineup and on the depth chart. A reserve slot is built
    unused (floor ratings, no minutes); a character claiming it must be dressed or never plays."""
    require_safe_depth_write(league, "dress a player")
    if player.team < 1:
        raise CodecError(f"{player.name} is not on a team")
    info = league.teams()[player.team]
    data = league.data
    changed = False
    if player.values.get("Inactive") != 0:
        league.set(player, "Inactive", 0)
        changed = True
    lineup = _lineup(data, info)
    if player.id not in lineup:
        if 0 in lineup:
            lineup[lineup.index(0)] = player.id
            changed = True
        _write_lineup(data, info, lineup)
    block = info["depth_at"][player.values["Position"] - 1]
    values = _depth(data, block)
    used = [v for v in values if v]
    if player.id not in used and take_minutes_from_weakest and used:
        weakest = min(set(used), key=used.count)
        share = [i for i, v in enumerate(values) if v == weakest]
        # half of his slots, not all: a rotation spot is the story, replacing somebody outright is not
        for i in share[:max(1, len(share) // 2)]:
            struct.pack_into("<h", data, block + 2 + 2 * i, player.id)
        changed = True
    return changed
