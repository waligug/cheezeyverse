"""Home's leader line, leaders.json and the Leagues leaders page (stats.json) must rank the same qualified rows."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from cv.export import export_site  # noqa: E402
from test_export_records import check, line, player, source  # noqa: E402

WEB = Path(__file__).resolve().parents[2] / "web" / "js" / "stats"
JS = """import fs from 'node:fs';
const { rankPlayers } = await import(process.argv[1]);
const { decode } = await import(process.argv[2]);
const stats = JSON.parse(fs.readFileSync(0, 'utf8'));
const rows = decode(stats).map((p) => ({ ...p, fg_pct: p.fga ? p.fgm / p.fga : null }));
const out = {};
for (const stat of ['pts', 'reb', 'ast', 'stl', 'blk', 'fg_pct']) {
  out[stat] = rankPlayers(rows, { stat, mode: 'pg', qualified: true, rules: stats.qualify }).slice(0, 10)
    .map((p) => [p.sid, p.name, p.value.toFixed(stat === 'fg_pct' ? 3 : 1)]);
}
console.log(JSON.stringify(out));"""


def js_boards(stats):
    """The real web/js/stats/leaders.js ranking (Qualified only, per game) over a stats.json, top ten per stat."""
    args = ["node", "--input-type=module", "-e", JS, (WEB / "leaders.js").as_uri(), (WEB / "calc.js").as_uri()]
    return json.loads(subprocess.run(args, input=json.dumps(stats), capture_output=True, text=True, check=True).stdout)


def file_board(category, ids=None):
    places = 3 if category["key"].endswith("_pct") else 1
    return [[ids(r) if ids else None, r["name"], f'{r["value"]:.{places}f}'] for r in category["rows"]]


def page_board(stats, key):
    """What web/js/stats/leaders.js shows with Qualified only on."""
    return [name for _, name, _ in js_boards(stats)[key]]


def test_leaders_use_the_page_rows(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    short = player(1, "Short Stint", line(6, 40.0))
    star = player(2, "Steady Star", line(13, 20.0))
    other = player(3, "Role Guy", line(13, 9.0))
    src = source("prep", 2026, {"1": [short, star], "2": [other]}, played=13, length=30)
    src.leaders = [{"key": "pts", "label": "Points", "rows": [
        {"rank": 1, "fbpb_id": "9", "name": "Waived Guy", "team_ref": "1", "team_name": "Harbor", "value": 44.0},
        {"rank": 2, "fbpb_id": "1", "name": "Short Stint", "team_ref": "1", "team_name": "Harbor", "value": 40.0},
        {"rank": 3, "fbpb_id": "2", "name": "Steady Star", "team_ref": "1", "team_name": "Harbor", "value": 20.0}]},
        {"key": "reb", "label": "Rebounds", "rows": [
            {"rank": 1, "fbpb_id": "1", "name": "Short Stint", "team_ref": "1", "team_name": "Harbor", "value": 3.0}]}]
    export_site([src], out, state, ran_at="x")
    league = out / "leagues" / "prep"
    stats = json.loads((league / "stats.json").read_text())
    want = page_board(stats, "pts")
    check(want[0] == "Steady Star", want)
    leaders = json.loads((league / "leaders.json").read_text())
    pts = next(c for c in leaders["categories"] if c["key"] == "pts")
    check([r["name"] for r in pts["rows"]] == want, pts["rows"])
    check(pts["rows"][0]["value"] == 20.0 and pts["rows"][0]["player_id"], pts["rows"][0])
    reb = next(c for c in leaders["categories"] if c["key"] == "reb")
    check(all(r["name"] != "Short Stint" for r in reb["rows"]), reb)
    home = json.loads((out / "home.json").read_text())
    said = [h["text"] for h in home["headlines"] if "scoring" in h["text"]]
    check(said == ["Steady Star leads the prep league in scoring at 20.0 a game."], said)


def test_index_carries_the_jersey(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    friend = {**player(2, "Dodger Manson", line(13, 9.0)), "number": 3}
    src = source("prep", 2026, {"1": [friend]}, played=13, length=30)
    look = {"skin": "s2", "hair": 4}
    export_site([src], out, state, friends={"prep:2": {"avatar": look, "bio": None}}, ran_at="x")
    entry = next(p for p in json.loads((out / "players" / "index.json").read_text())["players"] if p["name"] == "Dodger Manson")
    page = json.loads((out / "players" / f"{entry['id']}.json").read_text())
    check(page["number"] == 3 and entry["number"] == 3, entry)
    check(entry["avatar"] == {**look, "number": 3}, entry["avatar"])


def test_ties_go_to_the_stable_key_on_both_sides(tmp):
    out, state = Path(tmp) / "out", Path(tmp) / "state"
    same = dict(pts=20.0, fgm=100, fga=200)
    zed, aaron, mike = player(4, "Zed Tied", line(13, **same)), player(30, "Aaron Tied", line(13, **same)), \
        player(25, "Mike Tied", line(13, **same))
    src = source("prep", 2026, {"1": [zed, aaron], "2": [mike]}, played=13, length=30)
    src.leaders = [{"key": k, "label": k, "rows": []} for k in ("pts", "reb", "ast", "stl", "blk")]
    export_site([src], out, state, ran_at="x")
    league = out / "leagues" / "prep"
    stats = json.loads((league / "stats.json").read_text())
    site = js_boards(stats)
    leaders = {c["key"]: c for c in json.loads((league / "leaders.json").read_text())["categories"]}
    check([r[1] for r in site["pts"]] == ["Mike Tied", "Aaron Tied", "Zed Tied"], site["pts"])
    for key in ("pts", "reb", "ast", "stl", "blk", "fg_pct"):
        check([r[1:] for r in site[key]] == [r[1:] for r in file_board(leaders[key])], (key, site[key], leaders[key]))


def test_halves_round_up_like_the_site(tmp=None):
    from cv.export.qualify import shown
    check([shown(1.25, 1), shown(1.75, 1), shown(0.5625, 3), shown(1.15, 1)] == [1.3, 1.8, 0.563, 1.1])


def snapshot_sources(folder, tmp):
    """worlds.json and box_lines.json from a live save, turned back into the source.json each league's sim writes."""
    from cv.export import load_league_folder
    from cv.zengm import source as zsource, world
    worlds = json.loads((folder / "worlds.json").read_text())
    out = []
    for key, x in worlds.items():
        w = x["world"]
        lengths = dict(preseason=w["first_regular"] - 1, regular=w["first_playoff"] - w["first_regular"])
        w["schedule"], w["boxes"] = world.new_season(key, w["season"], w["teams"], lengths)["schedule"], {}
        zsource.write_source(Path(tmp) / key, w)
        out.append((load_league_folder(Path(tmp) / key, key, w["season"]), w))
    return out


def test_live_snapshot_boards_match_the_site(tmp):
    """Set CV_LEADER_SNAPSHOT to a folder with worlds.json and box_lines.json (a copy of the live leagues)."""
    folder = Path(os.environ.get("CV_LEADER_SNAPSHOT") or "-")
    if not (folder / "worlds.json").exists():
        print("  skip: CV_LEADER_SNAPSHOT has no worlds.json")
        return
    from cv.export.build_gamelog import build_league_stats
    from cv.export.context import build_context
    from cv.export.idmap import IdMap
    from cv.export.qualify import leaders_of
    for src, w in snapshot_sources(folder, Path(tmp) / "src"):
        ctx = build_context(src, IdMap(Path(tmp) / f"{src.key}_ids.json"))
        stats = build_league_stats(ctx)
        rows = [dict(zip(stats["cols"], r)) for r in stats["rows"]]
        raw = w["stats"]
        for r in rows:
            exact = {k: raw[r["sid"]][k] for k in ("pts", "reb", "oreb", "ast", "stl", "blk", "tov", "pf", "min")}
            check({k: r[k] for k in exact} == exact, (src.key, r["sid"], exact, r))
        site = js_boards(stats)
        compared = 0
        for cat in leaders_of(src):
            if cat["key"] in site:
                mine = file_board(cat, lambda r: r["fbpb_id"])
                check(mine == site[cat["key"]], (src.key, cat["key"], mine, site[cat["key"]]))
                compared += 1
        check(compared == 6, (src.key, compared))
        print(f"  {src.key}: {len(rows)} stat rows exact, 6 boards match the site")


def run():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            print(name)
            with tempfile.TemporaryDirectory() as tmp:
                fn(tmp)
    print("all leader parity tests passed")


if __name__ == "__main__":
    run()
