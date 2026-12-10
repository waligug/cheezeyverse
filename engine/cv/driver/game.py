"""The driver the runner uses: one object that owns the game window and refuses unsafe actions."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from . import loadsave, phases, screens, simdays
from .errors import DriverError, LockNotHeld, SeasonBoundary, WrongLeague
from .htmlexport import export_html
from .saves import league_marks
from .waits import CLOCK

PHASES = ("preseason", "regular", "playoffs", "offseason")


class Game:
    def __init__(self, surface, leaguedata: Path, lock_held: Callable[[], bool], log=print):
        self.surface = surface
        self.leaguedata = Path(leaguedata)
        self._lock_held = lock_held
        self.log = log
        self.active: str | None = None

    @classmethod
    def for_windows(cls, game_dir: Path, leaguedata: Path, lock_held, log=print) -> "Game":
        from .win import WinSurface
        return cls(WinSurface(game_dir), leaguedata, lock_held, log)

    def _need_lock(self) -> None:
        if not self._lock_held():
            raise LockNotHeld("the save lock is not held; refusing to touch the game")

    def healthy(self) -> bool:
        """Safe to keep using across leagues or runs: running, responsive, nothing open over it."""
        s = self.surface
        try:
            return (s.attached() and not s.window_hung() and not s.message_boxes()
                    and s.runtime_error() is None)
        except Exception:
            return False

    def ensure_running(self) -> None:
        self._need_lock()
        if self.healthy():
            return
        if self.surface.is_running():
            self.surface.kill()
        self.active = None
        self.surface.launch()

    def verify_active(self, expected: str) -> None:
        """Every action on a league checks it is the one loaded. The title check only fires when the
        caption names a different known save (what the caption shows is checked on SERVERPC)."""
        if self.active != expected:
            raise WrongLeague(f"expected {expected!r} to be loaded, driver has {self.active!r}")
        title = self.surface.window_title()
        others = [d.name for d in self.leaguedata.iterdir()
                  if d.name != expected and d.name in title]
        if others and expected not in title:
            raise WrongLeague(f"the window says {others}, expected {expected!r}")

    def load(self, save_name: str) -> None:
        self._need_lock()
        self.ensure_running()
        if self.active == save_name and self.healthy():
            self.log(f"{save_name} is already loaded")
            return
        self.active = None
        loadsave.load_by_name(self.surface, self.leaguedata, save_name)
        self.active = save_name
        self.verify_active(save_name)
        self.log(f"loaded {save_name}")

    def run_phase(self, kind: str, days: int = 0, days_left: int | None = None, on_day=None,
                  league: str | None = None) -> int:
        """One phase step on the loaded league. `regular` needs days_left (never click blind past
        the regular-season end); an unknown count is refused, not guessed. `offseason` needs the league
        key (prep, college, pro): each has its own step list."""
        self._need_lock()
        if self.active is None:
            raise WrongLeague("no league is loaded")
        self.verify_active(self.active)
        if kind == "preseason":
            watch = phases.sim_preseason(self.surface)
            self.log(f"preseason simmed in {watch.seconds}s ({watch.date_changes} date changes)")
            return 0
        if kind == "regular":
            if days_left is None:
                raise SeasonBoundary("regular-season days left is unknown; refusing to sim blind")
            return simdays.sim_days(self.surface, days, days_left=days_left, on_day=on_day)
        if kind == "playoffs":
            return phases.sim_playoffs(self.surface, on_day=on_day)
        if kind == "offseason":
            return len(phases.run_offseason(self.surface, league, self.log))
        raise DriverError(f"unknown phase {kind!r}; expected one of {PHASES}")

    def save(self) -> Path:
        """SAVE the loaded league, then prove the write: its league.dat moved and no other save's did.
        A sim exits without saving, so an unproven save means the work is only in memory."""
        self._need_lock()
        name = self.active
        if name is None:
            raise WrongLeague("no league is loaded")
        self.verify_active(name)
        target = self.leaguedata / name / "league.dat"
        before = league_marks(self.leaguedata)
        loadsave.save_current(self.surface, target)
        after = league_marks(self.leaguedata)
        if after.get(name) == before.get(name):
            raise DriverError(f"save of {name} reported done but league.dat did not change")
        touched = [k for k in after if k != name and after[k] != before.get(k)]
        if touched:
            raise WrongLeague(f"saving {name} changed {touched}; stopping")
        self.log(f"saved {name}")
        return target

    def export_html(self) -> Path:
        self._need_lock()
        name = self.active
        if name is None:
            raise WrongLeague("no league is loaded")
        self.verify_active(name)
        return export_html(self.surface, self.leaguedata / name / "html")

    def close(self, force: bool = False) -> None:
        """Close without saving. Never raises: closing is the whole job, and the quit confirmation
        does not always appear."""
        self.active = None
        s = self.surface
        if not s.is_running():
            return
        if not force:
            try:
                s.click(screens.TOP_EXIT, 2)
                try:
                    s.dismiss_message("Fast Break Pro Basketball 3", button="No", timeout=15)
                except DriverError:
                    s.dismiss_all()
                end = CLOCK.monotonic() + 30
                while s.is_running() and CLOCK.monotonic() < end:
                    CLOCK.sleep(0.5)
            except Exception:
                pass
        if s.is_running():
            s.kill()
