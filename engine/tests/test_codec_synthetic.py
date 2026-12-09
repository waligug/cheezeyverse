import struct
import sys
import tempfile
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))

from cv.codec import CodecError, LeagueDat, find_season_day, rehearsed_writes  # noqa: E402
from cv.codec.constants import POT_OFFSET  # noqa: E402

ARRAY_HEADER = bytes([1, 0, 2, 0, 0, 0, 0, 0, 0, 0])
FRESH = b"\x01\x00\x01\x00" + bytes(48)
FIRST_NAMES = ["Alan", "Brett", "Carl", "Dion", "Eli", "Finn", "Gus", "Hank", "Ivan", "Jude", "Kane", "Leo",
               "Milo", "Nate", "Otis", "Paul", "Quin", "Rhys", "Seth", "Tobi", "Umar", "Vern", "Walt", "Xavi"]


def string(text):
    return struct.pack("<H", len(text)) + text.encode("latin-1")


def int16s(*values):
    return struct.pack(f"<{len(values)}h", *values)


def roster_array(ids):
    count = len(ids) + 1
    return b"\x01\x00" + struct.pack("<ii", count, 0) + int16s(0, *ids)


def player_record(pid, team, position, former_team, marker, contract, archive_seasons=()):
    first, last = FIRST_NAMES[pid % len(FIRST_NAMES)], f"Test{pid}"
    out = bytearray(60)
    if marker:
        out[52:56] = int16s(pid, pid)
    out += string(f"{first} {last}") + string(first) + string(last) + string("")
    out += int16s(70 + pid % 8, 180, 0, 3, 14, 2010 - pid % 5)
    for text in ("State U", "Austin", "Texas", "USA"):
        out += string(text)
    block = bytearray(352)
    block[18:20] = int16s(position)
    block[40:42] = int16s(team)
    block[46:48] = int16s(0 if team >= 1 else -1)
    block[82:84] = int16s(3)
    block[90:100] = ARRAY_HEADER
    block[110:112] = int16s(team)
    block[112:122] = ARRAY_HEADER
    block[224:252] = struct.pack("<7i", *contract)
    block[276:278] = int16s(former_team)
    out += block[:300]
    for season in archive_seasons:
        out += int16s(season, *range(30, 48), 72, 190)
    if not archive_seasons:
        out += FRESH
    out += int16s(*[40 + (pid + i) % 30 for i in range(18)])
    out += int16s(55)
    out += bytes(POT_OFFSET - 38)
    out += int16s(*[60 + (pid + i) % 20 for i in range(12)])
    out += bytes(260)
    return bytes(out)


def depth_blocks(team_ids_by_team):
    out = bytearray()
    for team in sorted(team_ids_by_team):
        ids = team_ids_by_team[team]
        for k in range(5):
            slots = [ids[(i + k) % len(ids)] if i < 60 else ids[0] for i in range(80)]
            slots[70:] = [ids[0]] * 10
            out += b"\0\0" + int16s(*slots)
    return bytes(out)


def build_save(teams=3, per_team=5, free_agents=(), archive=None, day=22, year=2029):
    archive = archive or {}
    taken = {pid for pid, _ in free_agents}
    rostered_ids = [pid for pid in range(100, 100 + teams * per_team + len(taken)) if pid not in taken]
    rostered = [(pid, 1 + i % teams) for i, pid in enumerate(rostered_ids)]
    members = {t: [pid for pid, tt in rostered if tt == t] for t in range(1, teams + 1)}
    agents = {pid: marker for pid, marker in free_agents}
    ids = sorted([pid for pid, _ in rostered] + list(agents))
    team_of = dict(rostered)
    header = bytes(40) + int16s(day, year) + int16s(-1, -1, -1, 0) + bytes(30)
    arrays = roster_array(list(range(1, teams + 1)))
    for t in range(1, teams + 1):
        lineup = (members[t] + [0] * 14)[:14]
        arrays += roster_array(members[t]) + bytes(20) + int16s(*lineup) + bytes(30)
    records = b""
    for pid in ids:
        team = team_of.get(pid, -1)
        records += player_record(pid, team, 1 + pid % 5, 1 if team < 1 else team, agents.get(pid, True),
                                 [1_000_000, 0, 0, 0, 0, 0, 0] if pid % 4 else [0] * 7, archive.get(pid, ()))
    return header + arrays + records + bytes(40) + depth_blocks(members) + bytes(40), members


def open_synthetic(data, folder, name="CV_Test"):
    path = Path(folder) / name / "league.dat"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return LeagueDat.open(path)


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def expect_error(action, text=""):
    try:
        action()
    except CodecError as exc:
        check(text in str(exc), f"wrong message: {exc}")
        return
    raise AssertionError(f"expected CodecError {text!r}")


def test_parse_and_ids(tmp):
    data, members = build_save(free_agents=[(108, True), (112, False)])
    lg = open_synthetic(data, tmp)
    check(len(lg.players) == 17, f"expected 17 players, got {len(lg.players)}")
    check([p.id for p in lg.players] == sorted(p.id for p in lg.players), "ids not ascending")
    check(lg.by_id[100].values["Team"] == 1 and lg.by_id[101].values["Team"] == 2, "teams wrong")
    sources = {p.id: p.id_source for p in lg.players}
    check(sources[100] == "roster" and sources[108] == "marker" and sources[112] == "inferred", sources)
    free = lg.by_id[108]
    check(free.values["Team"] == -1 and free.values["Team2"] == 1, "free agent fields")
    p = lg.by_id[103]
    check(p.name == f"{p.first} {p.last}" and p.dob.startswith("3/14/"), p.dob)
    check(p.contract == [1_000_000, 0, 0, 0, 0, 0, 0], p.contract)
    check(lg.by_id[104].contract == [0] * 7, "unpaid player should read zeros")
    check(lg.season_day() == (22, 2029), lg.season_day())


def test_team_list_is_not_a_roster(tmp):
    data, _ = build_save(teams=3, per_team=3)
    lg = open_synthetic(data, tmp)
    check({p.id for p in lg.players if p.values["Team"] == 1} == {100, 103, 106}, "team 1 ids")


def test_teams_layout(tmp):
    data, members = build_save(free_agents=[(108, True)])
    lg = open_synthetic(data, tmp)
    teams = lg.teams()
    check(sorted(teams) == [1, 2, 3] and lg.depth_score == 1.0, (sorted(teams), lg.depth_score))
    for team, info in teams.items():
        check(info["ids"] == set(members[team]) and info["size"] == len(members[team]), f"team {team}")
        check(len(info["depth_at"]) == 5, "five depth blocks")


def test_season_day_must_be_unique():
    tail = struct.pack("<4h", -1, -1, -1, 0)
    one = bytes(40) + struct.pack("<2h", 5, 2030) + tail
    check(find_season_day(one) == (5, 2030), "single match")
    check(find_season_day(one + bytes(40) + struct.pack("<2h", 6, 2031) + tail) is None, "two matches")
    check(find_season_day(bytes(100)) is None, "no match")
    check(find_season_day(bytes(40) + struct.pack("<2h", 500, 2030) + tail) is None, "day out of range")


def test_set_and_contract(tmp):
    lg = open_synthetic(build_save()[0], tmp)
    p = lg.by_id[100]
    lg.set(p, "JumpShot", 77)
    check(LeagueDat(lg.data).by_id[100].values["JumpShot"] == 77, "set did not persist")
    expect_error(lambda: lg.set(p, "JumpShot", 151), "out of range")
    expect_error(lambda: lg.set(p, "Contract1", 5), "set_contract")
    expect_error(lambda: lg.set(p, "Nope", 5), "unknown field")
    lg.set_contract(p, [1_500_000, 2_000_000])
    check(LeagueDat(lg.data).by_id[100].contract == [1_500_000, 2_000_000, 0, 0, 0, 0, 0], "contract round trip")
    expect_error(lambda: lg.set_contract(p, [1] * 8), "at most")
    expect_error(lambda: lg.set_contract(p, [-1]), "out of range")
    expect_error(lambda: lg.set_contract(p, ["x"]), "not a number")


def test_swap(tmp):
    data, _ = build_save()
    lg = open_synthetic(data, tmp)
    a, b = lg.by_id[100], lg.by_id[101]
    lg.swap_teams(a, b)
    again = LeagueDat(lg.data)
    check(again.by_id[100].values["Team"] == 2 and again.by_id[101].values["Team"] == 1, "swap teams")
    check(100 in again.teams()[2]["ids"] and 101 in again.teams()[1]["ids"], "roster arrays swapped")
    expect_error(lambda: lg.swap_teams(lg.by_id[100], lg.by_id[104]), "different teams")


def test_release_and_sign(tmp):
    data, _ = build_save(free_agents=[(108, True), (112, False)])
    lg = open_synthetic(data, tmp)
    before = len(lg.data)
    lg.release(lg.by_id[100])
    check(len(lg.data) == before - 2, "release removes one roster id")
    after = LeagueDat(lg.data)
    check(after.by_id[100].values["Team"] == -1 and after.by_id[100].values["Team2"] == 1, "release fields")
    check(after.teams()[1]["size"] == 4 and 100 not in after.teams()[1]["ids"], "roster shrank")
    lineup = struct.unpack_from("<14h", after.data, after.teams()[1]["lineup_at"])
    check(100 not in lineup, "lineup still holds released id")
    lg.sign(lg.by_id[108], 1)
    signed = LeagueDat(lg.data)
    p = signed.by_id[108]
    check(p.values["Team"] == 1 and p.values["Team1"] == 1 and p.values["Inactive"] == 0, "sign fields")
    check(p.contract == [1_000_000] * 3 + [0] * 4, p.contract)
    check(108 in signed.teams()[1]["ids"] and signed.teams()[1]["size"] == 5, "roster grew")
    expect_error(lambda: lg.sign(lg.by_id[112], 1), "inferred")
    expect_error(lambda: lg.sign(lg.by_id[101], 1), "already on team")
    expect_error(lambda: lg.release(lg.by_id[112]), "not on a team")


def test_release_many_and_empty_team(tmp):
    lg = open_synthetic(build_save()[0], tmp)
    players = [lg.by_id[100], lg.by_id[103]]
    lg.release_many(players)
    check(LeagueDat(lg.data).teams()[1]["size"] == 3, "release_many")
    expect_error(lambda: lg.release_many([lg.by_id[100], lg.by_id[101]]), "one team")
    mine = [p for p in lg.players if p.values["Team"] == 2]
    expect_error(lambda: lg.release_many(mine), "would be empty")


def test_sign_many_keeps_existing_contract(tmp):
    lg = open_synthetic(build_save(free_agents=[(108, True), (116, True)])[0], tmp)
    lg.set_contract(lg.by_id[108], [250_000, 250_000, 250_000, 250_000])
    lg.release_many([lg.by_id[100]])
    lg.sign_many([(lg.by_id[108], 1), (lg.by_id[116], 1)])
    signed = LeagueDat(lg.data)
    check(signed.by_id[108].contract[:4] == [250_000] * 4, "existing deal repriced")
    check(signed.by_id[116].contract[0] == 1_000_000, "unpaid signing not paid")
    check(signed.teams()[1]["size"] == 6, "two signed, one released")


def test_rename(tmp):
    lg = open_synthetic(build_save()[0], tmp)
    old_length = len(lg.data)
    lg.rename(lg.by_id[100], "Bartholomew", "Quickfoot")
    check(len(lg.data) != old_length, "name change should change length")
    renamed = LeagueDat(lg.data)
    check(renamed.by_id[100].name == "Bartholomew Quickfoot", renamed.by_id[100].name)
    check(sorted(renamed.by_id) == sorted(LeagueDat(build_save()[0]).by_id), "ids moved")
    expect_error(lambda: lg.rename(lg.by_id[101], "", "Smith"), "unusable")
    expect_error(lambda: lg.rename(lg.by_id[101], "José", "Smith"), "unusable")


def test_dress(tmp):
    lg = open_synthetic(build_save()[0], tmp)
    p = lg.by_id[100]
    lg.set(p, "Inactive", -1)
    lg.dress(p)
    check(LeagueDat(lg.data).by_id[100].values["Inactive"] == 0, "dress clears inactive")


def test_archive_rows(tmp):
    lg = open_synthetic(build_save(archive={100: (2026, 2027, 2028)})[0], tmp)
    rows = lg.archive_rows(lg.by_id[100])
    check([r["season"] for r in rows] == [2026, 2027, 2028], rows)
    check(rows[0]["height"] == 72 and rows[0]["weight"] == 190, rows[0])
    check(lg.archive_rows(lg.by_id[101]) == [], "fresh player has no archive rows")


def test_save_round_trip_and_backup(tmp):
    data, _ = build_save(free_agents=[(108, True)])
    lg = open_synthetic(data, tmp, "CV_Prep")
    backups = Path(tmp) / "backups"
    lg.save(backups)
    check(lg.path.read_bytes() == data, "untouched save must round trip byte for byte")
    copies = list(backups.glob("*-CV_Prep/league.dat"))
    check(len(copies) == 1 and copies[0].read_bytes() == data, "backup missing or different")
    lg.release(lg.by_id[100])
    lg.save()
    check(LeagueDat.open(lg.path).by_id[100].values["Team"] == -1, "saved edit not read back")
    check(not lg.path.with_suffix(".dat.tmp").exists(), "temp file left behind")


def test_save_rejects_broken_buffer(tmp):
    lg = open_synthetic(build_save()[0], tmp)
    original = lg.path.read_bytes()
    lg.data[lg.players[0].E + 40:lg.players[0].E + 42] = struct.pack("<h", 3)
    lg.players[0].values["Team"] = 3
    expect_error(lambda: lg.save())
    check(lg.path.read_bytes() == original, "failed save must leave the file alone")
    check(not lg.path.with_suffix(".dat.tmp").exists(), "temp file left behind")


def test_twenty_team_save_refuses_depth_writes(tmp):
    lg = open_synthetic(build_save(teams=20, per_team=2)[0], tmp)
    expect_error(lambda: lg.release(lg.by_id[100]), "refusing to release")
    with rehearsed_writes():
        lg.release(lg.by_id[100])
    check(lg.by_id[100].values["Team"] == -1, "rehearsed write did not run")
    expect_error(lambda: lg.release(lg.by_id[101]), "refusing")


def test_matches_v1_byte_for_byte(tmp):
    repo = ENGINE.parent
    sys.path.insert(0, str(repo))
    try:
        from commissioner.codec.league_dat import LeagueDat as V1
    except Exception as exc:
        print(f"  skipped (v1 not importable: {exc})")
        return
    data, _ = build_save(free_agents=[(108, True), (116, True)], archive={100: (2027, 2028)})
    one = open_synthetic(data, tmp, "v1")
    two = open_synthetic(data, tmp, "v2")
    old = V1(one.path)
    check([(p.S, p.E, p.R, p.T1, p.id, p.values, p.contract) for p in old.players]
          == [(p.S, p.E, p.R, p.T1, p.id, p.values, p.contract) for p in two.players], "reads differ")
    check({t: {k: v for k, v in i.items()} for t, i in old.teams().items()} == two.teams(), "teams differ")
    for a, b in ((old, two),):
        a.swap_teams(a.by_id[100], a.by_id[101])
        b.swap_teams(b.by_id[100], b.by_id[101])
        a.release(a.by_id[102])
        b.release(b.by_id[102])
        a.sign(a.by_id[108], 3)
        b.sign(b.by_id[108], 3)
        a.rename(a.by_id[103], "Zed", "Longername")
        b.rename(b.by_id[103], "Zed", "Longername")
        a.release_many([a.by_id[104]])
        b.release_many([b.by_id[104]])
        a.sign_many([(a.by_id[116], 2)])
        b.sign_many([(b.by_id[116], 2)])
        a.dress(a.by_id[105])
        b.dress(b.by_id[105])
    check(bytes(old.data) == bytes(two.data), "v1 and v2 edits produced different bytes")


def run():
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        with tempfile.TemporaryDirectory() as tmp:
            print(name)
            fn(tmp) if fn.__code__.co_argcount else fn()
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    run()
