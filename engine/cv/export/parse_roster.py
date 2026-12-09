import re

from .htmltables import as_float, as_int, sections
from .parse_common import height_inches, player_ref, table_records

RATING_COLUMNS = ["ins", "jps", "fts", "3ps", "hnd", "pas", "orb", "drb", "psd", "prd", "stl", "blk", "qkn",
                  "jmp", "str", "sta"]
STAT_COLUMNS = {"min": "mpg", "pts": "pts", "orb": "oreb", "reb": "reb", "ast": "ast", "stl": "stl", "blk": "blk",
                "to": "tov", "tos": "tov", "pf": "pf", "pfs": "pf", "+/-": "plus_minus"}


def _by_player(rows):
    return {r.cells[1].href: (r, d) for r, d in table_records(rows) if len(r.cells) > 1 and r.cells[1].href} \
        if rows and rows[0].texts()[0] == "#" else \
        {r.cells[0].href: (r, d) for r, d in table_records(rows) if r.cells and r.cells[0].href}


def _averages(record):
    out = {key: as_float(record.get(src, "0")) for src, key in STAT_COLUMNS.items() if src in record}
    return {"gp": as_int(record.get("g")), "gs": as_int(record.get("gs")), **out}


def _shooting(record):
    keys = {"fgm": "fgm", "fga": "fga", "ftm": "ftm", "fta": "fta", "3pm": "tpm", "3pa": "tpa"}
    return {out: as_int(record[src]) for src, out in keys.items() if src in record}


def _efficiency(record):
    keys = {"ts%": "ts", "astr": "ast_rate", "tor": "tov_rate", "usg": "usage", "per": "per", "va": "va",
            "ewa": "ewa", "o eff": "off_eff", "d eff": "def_eff"}
    return {out: as_float(record[src]) for src, out in keys.items() if src in record}


def parse_roster(page):
    """One team page: {team_name, w, l, players:[...]}. Players merge bio, grades, season and career tables by
    the id in their link; current ratings here are letter grades, the codec holds the numbers."""
    parts = dict(sections(page.rows))
    name, w, l = "", 0, 0
    for row in page.rows[:3]:
        if m := re.match(r"^(.+?)\s+(\d+)\s*-\s*(\d+)$", row.texts()[-1]):
            name, w, l = m.group(1), int(m.group(2)), int(m.group(3))
            break
    players, order = {}, []
    for row, rec in table_records(parts.get("Roster", [])):
        cell = row.cells[1] if len(row.cells) > 1 else None
        if not cell or not cell.href:
            continue
        fid = player_ref(cell)["fbpb_id"]
        order.append(fid)
        players[fid] = {**player_ref(cell), "number": as_int(rec.get("#")), "pos": rec.get("pos", ""),
                        "age": as_int(rec.get("age")), "height": height_inches(rec.get("height", "")),
                        "weight": as_int(rec.get("weight")), "exp": as_int(rec.get("exp")),
                        "college": rec.get("college", ""), "hometown": rec.get("hometown", ""),
                        "grades": {}, "pot_grades": {}, "season": {}, "career": {}, "contract": []}
    for section, field in (("Attributes", "grades"), ("Potentials", "pot_grades")):
        for row, rec in table_records(parts.get(section, [])):
            fid = player_ref(row.cells[1])["fbpb_id"] if len(row.cells) > 1 else ""
            if fid in players:
                players[fid][field] = {c: rec[c] for c in RATING_COLUMNS if c in rec}
                if field == "grades":
                    players[fid]["tier_colors"] = [row.cells[6].bg, row.cells[7].bg]
    for section, field, reader in (
            ("Season Stats", "season", _averages), ("Season Shooting", "season", _shooting),
            ("Season Efficiency", "season", _efficiency), ("Career Stats", "career", _averages),
            ("Career Shooting", "career", _shooting), ("Career Efficiency", "career", _efficiency)):
        for row, rec in table_records(parts.get(section, [])):
            fid = player_ref(row.cells[0])["fbpb_id"] if row.cells else ""
            if fid in players:
                players[fid][field].update(reader(rec))
    contract_rows = parts.get("Contract", [])
    years = [t for t in (contract_rows[0].texts()[1:] if contract_rows else []) if t.isdigit()]
    for row in contract_rows[1:]:
        fid = player_ref(row.cells[0])["fbpb_id"] if row.cells else ""
        if fid in players:
            salaries = [as_int(t) for t in row.texts()[1:1 + len(years)]]
            players[fid]["contract"] = [{"year": int(y), "salary": s} for y, s in zip(years, salaries) if s]
    injured = [r.texts() for r in parts.get("Unavailable Players", [])[1:]]
    return {"team_name": name, "w": w, "l": l, "players": [players[i] for i in order], "unavailable": injured}
