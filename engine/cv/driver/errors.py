class DriverError(Exception):
    pass


class OffseasonReached(DriverError):
    """END SEASON was read on screen; SIM DAY no longer exists."""


class SeasonBoundary(DriverError):
    """A request would cross the end of the regular season. Nothing was clicked."""


class WrongLeague(DriverError):
    """The league loaded in the game is not the one the caller meant to act on."""


class LockNotHeld(DriverError):
    pass
