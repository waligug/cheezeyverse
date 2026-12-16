"""A few seconds on the floor round to 0 minutes. The box's played flag decides who gets a game log row."""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cv.export import export_site  # noqa: E402
from cv.export.record_book import BOOK_FILE, RecordBook  # noqa: E402
from test_export_records import box_line, check, line, player, source  # noqa: E402


def test_a_sub_minute_scorer_gets_his_game_log_row(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    quick, bench, old = player(1, "Quick Cameo", line(2, 1.0)), player(2, "Bench Rider", line(2, 1.0)), \
        player(3, "Old Format", line(2, 1.0))
    star = player(4, "Big Minutes", line(2, 20.0))
    boxes = {str(n): {"teams": [{"name": "Harbor", "quarters": [], "players": [
        box_line(star, 20), dict(box_line(quick, 2, mins=0), played=True), dict(box_line(bench, 0, mins=0), played=False),
        box_line(old, 0, mins=0)]}, {"name": "Ridge", "quarters": [], "players": []}]} for n in (1, 2)}
    src = source("prep", 2026, {"1": [star, quick, bench, old]}, played=2, length=10, boxes=boxes)
    friends = {f"prep:{p['fbpb_id']}": {"avatar": None, "bio": None} for p in (quick, bench, old)}
    export_site([src], out, state, friends=friends, ran_at="x")
    index = {p["name"]: p["id"] for p in json.loads((out / "players" / "index.json").read_text())["players"]}
    log = lambda name: (json.loads((out / "players" / f"{index[name]}.json").read_text()).get("game_log") or {}).get("rows", [])
    check(len(log("Quick Cameo")) == 2, log("Quick Cameo"))
    check(log("Bench Rider") == [] and log("Old Format") == [], "no flag and no minutes is still the bench")
    home = {f["name"]: f for f in json.loads((out / "home.json").read_text())["friends"]}
    check(home["Quick Cameo"]["line"].startswith("2 pts") and not home["Quick Cameo"].get("dnp"), home["Quick Cameo"])
    check(home["Bench Rider"].get("dnp"), home["Bench Rider"])
    book = {e["name"]: e for _, e in RecordBook(Path(state) / BOOK_FILE).entries("prep")}
    check(book["Quick Cameo"]["highs"].get("pts", {}).get("v") == 2, book.get("Quick Cameo"))


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            with tempfile.TemporaryDirectory() as tmp:
                fn(tmp)
    print("ok")
