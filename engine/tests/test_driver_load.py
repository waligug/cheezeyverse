import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: E402
from cv.driver import loadsave, screens  # noqa: E402
from cv.driver.errors import DriverError  # noqa: E402


class LoadSurface(fakes.FakeSurface):
    """Load screen with a row to pick. swallow_load = LOAD clicks that do nothing; hung = window busy."""

    def __init__(self, swallow_load=0, hung=False, crash=None, open_after=0):
        super().__init__()
        self.swallow_load, self.hung, self.crash = swallow_load, hung, crash
        self.screen_open, self.selected, self.load_clicks, self.rows = False, False, 0, []
        self.open_after, self.top_load_clicks = open_after, 0

    def forget_load_handle(self):
        pass

    def click(self, point, wait=0.0):
        super().click(point, wait)
        point = tuple(point)
        if point == tuple(screens.TOP_LOAD):
            self.top_load_clicks += 1
            self.screen_open = self.top_load_clicks > self.open_after
        elif point == tuple(screens.LOAD_BUTTON):
            self.load_clicks += 1
            if self.swallow_load > 0:
                self.swallow_load -= 1
            elif self.selected:
                self.screen_open = False
        elif point[1] >= screens.LOAD_FIRST_ROW.y and point[0] == screens.LOAD_FIRST_ROW.x:
            self.rows.append((point[1] - screens.LOAD_FIRST_ROW.y) // screens.LOAD_ROW_HEIGHT)
            self.selected = True

    def load_screen_open(self, unknown=True):
        return self.screen_open

    def load_button_enabled(self):
        return self.selected

    def window_hung(self):
        return self.hung

    def runtime_error(self):
        return self.crash

    def dismiss_all(self):
        pass


def raises(exc, fn, *a):
    try:
        fn(*a)
    except exc as caught:
        return caught
    raise AssertionError(f"expected {exc.__name__}")


def main():
    fakes.install_clock()
    s = LoadSurface()
    loadsave.load_row(s, 2)
    assert s.rows == [2] and s.load_clicks == 1 and not s.screen_open

    s = LoadSurface(swallow_load=1)
    loadsave.load_row(s, 0)
    assert s.load_clicks == 2, "a swallowed LOAD on a responsive window is clicked again"

    s = LoadSurface(swallow_load=99, hung=True)
    err = raises(DriverError, loadsave.load_row, s, 0)
    assert s.load_clicks == 1, "a hung window is a real load: never re-click behind it"
    assert "still on the Load screen" in str(err)

    s = LoadSurface(swallow_load=99)
    raises(DriverError, loadsave.load_row, s, 0)
    assert s.load_clicks == 3, "at most three LOAD clicks"

    s = LoadSurface(open_after=1)
    loadsave.load_row(s, 1)
    assert s.top_load_clicks == 2, "a lost Load-screen click is retried"

    s = LoadSurface(swallow_load=99, crash="Run-time error '91'")
    assert "crashed" in str(raises(DriverError, loadsave.load_row, s, 0))
    print("ok test_driver_load")


if __name__ == "__main__":
    main()
