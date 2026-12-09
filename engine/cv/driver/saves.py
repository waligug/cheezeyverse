"""Save folders on disk: ordering as the Load Career list shows it, and file marks."""
from __future__ import annotations

import struct
from pathlib import Path

from . import screens
from .errors import DriverError


def save_time(folder: Path) -> float | None:
    """The game's own Last Save value: saveinfo.dat is two little-endian doubles, day fraction then
    date serial from 1899-12-30. Sort order of the Load list comes from this, NOT from league.dat's
    mtime (the codec rewrites that without the game knowing, which once loaded the wrong league).
    None when unreadable, because a guessed position shifts every row below it."""
    try:
        frac, serial = struct.unpack_from("<2d", (Path(folder) / "saveinfo.dat").read_bytes(), 0)
    except (OSError, struct.error):
        return None
    value = serial + frac
    return None if value != value else value


def _save_dirs(leaguedata: Path):
    return [d for d in sorted(Path(leaguedata).iterdir()) if (d / "league.dat").exists()]


def save_rows(leaguedata: Path) -> list[str]:
    """Save names in Load-list order: newest first; unreadable ones last so refusal names them."""
    rows, unreadable = [], []
    for d in _save_dirs(leaguedata):
        t = save_time(d)
        (unreadable if t is None else rows).append((t, d.name))
    rows.sort(key=lambda r: r[0], reverse=True)
    return [n for _, n in rows] + sorted(n for _, n in unreadable)


def ambiguous_saves(leaguedata: Path) -> dict[str, str]:
    """Saves whose row cannot be trusted. Copying a save folder copies saveinfo.dat, so a clone ties
    with its original at once. Reported per save: a tie elsewhere cannot move a third save's row."""
    times, bad = {}, {}
    for d in _save_dirs(leaguedata):
        t = save_time(d)
        if t is None:
            bad[d.name] = "its saveinfo.dat could not be read"
        else:
            times.setdefault(t, []).append(d.name)
    for names in times.values():
        if len(names) > 1:
            for n in names:
                bad[n] = f"it reports the same save time as {', '.join(sorted(set(names) - {n}))}"
    return bad


def row_for(leaguedata: Path, name: str) -> int:
    rows = save_rows(leaguedata)
    if name not in rows:
        raise DriverError(f"no save named {name!r} (have {rows})")
    why = ambiguous_saves(leaguedata).get(name)
    if why:
        raise DriverError(f"refusing to load {name!r}: {why}, so its row in the load list is a guess")
    row = rows.index(name)
    if row >= screens.LOAD_ROWS_VISIBLE:
        # A VB6 grid keeps its previous selection when a click lands on blank space, so LOAD would
        # silently load whatever was selected before.
        raise DriverError(f"{name!r} is row {row}, past the {screens.LOAD_ROWS_VISIBLE} rows that "
                          "can be clicked without scrolling; remove old saves from leaguedata")
    return row


def file_mark(path) -> tuple[float, int] | None:
    p = Path(path)
    if not p.exists():
        return None
    s = p.stat()
    return (s.st_mtime, s.st_size)


def league_marks(leaguedata: Path) -> dict[str, tuple[float, int] | None]:
    return {d.name: file_mark(d / "league.dat") for d in _save_dirs(leaguedata)}
