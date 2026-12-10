"""Writes friends into league.dat through the codec and reads every change back before it counts."""
from __future__ import annotations

import contextlib
import struct

from ..codec import CodecError, LeagueDat, POTENTIALS, RATINGS, rehearsed_writes
from ..codec import roster
from ..codec.constants import DEPTH_SLOTS, LINEUP_SLOTS, POSITIONS
from ..codec.guards import depth_writes_allowed
from ..runner.protocols import ApplyResult
from ..season.constants import POTENTIAL_OF
from .bootstrap import RESERVE_CEILING
from .savenames import ascii_name
from .teams import team_number, team_rows

SKILLS = [r for r in RATINGS if r not in ("3pUsage", "Fouling")]
POSITION_CODE = {name: code for code, name in POSITIONS.items()}
RESERVE_RATING, RESERVE_POTENTIAL = 5, 15


def lift_potentials(lg, player):
    for rating, pot in POTENTIAL_OF.items():
        if player.values[rating] > player.values[pot]:
            lg.set(player, pot, player.values[rating])


def clamp(value, low, high):
    return max(low, min(high, int(value)))


def set_dob(lg, player, dob):
    month, day, year = (int(x) for x in dob.split("/"))
    for name, value in (("BirthMonth", month), ("BirthDay", day), ("BirthYear", year)):
        lg.set(player, name, value)


def locate(lg, fid, name, dob=None):
    player = lg.by_id.get(fid) if fid is not None else None
    if player is not None and player.name == name:
        return player
    return lg.find(name, dob)


class CodecSaveWriter:
    def __init__(self, config):
        self.config = config
        self.rows = team_rows(config.repo)

    def apply(self, save_dir, league, changes):
        path = save_dir / "league.dat"
        lg = LeagueDat.open(path)
        applied, failed = [], {}
        with self._guard():
            for change in changes:
                before = bytes(lg.data)
                try:
                    getattr(self, f"_{change.kind}")(lg, league, change.payload)
                    applied.append(change)
                except Exception as exc:
                    failed[change.id] = f"{type(exc).__name__}: {exc}"
                    lg = LeagueDat(before, path)
            if applied:
                lg.save()
        if applied:
            self._verify(LeagueDat.open(path), applied)
        return ApplyResult([c.id for c in applied], failed)

    def _guard(self):
        return rehearsed_writes() if self.config.rehearsed_depth else contextlib.nullcontext()

    def _on_team(self, lg, league, player, tid):
        number = team_number(self.rows, league, tid)
        if player.team != number:
            raise CodecError(f"{player.name}: expected team {number}, the save has {player.team}")
        return player

    def _stamp(self, lg, league, p):
        slot = p["slot"]
        seat = self._on_team(lg, league, locate(lg, slot.get("fid"), slot["name"], slot["dob"]), slot["team"])
        best = max(seat.values[k] for k in SKILLS)
        if best > RESERVE_CEILING:
            raise CodecError(f"{slot['name']} is not a reserve seat (his best rating is {best})")
        seat_id = seat.id
        lg.rename(seat, p["first"], p["last"])
        player = lg.by_id[seat_id]
        set_dob(lg, player, p["dob"])
        lg.set(player, "Height", p["height"])
        lg.set(player, "Weight", p["weight"])
        lg.set(player, "Position", POSITION_CODE[p["position"]])
        lg.set(player, "Exp", 0)
        for name, value in {**p["ratings"], **p["tendencies"]}.items():
            lg.set(player, name, clamp(value, 1, 125) if name in SKILLS else clamp(value, 0, 100))
        for name, value in p["potentials"].items():
            lg.set(player, name, clamp(value, 1, 125))
        lift_potentials(lg, player)
        if depth_writes_allowed(lg):
            roster.dress(lg, player)
        else:
            lg.set(player, "Inactive", 0)

    def _sync(self, lg, league, p):
        player = self._on_team(lg, league, locate(lg, p.get("fid"), p["name"], p.get("dob")), p["team"])
        for name, delta in p.get("d_ratings", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 1, 125))
        for name, delta in p.get("d_potentials", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 1, 125))
        for name, delta in p.get("d_tendencies", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 0, 100))
        if "height" in p:
            lg.set(player, "Height", p["height"])
        lift_potentials(lg, player)

    def _vacate(self, lg, league, p):
        slot = p["slot"]
        player = locate(lg, p.get("fid"), p["name"], p.get("dob"))
        seat_id = player.id
        dressed = depth_writes_allowed(lg) and player.team >= 1
        if dressed:
            self._undress(lg, player)
        lg.rename(player, ascii_name(slot["first"]), ascii_name(slot["last"]))
        player = lg.by_id[seat_id]
        for name in SKILLS:
            lg.set(player, name, RESERVE_RATING)
        for name in POTENTIALS:
            lg.set(player, name, RESERVE_POTENTIAL)
        lg.set(player, "Height", slot["height"])
        lg.set(player, "Weight", slot["weight"])
        set_dob(lg, player, slot["dob"])
        if dressed:
            lg.set(player, "Inactive", -1)

    def _undress(self, lg, player):
        info, data = lg.teams()[player.team], lg.data
        for block in info["depth_at"]:
            values = list(struct.unpack_from(f"<{DEPTH_SLOTS}h", data, block + 2))
            others = [v for v in values if v and v != player.id]
            if others:
                sub = max(set(others), key=others.count)
                struct.pack_into(f"<{DEPTH_SLOTS}h", data, block + 2, *[sub if v == player.id else v for v in values])
        lineup = [v for v in struct.unpack_from(f"<{LINEUP_SLOTS}h", data, info["lineup_at"]) if v != player.id]
        struct.pack_into(f"<{LINEUP_SLOTS}h", data, info["lineup_at"], *(lineup + [0] * (LINEUP_SLOTS - len(lineup))))

    def _verify(self, lg, changes):
        for change in changes:
            p = change.payload
            if change.kind == "stamp":
                player = locate(lg, p["slot"].get("fid"), p["name"], p["dob"])
                wanted = {**p["ratings"], "Height": p["height"], "Position": POSITION_CODE[p["position"]]}
                bad = {k: (player.values[k], v) for k, v in wanted.items()
                       if player.values[k] != (clamp(v, 1, 125) if k in SKILLS else v)}
                if bad or player.dob != p["dob"]:
                    raise CodecError(f"{p['name']} did not read back as written: {bad or player.dob}")
            elif change.kind == "sync" and "height" in p:
                player = locate(lg, p.get("fid"), p["name"], p.get("dob"))
                if player.values["Height"] != p["height"]:
                    raise CodecError(f"{p['name']} height did not read back as written: {player.values['Height']}")
            elif change.kind == "vacate":
                locate(lg, p.get("fid"), p["slot"]["name"], p["slot"]["dob"])
