from __future__ import annotations

from pathlib import Path

from . import screens
from .errors import DriverError
from .waits import CLOCK, HTML_EXPORT_LIMIT


def _back_out(surface) -> None:
    surface.dismiss_all()
    surface.press_escape()


def open_screen(surface, attempts: int = 3) -> None:
    """Tools -> HTML Output, retried: a click is not an arrival, and a leftover message box from the
    previous league swallows it (the third export of a session died on that)."""
    last = None
    for _ in range(attempts):
        surface.dismiss_all()
        surface.click(screens.TOP_TOOLS, 2)
        surface.click(screens.TOOLS_HTML_OUTPUT, 3)
        try:
            surface.control_at(screens.HTML_PLAYER_PAGES, timeout=10)
            return
        except DriverError as exc:
            last = exc
            _back_out(surface)
            CLOCK.sleep(1.5)
    raise DriverError(f"Tools -> HTML Output would not open after {attempts} attempts ({last})")


def leave_screen(surface, attempts: int = 3) -> bool:
    """EXIT, confirmed. A swallowed EXIT leaves the form open and the next menu click lands in it."""
    for _ in range(attempts):
        if not surface.screen_open("Html Output"):
            return True
        surface.dismiss_affirmative()
        surface.click(screens.HTML_EXIT, 2)
    return not surface.screen_open("Html Output")


def export_html(surface, out_dir: Path, style: dict | None = None, old_boxes: bool = False,
                timeout: float = HTML_EXPORT_LIMIT) -> Path:
    """Tools -> HTML Output with player pages on. "Output old boxes" is a No-or-date list, not
    Yes/No; True picks the oldest date offered (every box score the game still holds, a rolling
    ~31 days). Waits for index.htm to be rewritten, then a short tail because the per-player pages
    keep landing after it."""
    out_dir = Path(out_dir)
    index = out_dir / "index.htm"
    before = index.stat().st_mtime if index.exists() else 0
    open_screen(surface)
    boxes = "No"
    if old_boxes:
        options = surface.combo_options(screens.HTML_OLD_BOXES)
        boxes = options[-1] if len(options) > 1 else "No"
    try:
        for point, want in ((screens.HTML_PLAYER_PAGES, "Yes"), (screens.HTML_COACH_PAGES, "Yes"),
                            (screens.HTML_BOX_LINKS, "Yes"), (screens.HTML_OLD_BOXES, boxes)):
            surface.combo(point, want)
        for key, value in (style if style is not None else screens.CHEEZEY_STYLE).items():
            surface.set_text(screens.HTML_STYLE_BOXES[key], value)
    except DriverError:
        _back_out(surface)
        raise
    surface.click(screens.HTML_OUTPUT_BTN, 3)
    end = CLOCK.monotonic() + timeout
    answered: list[str] = []
    while CLOCK.monotonic() < end:
        said = surface.dismiss_affirmative()
        if said:
            answered.append(said.strip()[:120])
        if not surface.is_running():
            raise DriverError(f"FBPB3 stopped while exporting {out_dir}" +
                              (f"; it had said {answered}" if answered else ""))
        if index.exists() and index.stat().st_mtime > before:
            CLOCK.sleep(5)
            surface.dismiss_affirmative()
            surface.click(screens.HTML_EXIT, 2)
            leave_screen(surface)
            return out_dir
        CLOCK.sleep(0.5)
    _back_out(surface)
    raise DriverError(f"HTML output did not appear under {out_dir} within {timeout}s"
                      + (f"; answered along the way: {answered}" if answered else ""))

