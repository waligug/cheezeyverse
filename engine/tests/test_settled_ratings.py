"""The profile shows the ratings the night settled (cards, training, promotion), the same ones the database holds."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_zengm as z  # noqa: E402
import zfakes  # noqa: E402


def test_profile_ratings_match_the_settled_ones_through_a_promotion():
    cfg, h, g, svc, clock = z.setup(zfakes.FakeRunner())
    for night in range(5):
        if night == 4:
            z.e2e.friend(h).update(class_year=4, age=17)
            h.save()
        assert z.e2e.run_once(svc, h, g, clock) == 0
        if night >= 3:
            p = z.e2e.friend(h)
            page = json.loads((cfg.web_data_dir / "players" / f"{p['id']}.json").read_text())
            db = g.players[z.e2e.FRIEND_DB_ID]["ratings"]
            off = [(k, v, db.get(k)) for k, v in page["ratings"].items() if db.get(k) != v]
            assert not off, (night, page["level"], off)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
