"""The Windows side: process, window, screenshots, message boxes. pywinauto loads lazily."""
from __future__ import annotations

import ctypes
import subprocess
import warnings
from pathlib import Path

from . import screens, simwatch
from .clicks import RdpSafeClicker
from .errors import DriverError
from .ocr import ButtonReader
from .screens import Box
from .waits import CLOCK


class WinSurface:
    def __init__(self, game_dir: Path):
        self.game_dir = Path(game_dir)
        self.exe = self.game_dir / "FBPB3.exe"
        self.app = None
        self.main = None
        self._hwnd = None
        self._clicker = None
        self._reader = ButtonReader(lambda box: self.grab(box, cheap=True))
        self._cpu = None

    @staticmethod
    def button_box(point) -> Box:
        return Box(point[0] - screens.BUTTON_HALF_WIDTH, point[1] - screens.BUTTON_HALF_HEIGHT,
                   point[0] + screens.BUTTON_HALF_WIDTH, point[1] + screens.BUTTON_HALF_HEIGHT)

    @staticmethod
    def pids() -> list[str]:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq FBPB3.exe", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True).stdout
        return [line.split(",")[1].strip('"') for line in out.splitlines()
                if line.startswith('"FBPB3')]

    def is_running(self) -> bool:
        return bool(self.pids())

    def kill(self) -> None:
        subprocess.run(["taskkill", "/IM", "FBPB3.exe", "/F"], capture_output=True)
        CLOCK.sleep(2)
        self.app = self.main = self._hwnd = self._cpu = None

    def launch(self, timeout: float = 60) -> None:
        warnings.filterwarnings("ignore", message="32-bit application")
        from pywinauto import Application

        pids = self.pids()
        if len(pids) > 1:
            raise DriverError(f"{len(pids)} FBPB3 processes running {pids}; kill them first")
        try:
            self.app = Application(backend="win32").connect(path=str(self.exe), timeout=1)
        except Exception:
            self.app = Application(backend="win32").start(str(self.exe), work_dir=str(self.game_dir))
        self.main = self.app.window(class_name="ThunderRT6MDIForm")
        self._hwnd = None
        self._clicker = RdpSafeClicker(self.main)
        self._cpu = simwatch.ProcessCpu(lambda: self.app.process)
        self.main.wait("visible", timeout=timeout)
        CLOCK.sleep(3)
        self.assert_clickable()

    def attached(self) -> bool:
        if self.main is None or not self.is_running():
            return False
        try:
            return bool(self.main.is_visible())
        except Exception:
            return False

    def assert_clickable(self) -> None:
        self._clicker.assert_clickable()

    def click(self, point, wait: float = 0.0) -> None:
        simwatch.refuse_if_simming(self, point)
        self._clicker.click(point, wait)

    def cpu_cores(self) -> float:
        if self._cpu is None:
            raise DriverError("FBPB3 is not attached; its CPU use cannot be read")
        return self._cpu.cores()

    def window_title(self) -> str:
        return self.main.window_text() or ""

    def _handle(self):
        import win32gui

        if not self._hwnd or not win32gui.IsWindow(self._hwnd):
            self._hwnd = self.main.handle
        return self._hwnd

    def grab(self, box=None, cheap: bool = False):
        """PrintWindow (cheap=False) renders the window even when covered but forces a repaint that keeps
        FBPB3 near 0.3 core, so idle is never seen. BitBlt (cheap=True) reads whatever is in front and costs
        the game nothing. Every poller is cheap; PrintWindow only for one-off confirmations."""
        import win32gui
        import win32ui
        from PIL import Image

        hwnd = self._handle()
        x, y = (box[0], box[1]) if box else (0, 0)
        if cheap and box:
            full_w, full_h = box[2] - box[0], box[3] - box[1]
        else:
            rect = self.main.rectangle()
            full_w, full_h = rect.width(), rect.height()
        w, h = (box[2] - box[0], box[3] - box[1]) if box else (full_w, full_h)
        hdc = win32gui.GetWindowDC(hwnd)
        src = win32ui.CreateDCFromHandle(hdc)
        mem = src.CreateCompatibleDC()
        bmp = win32ui.CreateBitmap()
        bmp.CreateCompatibleBitmap(src, full_w, full_h)
        mem.SelectObject(bmp)
        try:
            if cheap:
                mem.BitBlt((0, 0), (w, h), src, (x, y), 0x00CC0020)
            else:
                ctypes.windll.user32.PrintWindow(hwnd, mem.GetSafeHdc(), 2)
            info = bmp.GetInfo()
            image = Image.frombuffer("RGB", (info["bmWidth"], info["bmHeight"]),
                                     bmp.GetBitmapBits(True), "raw", "BGRX", 0, 1)
            return image.crop(tuple(box)) if (box and not cheap) else image
        finally:
            win32gui.DeleteObject(bmp.GetHandle())
            mem.DeleteDC()
            src.DeleteDC()
            win32gui.ReleaseDC(hwnd, hdc)

    def screenshot(self, path) -> None:
        self.grab().save(path)

    def button_text(self, point) -> str:
        try:
            return self._reader.text(point if isinstance(point, Box) else self.button_box(point))
        except Exception as exc:
            raise DriverError(f"cannot read the button at {point}: {exc}") from exc

    def window_hung(self) -> bool:
        try:
            return bool(ctypes.windll.user32.IsHungAppWindow(self._handle()))
        except Exception:
            return True

    def message_boxes(self) -> list[str]:
        found = []
        for w in self.app.windows(class_name="#32770", visible_only=True):
            try:
                found.append(w.window_text() or "(untitled)")
            except Exception:
                found.append("(unreadable)")
        return found

    def _body(self, w) -> str:
        dlg = self.app.window(handle=w.handle)
        return " ".join(c.window_text() for c in dlg.children() if c.class_name() == "Static")

    def runtime_error(self) -> str | None:
        try:
            for w in self.app.windows(class_name="#32770", visible_only=True):
                body = self._body(w).strip()
                if "run-time error" in body.lower():
                    return " ".join(body.split())
        except Exception:
            pass
        return None

    def dismiss_message(self, title=None, button: str = "OK", timeout: float = 30) -> str:
        end = CLOCK.monotonic() + timeout
        while CLOCK.monotonic() < end:
            for w in self.app.windows(class_name="#32770", visible_only=True):
                try:
                    if title and w.window_text() != title:
                        continue
                    dlg = self.app.window(handle=w.handle)
                    text = self._body(w)
                except Exception:
                    continue
                try:
                    dlg.child_window(title_re=f"&?{button}", class_name="Button").click()
                except Exception as exc:
                    raise DriverError(f"message box {w.window_text()!r} has no {button!r} "
                                      f"button ({exc})") from exc
                CLOCK.sleep(0.5)
                return text
            CLOCK.sleep(0.5)
        raise DriverError(f"no message box {title!r} within {timeout}s")

    def dismiss_affirmative(self) -> str | None:
        """OK or Yes only. No and Cancel are how you abort the export being waited on."""
        for label in ("OK", "Yes"):
            try:
                return self.dismiss_message(button=label, timeout=1)
            except DriverError:
                continue
        return None

    def dismiss_all(self) -> None:
        """First of OK / No / Cancel on every box. Right for tearing down leftovers, wrong while an
        operation we want to finish is running."""
        for w in self.app.windows(class_name="#32770", visible_only=True):
            try:
                dlg = self.app.window(handle=w.handle)
                for title in ("OK", "&No", "Cancel"):
                    btn = dlg.child_window(title=title, class_name="Button")
                    if btn.exists():
                        btn.click()
                        break
            except Exception:
                pass

    def press_escape(self) -> None:
        try:
            self.main.type_keys("{ESC}", set_foreground=True)
        except Exception:
            pass

    def load_button(self):
        r0 = self.main.rectangle()
        want = screens.LOAD_BUTTON_RECT
        for c in self.main.descendants(class_name="ThunderRT6UserControlDC"):
            r = c.rectangle()
            if (r.left - r0.left, r.top - r0.top, r.width(), r.height()) == want:
                return c
        raise DriverError("LOAD button not found on the Load Saved Game screen")

    def load_button_enabled(self) -> bool:
        return bool(self.load_button().is_enabled())

    def load_screen_open(self, unknown: bool = True) -> bool:
        """`unknown` is the answer when the window tree cannot be read: False while waiting for the
        screen to arrive, True while waiting for a load to finish (a transient error must never read
        as "load done")."""
        import win32gui

        hwnd = getattr(self, "_load_hwnd", None)
        try:
            if hwnd:
                return bool(win32gui.IsWindow(hwnd) and win32gui.IsWindowVisible(hwnd))
            self._load_hwnd = self.load_button().handle
            return True
        except DriverError:
            return False
        except Exception:
            return unknown

    def forget_load_handle(self) -> None:
        self._load_hwnd = None

    def control_at(self, rel, timeout: float = 25):
        end = CLOCK.monotonic() + timeout
        last = None
        while True:
            try:
                r0 = self.main.rectangle()
                for c in self.main.descendants():
                    try:
                        r = c.rectangle()
                        if (r.left - r0.left, r.top - r0.top) == tuple(rel):
                            return c
                    except Exception:
                        continue
            except Exception as exc:
                last = exc
            if CLOCK.monotonic() >= end:
                raise DriverError(f"no control at {rel} after {timeout}s" + (f" ({last})" if last else ""))
            CLOCK.sleep(0.5)

    def combo(self, rel, value: str, timeout: float = 20) -> str:
        """Set a dropdown and prove it took by index. selected_text() is untrustworthy: pywinauto
        indexes with CB_ERR (-1) when nothing is selected, which Python reads as the LAST option."""
        end = CLOCK.monotonic() + timeout
        last = ""
        while True:
            c = self.control_at(rel, timeout=min(10, timeout))
            if not hasattr(c, "item_texts"):
                raise DriverError(f"the control at {rel} is a {c.class_name()}, not a dropdown")
            try:
                options = list(c.item_texts())
            except Exception as exc:
                options, last = [], str(exc)
            if value in options:
                c.select(options.index(value))
                CLOCK.sleep(0.3)
                if c.selected_index() == options.index(value):
                    return value
                last = f"it stayed on index {c.selected_index()} of {options!r}"
            elif options:
                last = f"its options are {options!r}"
            if CLOCK.monotonic() >= end:
                raise DriverError(f"could not set the dropdown at {rel} to {value!r}: "
                                  f"{last or 'it never offered any options'}")
            CLOCK.sleep(0.5)

    def combo_options(self, rel) -> list[str]:
        return list(self.control_at(rel).item_texts())

    def set_text(self, rel, value: str) -> None:
        box = self.control_at(rel)
        if box.window_text() == value:
            return
        try:
            box.set_edit_text(value)
        except Exception:
            pass
        if box.window_text() != value:
            with self._clicker.foreground():
                box.set_focus()
                box.type_keys("^a{BACKSPACE}", set_foreground=True)
                if value:
                    box.type_keys(value, with_spaces=True, set_foreground=True)
        if box.window_text() != value:
            raise DriverError(f"the text box at {rel} did not accept {value!r}")

    def screen_open(self, caption: str) -> bool:
        try:
            for w in self.main.descendants(class_name="ThunderRT6FormDC"):
                if w.is_visible() and caption.lower() in (w.window_text() or "").lower():
                    return True
        except Exception:
            pass
        return False

    def progress_popup_visible(self) -> bool:
        """A progress form is still up. END SEASON changes the stage before its scouting popup
        closes and the labels stay readable underneath, so a label alone is not proof of finish.
        Unreadable means busy: a form closing mid-scan is the popup finishing."""
        def looks_like_popup(window):
            try:
                rect = window.rectangle()
            except Exception:
                return False
            return 250 <= rect.width() <= 700 and 100 <= rect.height() <= 420

        try:
            tops = self.app.windows(visible_only=True)
        except Exception:
            return True
        for window in tops:
            try:
                if window.handle == self.main.handle or not window.class_name().startswith("ThunderRT6"):
                    continue
            except Exception:
                continue
            if looks_like_popup(window):
                return True
        try:
            return any(w.is_visible() and looks_like_popup(w)
                       for w in self.main.descendants(class_name="ThunderRT6FormDC"))
        except Exception:
            return True
