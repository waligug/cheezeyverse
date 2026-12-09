import re

from .htmltables import as_float, as_int, clean_name, sections
from .parse_common import parse_us_date, player_ref, team_ref

TEAM_AWARD = re.compile(r"^(All-League|All-Defense|All-Rookie) (\d)\w+ Team$")
STAFF_AWARDS = ("GM of the Year", "Coach of the Year")


def _line(texts):
    return {"ppg": as_float(texts[4]), "rpg": as_float(texts[5]), "apg": as_float(texts[6]),
            "spg": as_float(texts[7]), "bpg": as_float(texts[8])} if len(texts) > 8 and texts[4] else {}


def parse_season_awards(page):
    """[{award, group, tier, pos, fbpb_id, name, team_*, ppg..bpg}]; group is major, all_league, all_defense,
    all_rookie or staff."""
    out = []
    for row in page.rows:
        cells = row.cells
        if len(cells) < 4 or not cells[3].href or cells[0].text in ("Award", ""):
            continue
        award = cells[0].text
        match = TEAM_AWARD.match(award)
        group = match.group(1).lower().replace("-", "_") if match else "staff" if award in STAFF_AWARDS else "major"
        who = player_ref(cells[2])
        out.append({"award": award, "group": group, "tier": int(match.group(2)) if match else 0,
                    "pos": cells[1].text, **who, **team_ref(cells[3]), **_line(row.texts())})
    return out


def parse_weekly_awards(page):
    out = []
    for title, rows in sections(page.rows)[1:]:
        entries = []
        for row in rows[1:]:
            cells = row.cells
            when = parse_us_date(cells[0].text) if cells else None
            if when and len(cells) > 3 and cells[2].href:
                entries.append({"date": when, "pos": cells[1].text, **player_ref(cells[2]), **team_ref(cells[3]),
                                **_line(row.texts())})
        out.append({"award": title, "rows": entries})
    return out


def parse_champions(page):
    out = []
    for row in page.rows:
        cells = row.cells
        if len(cells) < 6 or not cells[0].text.isdigit() or not cells[1].href:
            continue
        mvp = clean_name(cells[5].text)
        pos, _, name = mvp.partition(" ")
        out.append({"season": int(cells[0].text), "champion": team_ref(cells[1]), "champion_wins": as_int(cells[2].text),
                    "opponent": team_ref(cells[3]), "opponent_wins": as_int(cells[4].text),
                    "mvp_pos": pos if name else "", "mvp": name or mvp})
    return out


def parse_playoffs(page):
    """{season, rounds:[{name, series:[{a:{seed,team_*,wins}, b:{...}}]}]}. A team's round is the number of
    blank cells in front of its seed."""
    season = int(m.group(1)) if (m := re.match(r"^(\d{4})", page.title or "")) else None
    names, entries = [], {}
    for row in page.rows:
        texts = row.texts()
        if len(texts) == 1 and re.match(r"^\d{4} ", texts[0]):
            season = int(texts[0][:4])
        elif any(t.lower().endswith(("round", "finals")) for t in texts):
            names = [t for t in texts if t]
        else:
            lead = next((i for i, c in enumerate(row.cells) if c.text), None)
            if lead is None or not row.cells[lead].text.startswith("#") or lead + 2 >= len(row.cells):
                continue
            entry = {"seed": int(row.cells[lead].text[1:] or 0), **team_ref(row.cells[lead + 1]),
                     "wins": as_int(row.cells[lead + 2].text)}
            # the column drifts in later rounds (one row has a blank spanning 8 columns), so clamp
            column = sum(c.colspan for c in row.cells[:lead]) - 1
            entries.setdefault(max(0, min(column, max(len(names) - 1, 0))), []).append(entry)
    rounds = []
    for index in sorted(entries):
        teams = entries[index]
        series = [{"a": teams[i], "b": teams[i + 1]} for i in range(0, len(teams) - 1, 2)]
        rounds.append({"name": names[index] if index < len(names) else f"Round {index + 1}", "series": series})
    return {"season": season, "rounds": rounds}
