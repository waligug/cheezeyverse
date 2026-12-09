import struct

SEASON_DAY_TAIL = struct.pack("<4h", -1, -1, -1, 0)


def find_season_day(data, limit=None):
    """(day, year) the save sits on, or None unless exactly one match.

    No fixed offset (it moved 52026 -> 51958 across runs). Found by shape: 32 zero bytes, day, year,
    then -1 -1 -1 0. Exactly one match in all 69 prep backups plus college and pro. Day 1 is the first
    preseason day and restarts each season."""
    stop = min(limit or len(data), len(data))
    hits = []
    i = data.find(SEASON_DAY_TAIL, 36)
    while i != -1 and i < stop:
        at = i - 4
        if at >= 32 and data[at - 32:at] == bytes(32):
            day, year = struct.unpack_from("<2h", data, at)
            if 1 <= day <= 400 and 1900 <= year <= 2200:
                hits.append((day, year))
        i = data.find(SEASON_DAY_TAIL, i + 1)
    return hits[0] if len(hits) == 1 else None
