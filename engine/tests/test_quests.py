import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import challenges, quests  # noqa: E402
from cv.store import rows  # noqa: E402

TEMPLATES = json.loads((Path(__file__).resolve().parents[2] / "content" / "challenge_templates.json").read_text(encoding="utf-8"))


def line(mins, pts=0, reb=0, ast=0, tov=0, **kw):
    return dict(min=mins, pts=pts, reb=reb, ast=ast, stl=kw.get("stl", 0), blk=kw.get("blk", 0), tov=tov,
                fgm=pts // 2, fga=pts, tpm=kw.get("tpm", 0), tpa=0, ftm=0, fta=0, oreb=kw.get("oreb", 0))


def starter():
    log = [line(24 + i % 5, pts=6 + i % 7, reb=2 + i % 4, ast=i % 3, tov=i % 3, stl=i % 2) for i in range(12)]
    return {"id": "p1", "pos": "SG", "ratings": {"JumpShot": 60}, "game_log": log, "games_per_sim": [3, 2]}


def test_three_tiers_different_stats():
    specs = quests.deal(TEMPLATES, starter(), "s1", [])
    assert [s["tier"] for s in specs.values()] == ["easy", "medium", "hard"]
    stats = [s["stat_check"]["stat"] for s in specs.values()]
    assert len(set(stats)) == 3
    odds = [s["stat_check"]["odds"] for s in specs.values()]
    assert odds[0] > odds[1] > odds[2]


def test_never_asks_for_more_games_than_he_plays():
    p = starter()
    for i in range(40):
        for s in quests.deal(TEMPLATES, p, f"s{i}", []).values():
            g = s["stat_check"]["games"]
            assert g == "total" or g <= 2


def test_targets_follow_the_player():
    big = starter()
    big["game_log"] = [dict(l, pts=l["pts"] * 3) for l in big["game_log"]]
    low = {s["stat_check"]["stat"]: s["stat_check"]["value"] for s in quests.deal(TEMPLATES, starter(), "x", []).values()}
    high = {s["stat_check"]["stat"]: s["stat_check"]["value"] for s in quests.deal(TEMPLATES, big, "x", []).values()}
    assert low.get("pts", 0) <= high.get("pts", 99)


def test_deterministic_and_text_filled():
    a = quests.deal(TEMPLATES, starter(), "s9", [])
    b = quests.deal(TEMPLATES, starter(), "s9", [])
    assert a == b
    for spec in a.values():
        assert "{" not in spec["text"]
        assert not ("zero" in spec["text"] and "or fewer" in spec["text"])


def test_new_player_uses_peer_games():
    p = {"id": "new", "pos": "C", "ratings": {}, "game_log": []}
    assert quests.deal(TEMPLATES, p, "s1", []) == {}
    peers = starter()["game_log"]
    dealt = quests.deal(TEMPLATES, p, "s1", [], prior=peers)
    assert len(dealt) == 3
    for spec in dealt.values():
        assert spec["stat_check"]["avg_games"] == 0 and spec["stat_check"]["avg_peers"] is True


def test_offer_reports_own_played_games_and_peer_flag():
    p = starter()
    p["game_log"] = p["game_log"][:5] + [line(0, pts=0), line(0, pts=0)]
    dealt = quests.deal(TEMPLATES, p, "s2", [], prior=starter()["game_log"])
    for spec in dealt.values():
        assert spec["stat_check"]["avg_games"] == 5 and spec["stat_check"]["avg_peers"] is False
    short = dict(p, game_log=[line(18, pts=8), line(0, pts=0)])
    mixed = quests.deal(TEMPLATES, short, "s2", [], prior=starter()["game_log"])
    for spec in mixed.values():
        assert spec["stat_check"]["avg_games"] == 1 and spec["stat_check"]["avg_peers"] is True


def test_evaluates_and_stores_tailored_offer():
    p = starter()
    specs = quests.deal(TEMPLATES, p, "s1", [])
    p.update(db_id="u1", challenge_specs=specs, challenge_offers=list(specs))
    out = rows.challenge_offer_rows(p, {})
    assert [r["challenge_id"] for r in out] == list(specs)
    easy = next(iter(specs.values()))
    assert "passed" in challenges.evaluate(easy, p["game_log"][:2])


def test_remember_games_keeps_recent():
    p = {}
    for i in range(10):
        quests.remember_games(p, [line(10, pts=i), line(0)])
    assert len(p["game_log"]) == quests.HISTORY_GAMES
    assert p["games_per_sim"] == [2, 2, 2, 2]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("quest tests ok")
