import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fakes  # noqa: F401,E402
from cv.driver import screens  # noqa: E402


def main():
    max_x, max_y = screens.CLICK_EXTENT
    win_w, win_h = screens.WINDOW_SIZE
    assert max_x <= win_w and max_y <= win_h
    for name, p in screens.CLICKABLE.items():
        assert 0 <= p.x <= max_x and 0 <= p.y <= max_y, f"{name} {tuple(p)} is outside the click extent"
    assert screens.TOP_EXIT.x == max_x - 5, "TOP_EXIT should be the furthest-right click"
    assert max(p.y for p in screens.CLICKABLE.values()) <= max_y

    shared = [set(group) for group in screens.SHARED_POINTS]
    by_point = {}
    for name, p in screens.CLICKABLE.items():
        by_point.setdefault(tuple(p), set()).add(name)
    for point, names in by_point.items():
        if len(names) > 1:
            assert names in shared, f"{point} is claimed by {sorted(names)} but is not a declared shared point"
    for group in shared:
        assert len({tuple(screens.CLICKABLE[n]) for n in group}) == 1, f"{group} do not share a pixel"
        assert group <= set(screens.CLICKABLE)

    for name, label in screens.LABELS.items():
        assert name in screens.CLICKABLE, name
        assert label.isalpha() and label.isupper()
    for box in (screens.HOTSEAT_DATE_BOX, screens.STAGE_BOX):
        assert 0 <= box.left < box.right <= win_w and 0 <= box.top < box.bottom <= win_h
    assert screens.LOAD_FIRST_ROW.y + (screens.LOAD_ROWS_VISIBLE - 1) * screens.LOAD_ROW_HEIGHT < screens.LOAD_BUTTON.y
    for button in (screens.HOTSEAT_SIM_DAY, screens.HOTSEAT_END_SEASON):
        assert button.x - screens.BUTTON_HALF_WIDTH >= 0 and button.y - screens.BUTTON_HALF_HEIGHT >= 0
    print("ok test_driver_screens")


if __name__ == "__main__":
    main()
