import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: E402
from cv.driver import fast_paths, phases, screens, simdays, simwatch  # noqa: E402
from cv.driver.errors import DriverError, SimRunning, SimTimeout  # noqa: E402
from cv.driver.game import Game  # noqa: E402

STOP = tuple(screens.HOTSEAT_SIM_TO_PLAYOFFS)


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc as caught:
        return caught
    raise AssertionError(f"expected {exc.__name__}")


class SimSurface:
    """SIM PRESEASON / SIM TO PLAYOFFS as measured: STOP SIMMING after 1.3 s, the date ticking every 0.7 s
    while it runs, one core busy, and `linger` seconds of CPU after the button comes back."""

    def __init__(self, clock, length=10.0, linger=0.0, starts=True, ticks=True):
        self.clock, self.length, self.linger, self.starts, self.ticks = clock, length, linger, starts, ticks
        self.began = None
        self.clicks, self.grabs = [], []
        self.stage = "preseason"

    def _t(self):
        return None if self.began is None else self.clock.now - self.began

    def running(self):
        t = self._t()
        return t is not None and 1.3 <= t < self.length

    def click(self, point, wait=0.0):
        simwatch.refuse_if_simming(self, point)
        self.clicks.append(tuple(point))
        if tuple(point) in (tuple(screens.HOTSEAT_SIM_PRESEASON), STOP) and self.starts:
            self.began = self.clock.now

    def button_text(self, point):
        point = tuple(point)
        if point == STOP:
            return "STOPSIMWNG" if self.running() else "SIMTOPLAYOFFS"
        if point == tuple(screens.HOTSEAT_SIM_PRESEASON):
            return "SIMPRESEASON" if self.stage == "preseason" else "SIMMONTH"
        if point == tuple(screens.HOTSEAT_SIM_DAY):
            return "SIMDAY"
        return ""

    def grab(self, box=None, cheap=False):
        self.grabs.append(cheap)
        t = self._t()
        if box == screens.HOTSEAT_DATE_BOX:
            if t is None or not self.ticks:
                return fakes.Image(b"day1")
            return fakes.Image(f"day{int(min(t, self.length) / 0.7)}".encode())
        return fakes.Image(b"w")

    def cpu_cores(self):
        t = self._t()
        if t is not None and t < self.length + self.linger:
            if t >= self.length:
                self.stage = "regular"
            return 1.0
        if t is not None:
            self.stage = "regular"
        return 0.02

    def message_boxes(self):
        return []

    def progress_popup_visible(self):
        return False


class OffseasonSurface:
    """A Hot Seat offseason panel that walks `labels` in order; phase steps need PROCESS ALL then PROCEED."""

    POINTS = {"END SEASON": screens.HOTSEAT_END_SEASON, "OFFSEASON": screens.HOTSEAT_OFFSEASON,
              "HIRE STAFF": screens.HOTSEAT_HIRE_STAFF, "FREE AGENCY": screens.HOTSEAT_FREE_AGENCY,
              "TRAINING CAMPS": screens.HOTSEAT_TRAINING_CAMPS}
    PHASED = {"HIRE STAFF", "FREE AGENCY"}

    def __init__(self, labels):
        self.labels, self.idx, self.sub, self.clicks = list(labels), 0, 0, []

    def current(self):
        return self.labels[self.idx] if self.idx < len(self.labels) else None

    def click(self, point, wait=0.0):
        simwatch.refuse_if_simming(self, point)
        point = tuple(point)
        self.clicks.append(point)
        label = self.current()
        if self.sub == 0 and label and point == tuple(self.POINTS[label]):
            if label in self.PHASED:
                self.sub = 1
            else:
                self.idx += 1
        elif self.sub in (1, 2) and point == tuple(screens.PHASE_PROCESS_ALL):
            self.sub = 2 if self.sub == 1 else 0
            self.idx += 1 if self.sub == 0 else 0

    def button_text(self, point):
        point = tuple(point)
        if self.sub and point == tuple(screens.PHASE_PROCESS_ALL):
            return "PROCESSALL" if self.sub == 1 else "PROCEED"
        label = self.current()
        if self.sub == 0 and label and point == tuple(self.POINTS[label]):
            return label.replace(" ", "")
        if label is None and point == STOP:
            return "SIMPRESEASON"
        return ""

    def grab(self, box=None, cheap=False):
        return fakes.Image(f"{box}:{self.idx}".encode())

    def window_title(self):
        return ""

    def cpu_cores(self):
        return 0.0

    def message_boxes(self):
        return []

    def progress_popup_visible(self):
        return False


def test_multi_day_sim_finishes_on_all_three_signals(clock):
    s = SimSurface(clock, length=10.0)
    watch = simwatch.click_sim(s, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", 60)
    assert watch.saw_stop_simming and watch.date_changes > 5
    assert 12.5 <= clock.now - s.began <= 13.5, clock.now - s.began
    assert all(s.grabs), "every poll is a cheap BitBlt grab"

    s = SimSurface(clock, length=10.0, linger=6.0)
    simwatch.click_sim(s, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", 60)
    assert clock.now - s.began >= 16.0, "a busy FBPB3 is not finished even when the date is still"

    s = SimSurface(clock, length=8.0, ticks=False)
    simwatch.click_sim(s, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", 60)
    assert clock.now - s.began >= 9.5, "STOP SIMMING alone proves the start"


def test_sim_never_started_or_too_slow_fails_loudly(clock):
    s = SimSurface(clock, starts=False)
    err = raises(DriverError, simwatch.click_sim, s, screens.HOTSEAT_SIM_PRESEASON, "SIM PRESEASON", 60)
    assert "never started" in str(err) and len(s.clicks) == 1
    s = SimSurface(clock, length=500.0)
    err = raises(SimTimeout, simwatch.click_sim, s, screens.HOTSEAT_SIM_PRESEASON, "SIM TO PLAYOFFS", 30)
    assert "STOP SIMMING" in str(err) and len(s.clicks) == 1, "a timeout never clicks STOP SIMMING"


def test_no_click_while_stop_simming_shows(clock):
    s = SimSurface(clock, length=10.0)
    s.click(screens.HOTSEAT_SIM_PRESEASON)
    clock.now += 2
    for point in (STOP, screens.NAV_HOT_SEAT, screens.TOP_EXIT):
        raises(SimRunning, s.click, point)
    assert len(s.clicks) == 1
    clock.now += 20
    s.click(screens.NAV_HOT_SEAT)
    assert len(s.clicks) == 2


def test_guard_holds_on_ocr_slips(clock):
    class Reads:
        def __init__(self, text):
            self.text = text

        def button_text(self, point):
            return self.text

    for slip in ("STOPSIMWNG", "STOP SIMMING", "ST0P SIMMING", "SIOP SIMMING", "STOPSLMMING", "STOP SIMMIN"):
        assert simwatch.sim_running(Reads(slip)), slip
        raises(SimRunning, simwatch.refuse_if_simming, Reads(slip), screens.HOTSEAT_SIM_DAY)
    for label in ("SIM TO PLAYOFFS", "SIMTOPLAYOFFS", "FREE AGENCY", "TRAINING CAMPS", "SIM MONTH", ""):
        assert not simwatch.sim_running(Reads(label)), label


def test_preseason_and_probe_use_the_finish_rule(clock):
    s = SimSurface(clock, length=10.0)
    watch = phases.sim_preseason(s)
    assert watch.saw_stop_simming and s.clicks.count(tuple(screens.HOTSEAT_SIM_PRESEASON)) == 1
    s = SimSurface(clock, length=20.0)
    result = fast_paths.probe_click(s, "sim_to_playoffs_or_training_camps")
    assert result.finished and result.saw_stop_simming and result.date_changed and not result.error
    s = SimSurface(clock, starts=False)
    result = fast_paths.probe_click(s, "sim_to_playoffs_or_training_camps")
    assert not result.finished and "never started" in result.error


def test_process_cpu_meter(clock):
    used = {"t": 0.0}
    meter = simwatch.ProcessCpu(lambda: 42, lambda pid: used["t"])
    assert meter.cores() == 1.0, "the first sample is unknown, read as busy"
    clock.now += 1.0
    used["t"] += 0.9
    assert abs(meter.cores() - 0.9) < 1e-9
    clock.now += 2.0
    used["t"] += 0.1
    assert abs(meter.cores() - 0.05) < 1e-9
    meter.pid_source = lambda: 43
    assert meter.cores() == 1.0, "a new process starts over"


class BusyDay(fakes.FakeSurface):
    def __init__(self, clock, busy_for):
        super().__init__()
        self.clock, self.busy_for, self.changed_at = clock, busy_for, None

    def click(self, point, wait=0.0):
        super().click(point, wait)
        if tuple(point) == tuple(screens.HOTSEAT_SIM_DAY):
            self.changed_at = self.clock.now

    def cpu_cores(self):
        if self.changed_at is not None and self.clock.now - self.changed_at < self.busy_for:
            return 0.9
        return 0.01


def test_sim_day_waits_for_cpu_idle(clock):
    s = BusyDay(clock, busy_for=3.0)
    start = clock.now
    assert simdays.sim_days(s, 2, days_left=10) == 2
    assert clock.now - start >= 7.0, "each day waits until FBPB3 is idle for 0.5 s"
    s = BusyDay(clock, busy_for=1e9)
    err = raises(SimTimeout, simdays.sim_days, s, 2, days_left=10)
    assert "stayed busy" in str(err) and s.sim_clicks() == 1, "a busy game is never clicked again"


def test_offseason_steps_are_per_league(clock):
    assert [l for l, *_ in phases.OFFSEASON_STEPS["pro"]] == [
        "END SEASON", "OFFSEASON", "HIRE STAFF", "FREE AGENCY", "TRAINING CAMPS"]
    for league in ("prep", "college"):
        assert [l for l, *_ in phases.OFFSEASON_STEPS[league]] == [
            "END SEASON", "OFFSEASON", "HIRE STAFF", "TRAINING CAMPS"]
    no_fa = ["END SEASON", "OFFSEASON", "HIRE STAFF", "TRAINING CAMPS"]
    with_fa = ["END SEASON", "OFFSEASON", "HIRE STAFF", "FREE AGENCY", "TRAINING CAMPS"]
    for league, labels in (("prep", no_fa), ("college", no_fa), ("pro", with_fa)):
        s = OffseasonSurface(labels)
        seen = phases.run_offseason(s, league, log=lambda *_: None)
        assert [l for l, _ in seen] == labels and s.current() is None, league

    s = OffseasonSurface(with_fa)
    err = raises(DriverError, phases.run_offseason, s, "college", log=lambda *_: None)
    assert "FREEAGENCY" in str(err) and "No click was sent" in str(err) and s.idx == 3
    s = OffseasonSurface(no_fa)
    err = raises(DriverError, phases.run_offseason, s, "pro", log=lambda *_: None)
    assert "expected FREE AGENCY" in str(err) and s.idx == 3
    raises(DriverError, phases.run_offseason, OffseasonSurface(no_fa), "minors", log=lambda *_: None)

    game = Game(OffseasonSurface(with_fa), Path(tempfile.mkdtemp()), lambda: True, log=lambda *_: None)
    game.active = "CV_TestPro"
    raises(DriverError, game.run_phase, "offseason")
    assert game.run_phase("offseason", league="pro") == 5


def main():
    clock = fakes.install_clock()
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn(clock)
            print("ok", name)


if __name__ == "__main__":
    main()
