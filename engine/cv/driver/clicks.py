"""Real mouse clicks, made safe for a box that is driven over Remote Desktop.

FBPB3's owner-drawn VB6 controls ignore posted window messages, so the only way in is a real
mouse click, and a real click needs a desktop that is being drawn.

A minimized RDP client tells the server to stop drawing: GetForegroundWindow() is 0 and clicks
land nowhere. Disconnecting the RDP session fires the "session keeper" task (SYSTEM), which tscons
it onto the console, which draws on the dummy plug forever. A user may disconnect their own
session without elevation, so that is all recover_desktop does.
"""
from __future__ import annotations

import os
from contextlib import contextmanager

from . import screens
from .errors import DriverError
from .waits import CLOCK


def recover_desktop(timeout: float = 45) -> bool:
    import win32gui
    import win32ts

    if win32gui.GetForegroundWindow() != 0:
        return True
    sid = win32ts.ProcessIdToSessionId(os.getpid())
    station = str(win32ts.WTSQuerySessionInformation(
        win32ts.WTS_CURRENT_SERVER_HANDLE, sid, win32ts.WTSWinStationName) or "")
    if not station.lower().startswith("rdp"):
        return False
    win32ts.WTSDisconnectSession(win32ts.WTS_CURRENT_SERVER_HANDLE, sid, False)
    end = CLOCK.monotonic() + timeout
    while CLOCK.monotonic() < end:
        CLOCK.sleep(1)
        if win32gui.GetForegroundWindow() != 0:
            CLOCK.sleep(3)
            return True
    return False


class RdpSafeClicker:
    def __init__(self, window):
        self.window = window

    def click(self, point, wait: float = 0.0) -> None:
        from pywinauto import mouse

        rect = self.window.rectangle()
        with self.foreground():
            mouse.click(coords=(rect.left + point[0], rect.top + point[1]))
        if wait:
            CLOCK.sleep(wait)

    def assert_clickable(self, move: bool = True) -> bool:
        """Refuse to drive the game unless every point we click can be clicked: the desktop must be
        rendering, and the work area must hold CLICK_EXTENT from the window's top-left corner (a
        headless console falls back to 1024x768 and the taskbar then covers the bottom row)."""
        import win32api
        import win32con
        import win32gui

        if win32gui.GetForegroundWindow() == 0 and not recover_desktop():
            raise DriverError("the desktop is not rendering (locked or disconnected session); "
                              "real clicks would land nowhere")
        need_w, need_h = screens.CLICK_EXTENT
        work = win32api.GetMonitorInfo(win32api.MonitorFromWindow(
            self.window.handle, win32con.MONITOR_DEFAULTTONEAREST))["Work"]

        def fits(rect):
            return (rect.left >= work[0] and rect.top >= work[1]
                    and rect.left + need_w <= work[2] and rect.top + need_h <= work[3])

        rect = self.window.rectangle()
        if fits(rect):
            return True
        if move:
            self.window.move_window(x=work[0], y=work[1])
            CLOCK.sleep(0.5)
            if fits(self.window.rectangle()):
                return True
        raise DriverError(f"the desktop is too small to drive the game: usable "
                          f"{work[2] - work[0]}x{work[3] - work[1]}, need {need_w}x{need_h}")

    @contextmanager
    def foreground(self):
        import win32con
        import win32gui

        if win32gui.GetForegroundWindow() == 0:
            if not recover_desktop():
                raise DriverError("the desktop stopped rendering mid-run and could not be "
                                  "handed to the console")
            self.assert_clickable()
        hwnd = self.window.handle
        # Already foreground: skip the raise and its 0.3 s settle, which cost ~20% of a sim day.
        if win32gui.GetForegroundWindow() == hwnd and not win32gui.IsIconic(hwnd):
            yield
            return
        if win32gui.IsIconic(hwnd):
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        flags = win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
        win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0, flags)
        try:
            win32gui.BringWindowToTop(hwnd)
            CLOCK.sleep(0.3)
            yield
        finally:
            win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0, flags)
