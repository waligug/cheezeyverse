from .htmltables import as_float, sections
from .parse_common import player_ref, team_ref

LEADER_KEYS = {"minutes": "min", "points": "pts", "rebounds": "reb", "assists": "ast", "steals": "stl",
               "blocks": "blk", "turnovers": "tov", "fg%": "fg_pct", "ft%": "ft_pct", "3p%": "tp_pct"}


def parse_leaders(page):
    out = []
    for title, rows in sections(page.rows):
        key = LEADER_KEYS.get(title.lower())
        if not key:
            continue
        entries = []
        for row in rows[1:]:
            cells = row.cells
            if len(cells) < 5 or not cells[2].href:
                continue
            entries.append({"rank": int(cells[0].text or 0), **player_ref(cells[2]), **team_ref(cells[3]),
                            "value": as_float(cells[4].text)})
        out.append({"key": key, "label": title, "rows": entries})
    return out


def parse_team_leaders(page):
    out = []
    for title, rows in sections(page.rows)[1:]:
        entries = [{"rank": int(r.cells[0].text or 0), **team_ref(r.cells[2]), "value": as_float(r.cells[3].text)}
                   for r in rows[1:] if len(r.cells) >= 4 and r.cells[2].href]
        out.append({"label": title, "rows": entries})
    return out
