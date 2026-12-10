import contextlib

from .constants import LARGE_LEAGUE_TEAMS
from .errors import CodecError

_rehearsed = False


@contextlib.contextmanager
def rehearsed_writes():
    global _rehearsed
    previous, _rehearsed = _rehearsed, True
    try:
        yield
    finally:
        _rehearsed = previous


def depth_writes_allowed(league):
    return _rehearsed or len(league.teams()) < LARGE_LEAGUE_TEAMS


def require_safe_depth_write(league, what):
    # On 2026-09-23 two depth/lineup writes left the 20-team pro save unloadable (Run-time error 9),
    # one of them at an exact 1.000 score, so location certainty alone never proved a write safe.
    # Prep and college (16 teams) take the same writes fine.
    teams = league.teams()
    if len(teams) >= LARGE_LEAGUE_TEAMS and not _rehearsed:
        raise CodecError(f"refusing to {what} on a {len(teams)}-team save: codec writes to "
                         "its depth charts have twice left it unloadable (2026-09-23)")
