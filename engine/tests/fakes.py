import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.driver import screens, waits  # noqa: E402


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += max(seconds, 0.001)


def install_clock():
    clock = FakeClock()
    waits.CLOCK = clock
    for name in ("clicks", "loadsave", "simdays", "buttons", "phases", "htmlexport", "game", "win",
                 "fast_paths", "simwatch"):
        module = sys.modules.get(f"cv.driver.{name}")
        if module is not None and hasattr(module, "CLOCK"):
            module.CLOCK = clock
    return clock


class Image:
    def __init__(self, data):
        self.data = data

    def tobytes(self):
        return self.data


class FakeSurface:
    """A Hot Seat that advances one date per SIM DAY click. Knobs: drop_clicks (clicks that do
    nothing), season_end_day (END SEASON appears once the date reaches it), boxes."""

    def __init__(self, season_end_day=None, drop_clicks=0, boxes=None):
        self.day = 0
        self.clicks = []
        self.drop_clicks = drop_clicks
        self.season_end_day = season_end_day
        self.boxes = boxes or []
        self.title = ""

    def click(self, point, wait=0.0):
        self.clicks.append(tuple(point))
        if tuple(point) == tuple(screens.HOTSEAT_SIM_DAY):
            if self.drop_clicks > 0:
                self.drop_clicks -= 1
            else:
                self.day += 1

    def grab(self, box=None, cheap=False):
        return Image(f"d{self.day}".encode() if box == screens.HOTSEAT_DATE_BOX else f"w{self.day}".encode())

    def button_text(self, point):
        if tuple(point) == tuple(screens.HOTSEAT_END_SEASON):
            ended = self.season_end_day is not None and self.day >= self.season_end_day
            return "ENDSEASON" if ended else "SIMTOGAME"
        if tuple(point) == tuple(screens.HOTSEAT_SIM_DAY):
            return "SIMDAY"
        return ""

    def message_boxes(self):
        return list(self.boxes)

    def progress_popup_visible(self):
        return False

    def window_title(self):
        return self.title

    def cpu_cores(self):
        return 0.0

    def sim_clicks(self):
        return sum(1 for c in self.clicks if c == tuple(screens.HOTSEAT_SIM_DAY))
