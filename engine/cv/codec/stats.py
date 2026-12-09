import struct

from .constants import ARCHIVE_ROW_BYTES, RATINGS
from .binary import i16

# Per-season STATS row, int32 on a 4-byte stride, offsets from the row's Minutes field. Field order was
# matched against the MDB for one pro season (58 games, 1785 points). Where a row starts and how rows map
# to seasons is NOT confirmed, so nothing here finds rows; read_stats_row needs an anchor from the caller.
# Games and GamesStarted sit just before Minutes as int16 and are not read. PlusMinus was not matched.
STATS_FIELDS = {"Minutes": 0, "FGM": 4, "FGA": 8, "FTM": 28, "FTA": 32, "3PM": 36, "3PA": 40, "OReb": 44,
                "Rebounds": 52, "Assists": 56, "Steals": 60, "Blocks": 64, "Turnovers": 68, "Points": 72,
                "Fouls": 76, "DoubleDoubles": 88, "TripleDoubles": 92}
STATS_ROW_SPAN = 96


def read_stats_row(data, minutes_at):
    if minutes_at < 0 or minutes_at + STATS_ROW_SPAN > len(data):
        return None
    return {name: struct.unpack_from("<i", data, minutes_at + off)[0] for name, off in STATS_FIELDS.items()}


def archive_rows(data, player):
    """Per-season rows [season, 18 ratings, height, weight] (42 bytes) walking back from R, oldest first."""
    rows, at = [], player.R - ARCHIVE_ROW_BYTES
    while at >= player.E and 1900 <= i16(data, at) <= 2100:
        ratings = struct.unpack_from("<18h", data, at + 2)
        rows.append({"season": i16(data, at), "ratings": dict(zip(RATINGS, ratings)),
                     "height": i16(data, at + 38), "weight": i16(data, at + 40)})
        at -= ARCHIVE_ROW_BYTES
    rows.reverse()
    return rows
