import re
import struct

from .binary import i16, read_string, skip_strings
from .constants import FRESH_PRECEDER, POT_OFFSET, RATING_MAX
from .errors import CodecError
from .player import Player, read_values

NAME_PATTERN = re.compile(rb"[\x03-\x30]\x00[^\x00-\x1f\x7f]{3,48}")
VB6_ARRAY_HEADER = bytes([1, 0, 2, 0, 0, 0, 0, 0, 0, 0])  # dims=1, count=2, lbound=0


def name_triples(data):
    triples = []
    for match in NAME_PATTERN.finditer(data):
        at = match.start()
        try:
            full, a = read_string(data, at)
            first, b = read_string(data, a)
            last, c = read_string(data, b)
        except (struct.error, UnicodeDecodeError):
            continue
        if first and last and full == f"{first} {last}":
            triples.append((at, full, first, last, c))
    return triples


def _ratings_plausible(data, q):
    current = struct.unpack_from("<18h", data, q)
    if not any(current) or not all(0 <= v <= RATING_MAX for v in current):
        return False
    if not 0 <= i16(data, q + 36) <= RATING_MAX:
        return False
    return all(0 <= v <= RATING_MAX for v in struct.unpack_from("<12h", data, q + POT_OFFSET))


def _preceded_by_fresh_block(data, q):
    return data[q - 52:q] == FRESH_PRECEDER


def _preceded_by_archive_row(data, q):
    # once a season has been played the zero run is replaced by [season, 18 ratings, height, weight]
    return (1900 <= i16(data, q - 42) <= 2100 and 55 <= i16(data, q - 4) <= 100
            and 100 <= i16(data, q - 2) <= 400
            and all(0 <= v <= RATING_MAX for v in struct.unpack_from("<18h", data, q - 40)))


def find_ratings(data, start, stop):
    for q in range(max(start, 52), min(stop, len(data) - POT_OFFSET - 24)):
        if _ratings_plausible(data, q) and (_preceded_by_fresh_block(data, q)
                                            or _preceded_by_archive_row(data, q)):
            yield q


def find_team_anchor(data, e, r):
    # T1 sits between two count-2 array headers (one at T1-20, one at T1+2)
    hits = [q for q in range(e + 84, r)
            if data[q - 20:q - 10] == VB6_ARRAY_HEADER and data[q + 2:q + 12] == VB6_ARRAY_HEADER]
    if len(hits) != 1:
        raise CodecError(f"record at {e}: {len(hits)} team-field anchors")
    return hits[0]


def parse_records(data):
    triples = name_triples(data)
    players = []
    for i, (s, full, first, last, after_names) in enumerate(triples):
        _, bio_at = read_string(data, after_names)  # nickname
        e = skip_strings(data, bio_at + 12, 4)
        stop = triples[i + 1][0] if i + 1 < len(triples) else len(data)
        # a record counts only when ratings and team anchors both line up, which also drops
        # name triples that belong to staff, awards or news
        for r in find_ratings(data, e, stop):
            try:
                t1 = find_team_anchor(data, e, r)
            except CodecError:
                continue
            player = Player(S=s, E=e, R=r, bio_at=bio_at, name=full, first=first, last=last, T1=t1)
            read_values(data, player)
            players.append(player)
            break
    return players
