"""An open sponsor offer from the old level ends when the player moves up; signed deals stay."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cv.season import deals  # noqa: E402


def _deal(key, status, level, expires_no=99):
    return {"key": key, "status": status, "level": level, "expires_no": expires_no}


def test_promotion_expires_open_offers_from_the_old_level():
    p = {"id": 1, "level": "college", "brand": {"deals": {
        "a": _deal("a", "offered", "prep"), "b": _deal("b", "active", "prep"), "c": _deal("c", "offered", "college")}}}
    deals.expire(p, {"sim_no_global": 5})
    got = {k: d["status"] for k, d in p["brand"]["deals"].items()}
    assert got == {"a": "expired", "b": "active", "c": "offered"}, got
    assert p["brand"]["deals"]["a"].get("dirty")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
