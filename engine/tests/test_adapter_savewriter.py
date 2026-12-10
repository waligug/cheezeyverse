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
from cv.codec.constants import DEPTH_SLOTS  # noqa: E402
from cv.runner.protocols import Change  # noqa: E402

SKILLS = [r for r in RATINGS if r not in ("3pUsage", "Fouling")]
DOB = "6/15/2015"


def rows(teams):
    return [{"id": f"T{n:02d}"} for n in range(1, teams + 1)]


def make_save(tmp, league="prep", teams=3, per_team=5, seat_id=103):
    data, _ = synth.build_save(teams=teams, per_team=per_team)
    lg = synth.open_synthetic(data, tmp, {"prep": "CV_Prep", "pro": "CV_Pro"}[league])
    seat = lg.by_id[seat_id]
    for name in SKILLS:
        lg.set(seat, name, 5)
    lg.save()
    return lg.path.parent, seat


def writer_for(tmp, league, teams):
    writer = CodecSaveWriter(cfgmod.load(env={"CV_DATA_DIR": str(tmp)}, dotenv=None))
    writer.rows = {league: rows(teams)}
    return writer


def payload(seat, league, ratings):
    slot = {"league": league, "team": f"T{seat.team:02d}", "fid": seat.id, "name": seat.name, "first": seat.first,
            "last": seat.last, "dob": seat.dob, "height": 72, "weight": 170}
    return {"pid": "p_1", "league": league, "team": slot["team"], "slot": slot, "first": "Marcus", "last": "Cheezey-Jones",
            "name": "Marcus Cheezey-Jones", "dob": DOB, "position": "SG", "height": 77, "weight": 195, "jersey": 7,
            "ratings": ratings, "potentials": {"PotJumpShot": 70, "Pot3pShot": 60}, "tendencies": {"3pUsage": 40, "Fouling": 35}}


def ratings():
    out = {k: 30 for k in SKILLS}
    out.update(JumpShot=64, Handling=45)
    return out


def depth_bytes(lg):
    teams = lg.teams()
    return [bytes(lg.data[b:b + 2 + 2 * DEPTH_SLOTS]) for t in teams.values() for b in t["depth_at"]]


def test_stamp_sync_vacate_round_trip():
    with tempfile.TemporaryDirectory() as tmp:
        folder, seat = make_save(Path(tmp))
        writer = writer_for(tmp, "prep", 3)
        seat_name, seat_dob, seat_id, team = seat.name, seat.dob, seat.id, seat.team
        stamp = Change("stamp:p_1:prep:T01", "stamp", payload(seat, "prep", ratings()))
        assert writer.apply(folder, "prep", [stamp]).applied == [stamp.id]
        lg = LeagueDat.open(folder / "league.dat")
        me = lg.by_id[seat_id]
        assert me.name == "Marcus Cheezey-Jones" and me.dob == DOB, "the friend carries his own birthday"
        assert me.values["JumpShot"] == 64 and me.values["Height"] == 77 and me.values["Position"] == 4
        assert me.values["PotJumpShot"] == 70 and me.values["3pUsage"] == 40 and me.id in lg.teams()[team]["ids"]
        assert me.values["Inactive"] == 0

        lg.set(me, "JumpShot", 66)
        lg.save()
        sync = Change("sync:p_1:x", "sync", {"pid": "p_1", "league": "prep", "team": "T01", "slot": stamp.payload["slot"],
                                            "fid": seat_id, "name": "Marcus Cheezey-Jones", "dob": DOB,
                                            "d_ratings": {"JumpShot": 2, "Handling": 1},
                                            "d_potentials": {"PotJumpShot": -3}, "d_tendencies": {"Fouling": 5}})
        writer.apply(folder, "prep", [sync])
        me = LeagueDat.open(folder / "league.dat").by_id[seat_id]
        assert me.values["JumpShot"] == 68, "deltas land on top of what the game did"
        assert me.values["Handling"] == 46 and me.values["PotJumpShot"] == 68 and me.values["Fouling"] == 40

        grow = Change("sync:p_1:h", "sync", {"pid": "p_1", "league": "prep", "team": "T01", "slot": stamp.payload["slot"],
                                            "fid": seat_id, "name": "Marcus Cheezey-Jones", "dob": DOB, "height": 80,
                                            "d_ratings": {"Blocking": 2}})
        assert writer.apply(folder, "prep", [grow]).applied == [grow.id]
        me = LeagueDat.open(folder / "league.dat").by_id[seat_id]
        assert me.values["Height"] == 80 and me.values["JumpShot"] == 68, "a height sync writes the new height only"

        vacate = Change("vacate:p_1:prep", "vacate", {"pid": "p_1", "league": "prep", "slot": stamp.payload["slot"],
                                                      "fid": seat_id, "name": "Marcus Cheezey-Jones", "dob": DOB})
        writer.apply(folder, "prep", [vacate])
        back = LeagueDat.open(folder / "league.dat").by_id[seat_id]
        assert back.name == seat_name and back.dob == seat_dob and is_reserve(back) and back.values["Height"] == 72
        assert back.values["Inactive"] == -1


def test_a_bad_change_fails_alone():
    with tempfile.TemporaryDirectory() as tmp:
        folder, seat = make_save(Path(tmp))
        lg = LeagueDat.open(folder / "league.dat")
        other = next(p for p in lg.players if p.team == seat.team and p.id != seat.id)
        writer = writer_for(tmp, "prep", 3)
        bad = Change("stamp:p_2:prep:T01", "stamp", dict(payload(other, "prep", ratings()), pid="p_2"))
        good = Change("stamp:p_1:prep:T01", "stamp", payload(seat, "prep", ratings()))
        result = writer.apply(folder, "prep", [bad, good])
        assert result.applied == [good.id] and "not a reserve" in result.failed[bad.id], result
        lg = LeagueDat.open(folder / "league.dat")
        assert lg.by_id[seat.id].name == "Marcus Cheezey-Jones" and lg.by_id[other.id].name == other.name


def test_twenty_team_pro_save_stamps_without_touching_depth():
    with tempfile.TemporaryDirectory() as tmp:
        folder, seat = make_save(Path(tmp), "pro", teams=20, per_team=3, seat_id=105)
        writer = writer_for(tmp, "pro", 20)
        assert not writer.config.rehearsed_depth
        before = depth_bytes(LeagueDat.open(folder / "league.dat"))
        stamp = Change("stamp:p_1:pro:T06", "stamp", payload(seat, "pro", ratings()))
        result = writer.apply(folder, "pro", [stamp])
        assert result.applied == [stamp.id] and not result.failed, result
        lg = LeagueDat.open(folder / "league.dat")
        me = lg.by_id[seat.id]
        assert me.name == "Marcus Cheezey-Jones" and me.values["Inactive"] == 0 and me.values["JumpShot"] == 64
        assert depth_bytes(lg) == before, "the 20-team depth charts are left to the game's coach"

        vacate = Change("vacate:p_1:pro", "vacate", {"pid": "p_1", "league": "pro", "slot": stamp.payload["slot"],
                                                     "fid": seat.id, "name": "Marcus Cheezey-Jones", "dob": DOB})
        result = writer.apply(folder, "pro", [vacate])
        assert result.applied == [vacate.id], result
        lg = LeagueDat.open(folder / "league.dat")
        assert lg.by_id[seat.id].name == seat.name and is_reserve(lg.by_id[seat.id]) and depth_bytes(lg) == before


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
