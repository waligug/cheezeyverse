import struct
from dataclasses import dataclass, field

from .constants import (BIO_INTS, E_FIELDS, POT_OFFSET, POTENTIALS, RATINGS, TEAM2_FROM_T1)
from .contracts import read_contract

ID_FROM_ROSTER = "roster"
ID_FROM_MARKER = "marker"
ID_INFERRED = "inferred"  # picked from a free number between neighbours; not safe to sign


@dataclass
class Player:
    S: int
    E: int
    R: int
    bio_at: int
    name: str
    first: str
    last: str
    T1: int = 0
    id: int = 0
    id_source: str = ""
    values: dict = field(default_factory=dict)
    contract: list = field(default_factory=list)

    @property
    def dob(self):
        v = self.values
        return f'{v["BirthMonth"]}/{v["BirthDay"]}/{v["BirthYear"]}'

    @property
    def team(self):
        return self.values["Team"]


def field_offsets(p):
    offsets = {name: p.bio_at + 2 * i for i, name in enumerate(BIO_INTS) if not name.startswith("_")}
    offsets.update({name: p.E + off for name, off in E_FIELDS.items()})
    offsets.update({"Team1": p.T1, "Team2": p.T1 + TEAM2_FROM_T1})
    offsets.update({name: p.R + 2 * i for i, name in enumerate(RATINGS)})
    offsets.update({name: p.R + POT_OFFSET + 2 * i for i, name in enumerate(POTENTIALS)})
    return offsets


def read_values(data, p):
    p.values = {k: struct.unpack_from("<h", data, at)[0] for k, at in field_offsets(p).items()}
    p.contract = read_contract(data, p)
