import struct

from .binary import u16

ROSTER_MIN, ROSTER_MAX = 2, 40


def scan_roster_arrays(data, limit, distinct_positive_ids=True):
    """VB6 `01 00 | int32 n | int32 0` arrays before `limit`: (offset, n, ids after the leading 0)."""
    found = []
    q = data.find(b"\x01\x00", 0, limit)
    while q != -1:
        if data[q + 4:q + 10] == b"\0" * 6:
            n = u16(data, q + 2)
            if ROSTER_MIN <= n <= ROSTER_MAX:
                values = struct.unpack_from(f"<{n}h", data, q + 10)
                if values[0] == 0 and (not distinct_positive_ids or _looks_like_roster(values, n)):
                    found.append((q, n, list(values[1:])))
        q = data.find(b"\x01\x00", q + 1, limit)
    return found


def _looks_like_roster(values, n):
    return all(0 < v < 30000 for v in values[1:]) and len(set(values[1:])) == n - 1
