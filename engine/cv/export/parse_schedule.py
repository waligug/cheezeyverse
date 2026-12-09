import re

from .parse_common import parse_us_date

BOX_LINK = re.compile(r"box(\d+-\d+)\.htm")
PLAYED = re.compile(r"^(@?)\s*(.+?)\s+(\d+),\s+(@?)\s*(.+?)\s+(\d+)$")
UNPLAYED = re.compile(r"^(.+?)\s+@\s+(.+)$")
PHASES = {"preseason": "preseason", "regular season": "regular", "playoffs": "playoffs"}


def _played(text):
    match = PLAYED.match(text)
    if not match:
        return None
    at1, name1, score1, at2, name2, score2 = match.groups()
    if at2 and not at1:
        return {"home": name2, "away": name1, "home_score": int(score2), "away_score": int(score1)}
    return {"home": name1, "away": name2, "home_score": int(score1), "away_score": int(score2)}


def parse_schedule(page):
    """Every game with phase, date and box reference. Unplayed games read `Away @ Home`; played ones put an
    @ before the HOME team's name."""
    games, phase, when = [], "regular", None
    for row in page.rows:
        if len(row.cells) != 1:
            continue
        cell = row.cells[0]
        if cell.cls == "tableheader":
            phase = PHASES.get(cell.text.lower(), phase)
        elif cell.cls == "header":
            when = parse_us_date(cell.text)
        elif cell.cls == "main" and when:
            box = m.group(1) if (m := BOX_LINK.search(cell.href)) else ""
            result = _played(cell.text)
            if result is None:
                match = UNPLAYED.match(cell.text)
                if not match:
                    continue
                result = {"home": match.group(2), "away": match.group(1), "home_score": None, "away_score": None}
            games.append({**result, "phase": phase, "date": when, "box": box, "played": result["home_score"] is not None})
    return games


def assign_days(games):
    """FBPB3's season day counts calendar days from the first preseason date (box<day>-<n> confirms it)."""
    if not games:
        return games
    first = min(g["date"] for g in games)
    taken = {}
    for g in games:
        g["day"] = (g["date"] - first).days + 1
    for g in games:
        slot = None
        if g["box"]:
            day, _, n = g["box"].partition("-")
            g["day"] = int(day)
            slot = int(n) - 1 if n.isdigit() else None
        used = taken.setdefault(g["day"], set())
        if slot is None or slot in used:
            slot = next(i for i in range(len(games) + 1) if i not in used)
        used.add(slot)
        g["slot"] = slot
    return games
