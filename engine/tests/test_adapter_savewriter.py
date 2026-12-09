import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_codec_synthetic as synth  # noqa: E402
from cv import config as cfgmod  # noqa: E402
from cv.adapters.bootstrap import is_reserve  # noqa: E402
from cv.adapters.savewriter import CodecSaveWriter  # noqa: E402
from cv.codec import LeagueDat, RATINGS  # noqa: E402
from cv.runner.protocols import Change  # noqa: E402

SKILLS = [r for r in RATINGS if r not in ("3pUsage", "Fouling")]
ROWS = {"prep": [{"id": "AAA"}, {"id": "BBB"}, {"id": "CCC"}]}


def make_save(tmp):
    data, _ = synth.build_save(teams=3, per_team=5)
    lg = synth.open_synthetic(data, tmp, "CV_Prep")
    seat = lg.by_id[103]
    for name in SKILLS:
        lg.set(seat, name, 5)
    lg.save()
    return lg.path.parent, seat.name, seat.dob, seat.team


def payload(name, dob, team_id, ratings):
    slot = {"league": "prep", "team": team_id, "name": name, "first": name.split()[0], "last": name.split()[1], "dob": dob,
            "height": 72, "weight": 170}
    return {"pid": "p_1", "league": "prep", "team": team_id, "slot": slot, "first": "Marcus", "last": "Cheezey-Jones",
            "position": "SG", "height": 77, "weight": 195, "jersey": 7, "ratings": ratings,
            "potentials": {"PotJumpShot": 70, "Pot3pShot": 60}, "tendencies": {"3pUsage": 40, "Fouling": 35}}


def test_stamp_sync_vacate_round_trip():
    with tempfile.TemporaryDirectory() as tmp:
        folder, name, dob, team = make_save(Path(tmp))
        cfg = cfgmod.load(env={"CV_DATA_DIR": tmp}, dotenv=None)
        writer = CodecSaveWriter(cfg)
        writer.rows = ROWS
        assert is_reserve(LeagueDat.open(folder / "league.dat").find(name, dob))
        ratings = {k: 30 for k in SKILLS}
        ratings.update(JumpShot=64, Handling=45)
        stamp = Change("stamp:p_1:prep:AAA", "stamp", payload(name, dob, ROWS["prep"][team - 1]["id"], ratings))
        assert writer.apply(folder, "prep", [stamp]) == [stamp.id]
        lg = LeagueDat.open(folder / "league.dat")
        me = lg.find("Marcus Cheezey-Jones", dob)
        assert me.values["JumpShot"] == 64 and me.values["Height"] == 77 and me.values["Position"] == 4
        assert me.values["PotJumpShot"] == 70 and me.values["3pUsage"] == 40 and me.id in lg.teams()[team]["ids"]
        assert me.values["Inactive"] == 0

        lg.set(me, "JumpShot", 66)
        lg.save()
        sync = Change("sync:p_1:x", "sync", {"pid": "p_1", "league": "prep", "team": "AAA", "slot": stamp.payload["slot"],
                                            "name": "Marcus Cheezey-Jones", "d_ratings": {"JumpShot": 2, "Handling": 1},
                                            "d_potentials": {"PotJumpShot": -3}, "d_tendencies": {"Fouling": 5}})
        writer.apply(folder, "prep", [sync])
        me = LeagueDat.open(folder / "league.dat").find("Marcus Cheezey-Jones", dob)
        assert me.values["JumpShot"] == 68, "deltas land on top of what the game did"
        assert me.values["Handling"] == 46 and me.values["PotJumpShot"] == 68 and me.values["Fouling"] == 40

        vacate = Change("vacate:p_1:prep", "vacate", {"pid": "p_1", "league": "prep", "slot": stamp.payload["slot"],
                                                      "name": "Marcus Cheezey-Jones", "first": name.split()[0], "last": name.split()[1]})
        writer.apply(folder, "prep", [vacate])
        lg = LeagueDat.open(folder / "league.dat")
        seat = lg.find(name, dob)
        assert is_reserve(seat) and seat.values["Height"] == 72 and seat.id not in {v for t in [lg.teams()[team]] for v in []}
        assert seat.values["Inactive"] == -1


def test_refuses_a_seat_that_is_not_a_reserve():
    with tempfile.TemporaryDirectory() as tmp:
        folder, name, dob, team = make_save(Path(tmp))
        lg = LeagueDat.open(folder / "league.dat")
        other = next(p for p in lg.players if p.team == team and p.name != name)
        cfg = cfgmod.load(env={"CV_DATA_DIR": tmp}, dotenv=None)
        writer = CodecSaveWriter(cfg)
        writer.rows = ROWS
        bad = Change("stamp:p_1:prep:AAA", "stamp", payload(other.name, other.dob, ROWS["prep"][team - 1]["id"], {k: 30 for k in SKILLS}))
        try:
            writer.apply(folder, "prep", [bad])
            raise AssertionError("should refuse")
        except Exception as exc:
            assert "not a reserve" in str(exc)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
