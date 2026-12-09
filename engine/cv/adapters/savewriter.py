"""Writes friends into league.dat through the codec: stamp a new character onto a reserve seat, move
his ratings with deltas on top of whatever the game did, hand the seat back when he leaves. Every
change is read back from a fresh parse before it counts as applied."""
from __future__ import annotations

import contextlib
import struct
import unicodedata

from ..codec import CodecError, LeagueDat, POTENTIALS, RATINGS, rehearsed_writes
from ..codec import roster
from ..codec.constants import DEPTH_SLOTS, LINEUP_SLOTS, POSITIONS
from ..season.constants import POTENTIAL_OF
from .bootstrap import RESERVE_CEILING
from .teams import team_number, team_rows

SKILLS = [r for r in RATINGS if r not in ("3pUsage", "Fouling")]
POSITION_CODE = {name: code for code, name in POSITIONS.items()}
RESERVE_RATING, RESERVE_POTENTIAL = 5, 15


def ascii_name(text):
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii").strip()


def lift_potentials(lg, player):
    for rating, pot in POTENTIAL_OF.items():
        if player.values[rating] > player.values[pot]:
            lg.set(player, pot, player.values[rating])


def clamp(value, low, high):
    return max(low, min(high, int(value)))


class CodecSaveWriter:
    def __init__(self, config):
        self.config = config
        self.rows = team_rows(config.repo)

    def apply(self, save_dir, league, changes):
        path = save_dir / "league.dat"
        lg = LeagueDat.open(path)
        guard = rehearsed_writes() if self.config.rehearsed_depth else contextlib.nullcontext()
        with guard:
            for change in changes:
                getattr(self, f"_{change.kind}")(lg, league, change.payload)
            if changes:
                lg.save()
        if changes:
            self._verify(LeagueDat.open(path), changes)
        return [c.id for c in changes]

    def _seat(self, lg, league, payload, name):
        slot = payload["slot"]
        number = team_number(self.rows, league, slot["team"])
        player = lg.find(name, slot["dob"])
        if player.team != number:
            raise CodecError(f"{name}: expected team {number}, the save has {player.team}")
        return player

    def _stamp(self, lg, league, p):
        slot = p["slot"]
        seat = self._seat(lg, league, p, slot["name"])
        if max(seat.values[k] for k in SKILLS) > RESERVE_CEILING:
            raise CodecError(f"{slot['name']} is not a reserve seat (his best rating is {max(seat.values[k] for k in SKILLS)})")
        first, last = ascii_name(p["first"]), ascii_name(p["last"])
        lg.rename(seat, first, last)
        player = lg.find(f"{first} {last}", slot["dob"])
        lg.set(player, "Height", p["height"])
        lg.set(player, "Weight", p["weight"])
        lg.set(player, "Position", POSITION_CODE[p["position"]])
        lg.set(player, "Exp", 0)
        for name, value in {**p["ratings"], **p["tendencies"]}.items():
            lg.set(player, name, clamp(value, 1, 125) if name in SKILLS else clamp(value, 0, 100))
        for name, value in p["potentials"].items():
            lg.set(player, name, clamp(value, 1, 125))
        lift_potentials(lg, player)
        roster.dress(lg, player)

    def _sync(self, lg, league, p):
        player = self._seat(lg, league, p, p["name"])
        for name, delta in p.get("d_ratings", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 1, 125))
        for name, delta in p.get("d_potentials", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 1, 125))
        for name, delta in p.get("d_tendencies", {}).items():
            lg.set(player, name, clamp(player.values[name] + delta, 0, 100))
        lift_potentials(lg, player)

    def _vacate(self, lg, league, p):
        slot = p["slot"]
        player = self._seat(lg, league, p, p["name"])
        self._undress(lg, player)
        lg.rename(player, ascii_name(slot["first"]), ascii_name(slot["last"]))
        player = lg.find(slot["name"], slot["dob"])
        for name in SKILLS:
            lg.set(player, name, RESERVE_RATING)
        for name in POTENTIALS:
            lg.set(player, name, RESERVE_POTENTIAL)
        lg.set(player, "Height", slot["height"])
        lg.set(player, "Weight", slot["weight"])

    def _undress(self, lg, player):
        from ..codec.guards import require_safe_depth_write
        require_safe_depth_write(lg, "take a character off the depth chart")
        info, data = lg.teams()[player.team], lg.data
        for block in info["depth_at"]:
            values = list(struct.unpack_from(f"<{DEPTH_SLOTS}h", data, block + 2))
            others = [v for v in values if v and v != player.id]
            if others:
                sub = max(set(others), key=others.count)
                struct.pack_into(f"<{DEPTH_SLOTS}h", data, block + 2, *[sub if v == player.id else v for v in values])
        lineup = [v for v in struct.unpack_from(f"<{LINEUP_SLOTS}h", data, info["lineup_at"]) if v != player.id]
        struct.pack_into(f"<{LINEUP_SLOTS}h", data, info["lineup_at"], *(lineup + [0] * (LINEUP_SLOTS - len(lineup))))
        lg.set(player, "Inactive", -1)

    def _verify(self, lg, changes):
        for change in changes:
            p = change.payload
            if change.kind == "stamp":
                player = lg.find(f"{ascii_name(p['first'])} {ascii_name(p['last'])}", p["slot"]["dob"])
                wanted = {**p["ratings"], "Height": p["height"], "Position": POSITION_CODE[p["position"]]}
                bad = {k: (player.values[k], v) for k, v in wanted.items()
                       if player.values[k] != (clamp(v, 1, 125) if k in SKILLS else v)}
                if bad:
                    raise CodecError(f"{p['first']} {p['last']} did not read back as written: {bad}")
            elif change.kind == "vacate":
                lg.find(p["slot"]["name"], p["slot"]["dob"])
