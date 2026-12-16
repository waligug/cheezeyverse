"""The public draft file across a season, with no database or game."""
import json
from copy import deepcopy
from types import SimpleNamespace

import rfakes
from cv.adapters.draftdata import build_draft
from cv.adapters.exporter import SiteExporter
from cv.adapters.hub import install_hub
from cv.adapters.phases import board_for
from cv.season.progression import ProgressionConfig


def universe():
    players = {}
    for name, level, year, rating in (("A", "college", 3, 54), ("B", "college", 2, 60),
                                      ("C", "college", 1, 80), ("D", "prep", 4, 45),
                                      ("E", "prep", 2, 50), ("F", "pro", 1, 70)):
        players[name] = dict(id=name, name=name, level=level, class_year=year, status="active", team="ABC",
                             age=17 if level == "prep" else 20, friend=name in "AD", pos="PG",
                             ratings={"Jumping": rating}, avatar={"skin": "s1"})
    return {"players": players, "calendar": {"season": 2030}, "db": {}}


def test_midseason_export():
    uni = universe()
    original = deepcopy(uni)
    cfg = rfakes.make_config()
    install_hub(cfg, SimpleNamespace(uni=uni, seed="cv"))
    SiteExporter(cfg).export(None, {}, cfg.web_data_dir)
    data = json.loads((cfg.web_data_dir / "draft.json").read_text())
    assert uni == original
    assert data["status"] == "projected" and data["season"] == 2030
    real = board_for(uni, ProgressionConfig(), "college")
    assert [r["name"] for r in data["big_board"]] == [r["name"] for r in real] == ["B", "A"]
    assert [r["player_id"] for r in data["combine"]] == [None, "A"]
    assert data["big_board"][1]["avatar"] == uni["players"]["A"]["avatar"]
    assert [r["player_id"] for r in data["signing_projection"]] == ["D"]
    assert not data["signing_day"] and data["signing_season"] is None
    assert not data["results"] and data["results_season"] is None


def test_saved_board_and_picks():
    uni = universe()
    saved = {"status": "open", "board": {"college": [{"rank": 1, "name": "A", "player_id": "A"}]}}
    uni["draft_state"] = {"2030": saved}
    assert build_draft(uni)["status"] == "open"
    saved.update(status="done", picks=[dict(round=2, pick=3, team="XYZ", player="A")], signing=["D"])
    uni["players"]["D"]["history"] = [{"to": "college", "team": "DEF"}]
    data = build_draft(uni)
    assert data["status"] == "done" and len(data["big_board"]) == 1
    assert data["combine"][0]["name"] == "A" and data["signing_day"][0]["to"] == "DEF"
    assert data["results"][0]["team"] == "XYZ" and data["results"][0]["round"] == 2
    uni["calendar"]["season"] += 1
    new = build_draft(uni)
    assert new["status"] == "projected" and new["big_board"][0]["name"] == "B"
    assert new["results_season"] == 2030 and new["results"] == data["results"]


def test_signing_after_rollover():
    uni = universe()
    uni["draft_state"] = {"2030": {"status": "done", "signing": ["D"]}}
    uni["schools"] = {"D": "ABC"}
    uni["players"]["D"].update(level="college", team="DEF", class_year=1,
                               history=[{"season": 2030, "to": "college", "team": "DEF"}])
    uni["players"]["E"]["class_year"] = 4
    uni["calendar"]["season"] = 2031
    data = build_draft(uni)
    assert data["season"] == 2031 and data["signing_season"] == 2030
    assert [(r["player_id"], r["from"], r["to"]) for r in data["signing_day"]] == [("D", "ABC", "DEF")]
    assert [r["name"] for r in data["signing_projection"]] == ["E"]


def test_sparse_universe():
    assert build_draft({})["big_board"] == []
    uni = {"players": {"x": {}, "y": {"level": "prep", "status": "active", "name": "Y"}},
           "draft_state": {"2030": {"status": "done", "signing": ["gone"], "picks": [{}],
                                    "board": {"college": [{}, {"name": "Former player"}]}}}}
    data = build_draft(uni)
    assert not data["results"] and not data["signing_day"]
    assert data["big_board"][0]["name"] == "Former player"


if __name__ == "__main__":
    test_midseason_export()
    test_saved_board_and_picks()
    test_signing_after_rollover()
    test_sparse_universe()
    print("draft data ok")
