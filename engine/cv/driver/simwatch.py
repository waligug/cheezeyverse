"""When a sim is running and when it is over. Measured on SERVERPC: ~1.3 s after a multi-day click the button
at (910,651) reads STOP SIMMING (OCR "STOPSIMWNG"), the date box changes every 0.5-1 s and FBPB3 uses about
one core. No popup ever appears, so a popup check is never proof of finish."""
from __future__ import annotations

from dataclasses import dataclass

from . import screens
from .errors import DriverError, SimRunning, SimTimeout
from .ocr import close, normalize
from .waits import CLOCK

IDLE_CORES = 0.15
QUIET_DATE = 2.5
IDLE_HOLD = 2.0
DAY_IDLE_HOLD = 0.5
DAY_IDLE_LIMIT = 15
START_LIMIT = 10
POLL = 0.25
PRESEASON_LIMIT = 180
SIM_MONTH_LIMIT = 300
SIM_TO_PLAYOFFS_LIMIT = 600


class ProcessCpu:
    """Cores a process used since the previous call. The first call, or a new pid, reads as busy."""

    def __init__(self, pid_source, cpu_seconds=None):
        self.pid_source = pid_source
        self.cpu_seconds = cpu_seconds or psutil_seconds()
        self._last = None

    def cores(self) -> float:
        pid = self.pid_source()
        used, now = self.cpu_seconds(pid), CLOCK.monotonic()
        last, self._last = self._last, (pid, used, now)
        if last is None or last[0] != pid or now <= last[2]:
            return 1.0
        return max(0.0, (used - last[1]) / (now - last[2]))


def psutil_seconds():
    try:
        import psutil
    except ImportError as exc:
        raise DriverError("psutil is not installed (python -m pip install psutil); the sim finish "
                          "rule needs FBPB3's CPU use") from exc
    procs = {}

    def read(pid):
        proc = procs.get(pid)
        if proc is None:
            proc = procs[pid] = psutil.Process(pid)
        times = proc.cpu_times()
        return times.user + times.system

    return read


def sim_running(surface) -> bool:
    """Leans to "running": a one-letter OCR slip in STOP SIMMING must not open the click guard."""
    text = normalize(surface.button_text(screens.HOTSEAT_SIM_TO_PLAYOFFS))
    return (text.startswith(screens.SIM_RUNNING_PREFIX) or "STOP" in text or "MMING" in text
            or close(text, "STOPSIMMING"))


def refuse_if_simming(surface, point) -> None:
    if sim_running(surface):
        raise SimRunning(f"refused to click {tuple(point)}: STOP SIMMING is on screen and a click "
                         "could stop the sim")


def date_now(surface) -> bytes:
    return surface.grab(screens.HOTSEAT_DATE_BOX, True).tobytes()


def wait_cpu_idle(surface, hold: float, timeout: float, poll: float = POLL) -> bool:
    surface.cpu_cores()
    last = CLOCK.monotonic()
    end, idle_since = last + timeout, None
    while True:
        CLOCK.sleep(poll)
        now = CLOCK.monotonic()
        if surface.cpu_cores() < IDLE_CORES:
            idle_since = last if idle_since is None else idle_since
            if now - idle_since >= hold:
                return True
        else:
            idle_since = None
        if now >= end:
            return False
        last = now


@dataclass
class SimWatch:
    label: str
    seconds: float = 0.0
    saw_stop_simming: bool = False
    date_changes: int = 0


def wait_sim_finished(surface, before: bytes, timeout: float, label: str = "the sim") -> SimWatch:
    """Done when all hold: the button no longer reads STOP SIMMING, the date has not moved for QUIET_DATE
    seconds and FBPB3 has used under IDLE_CORES for IDLE_HOLD seconds. The sim must have shown it started
    (STOP SIMMING or a date change) within START_LIMIT. Never clicks."""
    start = CLOCK.monotonic()
    watch = SimWatch(label)
    last_date, changed_at = before, start
    surface.cpu_cores()
    sampled, idle_since = start, None
    while True:
        CLOCK.sleep(POLL)
        boxes = surface.message_boxes()
        if boxes:
            raise DriverError(f"{label}: a message box opened while the sim ran: {boxes}")
        running = sim_running(surface)
        date = date_now(surface)
        cores = surface.cpu_cores()
        now = CLOCK.monotonic()
        watch.seconds = round(now - start, 1)
        if date != last_date:
            last_date, changed_at = date, now
            watch.date_changes += 1
        watch.saw_stop_simming |= running
        if cores < IDLE_CORES:
            idle_since = sampled if idle_since is None else idle_since
        else:
            idle_since = None
        sampled = now
        started = watch.saw_stop_simming or watch.date_changes > 0
        if (started and not running and now - changed_at >= QUIET_DATE
                and idle_since is not None and now - idle_since >= IDLE_HOLD):
            return watch
        if not started and now - start >= START_LIMIT:
            raise DriverError(f"{label} was clicked but never started: no STOP SIMMING and the date did not "
                              f"move in {START_LIMIT}s. Nothing else was clicked.")
        if now - start >= timeout:
            state = "STOP SIMMING still showing" if running else f"{cores:.2f} cores busy"
            raise SimTimeout(f"{label} did not finish in {timeout}s ({state}, {watch.date_changes} date "
                             "changes). Nothing was clicked after it.")


def click_sim(surface, point, label: str, timeout: float) -> SimWatch:
    before = date_now(surface)
    surface.click(point)
    return wait_sim_finished(surface, before, timeout, label)
