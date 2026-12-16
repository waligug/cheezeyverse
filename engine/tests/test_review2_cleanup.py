"""Leftovers from the second review: card previews get their rating gains and budget, and a half-minute game
still counts in the season totals."""
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.adapters.exporter import SiteExporter  # noqa: E402
from cv.export import IdMap  # noqa: E402
from cv.export.writer import read_json, write_json  # noqa: E402
from cv.season import cards  # noqa: E402
from cv.store import rows  # noqa: E402
from cv.zengm import world as wd  # noqa: E402
from cv.zengm.game import ZenGMGame  # noqa: E402

FRIEND = {"id": "p1", "db_id": "d1", "name": "Gravy Jones", "friend": True, "status": "active", "level": "prep",
          "team": "WET", "age": 16, "ratings": {"FtShot": 50, "Passing": 125}}


def test_a_dealt_card_sends_each_options_rating_gains_and_nothing_else():
    card = {"title": "Extra work?", "body": "Coach has the gym open.", "options": [
        {"id": "a", "label": "Shoot free throws", "result": "Swish.", "effects": {"ratings": {"FtShot": 1, "Passing": -1},
                                                                                 "trust": 2, "fans": 5}},
        {"id": "b", "label": "Go home", "result": "Rest.", "effects": {"morale": 2}},
        {"id": "c", "label": "Old style", "result": "No effects key."}]}
    filled = cards.fill_card(card, {})
    row = rows.deal_row(FRIEND, {"card_id": "cc_900", "deadline_sim_no": 9}, filled, 41)
    assert row["options"] == [{"id": "a", "label": "Shoot free throws", "effects": {"ratings": {"FtShot": 1}}},
                              {"id": "b", "label": "Go home", "effects": {"ratings": {}}},
                              {"id": "c", "label": "Old style", "effects": {"ratings": {}}}], row["options"]


def test_player_page_carries_the_card_budget_outside_the_coach_block():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        ids = IdMap(tmp / "player_ids.json")
        ids.entries[ids.key("prep", 7, "Gravy Jones")] = "p1"
        ids.dirty = True
        ids.save()
        write_json(tmp / "out" / "players" / "p1.json", {"id": "p1"})
        write_json(tmp / "out" / "players" / "p2.json", {"id": "p2"})
        p = dict(FRIEND, depth={})
        cards.refresh_room(p, 2026, None)
        old = dict(FRIEND, id="p2", name="Old Save", depth={})
        ex = object.__new__(SiteExporter)
        ex.hub = SimpleNamespace(uni={"players": {"p1": p, "p2": old}}, seed="s")
        roster = {"team_name": "X", "w": 1, "l": 1, "players": [
            {"fbpb_id": 7, "name": "Gravy Jones", "season": {"mpg": 30.0, "gs": 1, "gp": 2}},
            {"fbpb_id": 8, "name": "Old Save", "season": {"mpg": 3.0, "gs": 0, "gp": 2}}]}
        ids.entries[ids.key("prep", 8, "Old Save")] = "p2"
        ids.save()
        ex._depth([SimpleNamespace(key="prep", rosters={"X": roster})], tmp / "out", tmp)
        page = read_json(tmp / "out" / "players" / "p1.json")
        assert page["card_room"]["room"] == {"FtShot": True, "Passing": False}, page
        assert "card_room" not in read_json(tmp / "out" / "players" / "p2.json"), "no budget yet: nothing published"


def test_a_half_minute_scorer_counts_in_the_season_totals():
    world = wd.new_season("prep", 2026, [{"id": "T0", "name": "T0"}, {"id": "T1", "name": "T1"}],
                          {"preseason": 14, "regular": 60})
    world["players"].update({"1": {"team": "T0", "pos": "G"}, "2": {"team": "T0", "pos": "F"}, "3": {"team": "T1"}})
    world.update(injuries={}, highlights=[])
    side = lambda tid, ps: {"id": tid, "pts": 50, "qtrs": [10, 10, 10, 20], "players": [
        {"id": sid, "name": f"P{sid}", "stat": {"min": m, "pts": pts}} for sid, m, pts in ps]}
    g = {"gid": 1, "day": 15, "home": "T0", "away": "T1", "phase": "regular"}
    ZenGMGame.__new__(ZenGMGame).file_game(world, g, {"teams": [side("T0", [(1, 0.4, 2), (2, 0, 0)]),
                                                                side("T1", [(3, 30, 20)])], "overtimes": 0})
    line = next(p["line"] for s in world["boxes"]["1"]["teams"] for p in s["players"] if p["sid"] == 1)
    assert line["played"] and line["min"] == 0
    assert world["stats"]["1"]["gp"] == 1 and world["stats"]["1"]["pts"] == 2, world["stats"].get("1")
    assert "2" not in world["stats"], "a DNP is still not a game played"
    pre = dict(g, gid=2, day=1, phase="preseason")
    ZenGMGame.__new__(ZenGMGame).file_game(world, pre, {"teams": [side("T0", [(1, 0.4, 2)]), side("T1", [(3, 30, 20)])],
                                                        "overtimes": 0})
    assert world["stats"]["1"]["gp"] == 1, "preseason never counts"


if __name__ == "__main__":
    bad = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok", name)
            except Exception as e:  # noqa: BLE001
                bad += 1
                print("FAIL", name, type(e).__name__, str(e)[:200])
    sys.exit(1 if bad else 0)
