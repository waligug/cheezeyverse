from .htmltables import as_float, as_int
from .parse_common import team_ref


def parse_standings(page):
    """[{division, team_ref, team_name, w, l, pct, gb, home, road, div, conf, pf, pa, diff, streak, last10}]"""
    out, division = [], ""
    for row in page.rows:
        cells = row.cells
        texts = row.texts()
        if len(texts) > 2 and texts[1] == "W" and texts[2] == "L":
            division = texts[0]
            continue
        if len(cells) < 14 or not cells[0].href:
            continue
        gb = texts[4]
        out.append({
            "division": division, **team_ref(cells[0]),
            "w": as_int(texts[1]), "l": as_int(texts[2]), "pct": as_float(texts[3]),
            "gb": 0.0 if gb in ("-", "") else as_float(gb), "home": texts[5], "road": texts[6],
            "div": texts[7], "conf": texts[8], "pf": as_float(texts[9]), "pa": as_float(texts[10]),
            "diff": as_float(texts[11]), "streak": texts[12], "last10": texts[13],
        })
    return out
