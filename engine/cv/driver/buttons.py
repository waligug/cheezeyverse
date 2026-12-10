"""Reading owner-drawn buttons by OCR and refusing to click one that does not say what we expect."""
from __future__ import annotations

from . import screens, simwatch
from .errors import DriverError
from .ocr import close, normalize, same
from .waits import CLOCK, wait_until_still


def word(text: str) -> str:
    return normalize(text)


def expect_button(surface, point, label: str, timeout: float = 15, require_idle: bool = True) -> None:
    """Wait until the button at `point` really says `label`. Never clicks.

    require_idle also waits for the progress popup to go, which an offseason phase needs. It is
    WRONG for SIM DAY: every sim day paints a progress form the popup check cannot tell from the
    end-season one, so the click would never be sent. Days are proven by the date moving instead."""
    want = normalize(label)
    end = CLOCK.monotonic() + timeout
    last = ""
    while CLOCK.monotonic() < end:
        boxes = surface.message_boxes()
        if boxes:
            raise DriverError(f"waiting for {label}, but a message box is open: {boxes}")
        last = surface.button_text(point)
        matched = last == want or (bool(last) and close(last, want))
        if matched and not (require_idle and surface.progress_popup_visible()):
            return
        CLOCK.sleep(0.2)
    if last == want:
        raise DriverError(f"{label} at {tuple(point)} was readable the whole time, but a progress "
                          f"popup never cleared within {timeout}s. No click was sent.")
    raise DriverError(f"expected {label} at {tuple(point)}; read {last!r}. No click was sent.")


def read_button(surface, point, timeout: float = 60) -> str:
    """The button's word once it reads the same twice in a row. A blank read means "not painted
    yet", never "absent": the read box overlaps the previous screen's button."""
    end = CLOCK.monotonic() + timeout
    seen, steady, blanks = "", "", 0
    while CLOCK.monotonic() < end:
        if surface.message_boxes():
            raise DriverError(f"a message box is open while reading the button at {tuple(point)}")
        try:
            seen = word(surface.button_text(point))
        except Exception:
            seen = ""
        if not seen:
            blanks += 1
            steady = ""
        elif surface.progress_popup_visible():
            steady = ""
        elif seen == steady:
            return seen
        else:
            steady = seen
        CLOCK.sleep(0.25)
    if not seen:
        raise DriverError(f"nothing readable at {tuple(point)} for {timeout}s ({blanks} blank reads)")
    raise DriverError(f"the button at {tuple(point)} never settled in {timeout}s; last read {seen!r}")


def expect_action_button(surface, timeout: float = 60) -> str:
    """The phase screen's action button, whatever this phase calls it (PROCESS ALL, RUN ALL DAYS).
    Only words actually observed are accepted: a guessed 'RUNDAY' is one letter from 'SUNDAY'."""
    end = CLOCK.monotonic() + timeout
    seen = ""
    while CLOCK.monotonic() < end:
        boxes = surface.message_boxes()
        if boxes:
            raise DriverError(f"waiting for the phase action button, but a message box is open: {boxes}")
        try:
            seen = word(surface.button_text(screens.PHASE_PROCESS_ALL))
        except Exception:
            seen = ""
        if (seen and any(seen == w or close(seen, w) for w in screens.ACTION_WORDS)
                and not surface.progress_popup_visible()):
            return seen
        CLOCK.sleep(0.5)
    raise DriverError(f"no action button at {tuple(screens.PHASE_PROCESS_ALL)}; read {seen!r}")


def stage_signature(surface) -> bytes:
    return surface.grab(screens.STAGE_BOX, True).tobytes()


def wait_stage_change(surface, before: bytes, timeout: float = 120) -> None:
    """The stage text must differ, no progress popup may be up, the screen must be still and FBPB3 idle.
    The animated progress bar sits outside STAGE_BOX on purpose."""
    end = CLOCK.monotonic() + timeout
    while CLOCK.monotonic() < end:
        if surface.message_boxes():
            raise DriverError("a dialog blocked the stage transition")
        if not surface.progress_popup_visible() and stage_signature(surface) != before:
            if wait_until_still(lambda: surface.grab(None, True).tobytes(), 0.4, 5, 0.1):
                if not surface.progress_popup_visible() and stage_signature(surface) != before \
                        and simwatch.wait_cpu_idle(surface, 1.0, max(1.0, end - CLOCK.monotonic())):
                    return
        CLOCK.sleep(0.2)
    raise DriverError(f"the stage did not change and settle with FBPB3 idle in {timeout}s; further steps were stopped")

