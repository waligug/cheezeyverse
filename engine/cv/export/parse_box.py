import re

from .htmltables import as_int
from .parse_common import player_ref

PAIR_COLUMNS = {"fg": ("fgm", "fga"), "3p": ("tpm", "tpa"), "3pt": ("tpm", "tpa"), "ft": ("ftm", "fta")}
SINGLE_COLUMNS = {"min": "min", "pts": "pts", "reb": "reb", "reb.": "reb", "ast": "ast", "stl": "stl", "blk": "blk",
                  "to": "tov", "tov": "tov", "pf": "pf", "orb": "oreb", "oreb": "oreb"}


def _split_pair(text):
    match = re.match(r"^(\d+)\s*[-/]\s*(\d+)$", text.strip())
    return (int(match.group(1)), int(match.group(2))) if match else (0, 0)


def _player_line(headers, row):
    line = {"min": 0, "pts": 0, "reb": 0, "ast": 0, "stl": 0, "blk": 0, "tov": 0, "pf": 0,
            "fgm": 0, "fga": 0, "tpm": 0, "tpa": 0, "ftm": 0, "fta": 0}
    texts = row.texts()
    for index, header in enumerate(headers):
        if index >= len(texts):
            break
        if header in PAIR_COLUMNS:
            line[PAIR_COLUMNS[header][0]], line[PAIR_COLUMNS[header][1]] = _split_pair(texts[index])
        elif header in SINGLE_COLUMNS:
            line[SINGLE_COLUMNS[header]] = as_int(texts[index])
    return line


def parse_box(page):
    """Best-effort box score: {teams:[{name, quarters, players:[...]}]}. Written without a sample box page
    (the fixtures have none), so it keys on header names: Min and Pts mark a player table, a row of 1-4/OT
    plus a total marks the line score, and a lone text row above either names the team."""
    teams, last_title, pending_quarters = [], "", {}
    headers = None
    for row in page.rows:
        texts = row.texts()
        lowered = [t.strip().lower().rstrip(".") for t in texts]
        if "min" in lowered and "pts" in lowered:
            headers = lowered
            teams.append({"name": last_title, "quarters": pending_quarters.get(last_title, []), "players": []})
        elif lowered[:1] == [""] and {"1", "2", "3", "4"} <= set(lowered):
            headers = None
            pending_quarters["_header"] = lowered
        elif len(row.cells) >= 5 and re.match(r"^\d+$", texts[-1] or "") and all(re.match(r"^\d+$", t) for t in texts[1:] if t) \
                and texts[0] and "_header" in pending_quarters:
            pending_quarters[texts[0]] = [int(t) for t in texts[1:-1] if t]
        elif headers and row.cells and row.cells[0].href and teams:
            who = player_ref(row.cells[0])
            teams[-1]["players"].append({**who, "pos": "", **_player_line(headers, row)})
        elif len(row.filled) == 1 and not row.filled[0].href:
            last_title = re.sub(r"\s*\(.*\)$", "", row.filled[0].text)
            headers = None
    return {"teams": teams}
