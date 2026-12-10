import struct
from pathlib import Path

from . import contracts, roster, stats
from .constants import POTENTIALS, RATING_MAX, RATINGS
from .errors import CodecError
from .ids import assign_ids
from .player import field_offsets
from .records import parse_records
from .season_day import find_season_day
from .teams import locate_teams


class LeagueDat:
    """An FBPB3 league.dat in memory. Edits are in place except rename/release/sign, which splice and re-parse."""

    def __init__(self, data, path=None):
        self.data = bytearray(data)
        self.path = Path(path) if path else None
        self.depth_score = 0.0
        self.players = []
        self.by_id = {}
        self._parse()

    @classmethod
    def open(cls, path):
        return cls(Path(path).read_bytes(), path)

    def _parse(self, id_override=None):
        self.players = parse_records(self.data)
        self.by_id = assign_ids(self.data, self.players, id_override)

    def reparse(self):
        self._parse([(p.id, p.id_source) for p in self.players])

    def splice(self, at, remove, insert=b""):
        # record order and count never change, so ids carry over by position
        self.data[at:at + remove] = insert
        self.reparse()

    def apply_edits(self, edits):
        for at, remove, value in sorted(edits, reverse=True):
            self.data[at:at + remove] = value
        if edits:
            self.reparse()

    def teams(self):
        teams, self.depth_score = locate_teams(self.data, self.players)
        return teams

    def season_day(self):
        return find_season_day(self.data, self.players[0].R if self.players else None)

    def find(self, name, dob=None):
        hits = [p for p in self.players if p.name == name and (dob is None or p.dob == dob)]
        if len(hits) != 1:
            raise CodecError(f"{len(hits)} players match {name!r} dob={dob!r}")
        return hits[0]

    def set(self, player, field_name, value):
        offsets = field_offsets(player)
        if field_name not in offsets:
            if str(field_name).startswith("Contract"):
                raise CodecError(f"{field_name} is a 32-bit salary; use set_contract(), because "
                                 "this writes int16 and would truncate it")
            raise CodecError(f"unknown field {field_name}")
        if (field_name in RATINGS or field_name in POTENTIALS) and not 0 <= value <= RATING_MAX:
            raise CodecError(f"{field_name}={value} out of range 0..{RATING_MAX}")
        struct.pack_into("<h", self.data, offsets[field_name], int(value))
        player.values[field_name] = int(value)

    def contract_of(self, player):
        return contracts.read_contract(self.data, player)

    def set_contract(self, player, salaries):
        return contracts.write_contract(self.data, player, salaries)

    def archive_rows(self, player):
        return stats.archive_rows(self.data, player)

    def swap_teams(self, a, b):
        roster.swap_teams(self, a, b)

    def rename(self, player, first, last):
        roster.rename_many(self, [(player, first, last)])

    def rename_many(self, changes):
        roster.rename_many(self, changes)

    def release(self, player):
        if player.team < 1:
            raise CodecError(f"{player.name} is not on a team ({player.team})")
        roster.release_groups(self, {player.team: [player]})

    def release_many(self, players):
        roster.release_many(self, players)

    def release_groups(self, groups):
        roster.release_groups(self, groups)

    def sign(self, player, team, minutes=True, years=contracts.SIGNING_YEARS):
        roster.sign_many(self, [(player, team)], minutes, years)

    def sign_many(self, assignments, minutes=True, years=contracts.SIGNING_YEARS):
        roster.sign_many(self, assignments, minutes, years)

    def swap_identity(self, a, b):
        return roster.swap_identity(self, a, b)

    def dress(self, player, take_minutes_from_weakest=True):
        return roster.dress(self, player, take_minutes_from_weakest)

    def save(self, backup_dir=None):
        from .io import save_league
        save_league(self, backup_dir)
