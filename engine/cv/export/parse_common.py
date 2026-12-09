import re
from datetime import date

from .htmltables import as_float, as_int, clean_name, link_id

POSITIONS = ("PG", "SG", "SF", "PF", "C")


def unique_headers(texts):
    seen, out = {}, []
    for text in texts:
        key = text.strip().lower()
        seen[key] = seen.get(key, 0) + 1
        out.append(key if seen[key] == 1 else f"{key}#{seen[key]}")
    return out


def table_records(rows):
    """Header row then data rows -> [(row, {header: text})]; repeated headers become pct, pct#2, ..."""
    if not rows:
        return []
    headers = unique_headers(rows[0].texts())
    return [(row, dict(zip(headers, row.texts()))) for row in rows[1:]]


def parse_us_date(text):
    match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", text.strip())
    if not match:
        return None
    month, day, year = (int(g) for g in match.groups())
    year += 2000 if year < 100 else 0
    try:
        return date(year, month, day)
    except ValueError:
        return None


def height_inches(text):
    match = re.match(r"^(\d+)-(\d+)$", text.strip())
    return int(match.group(1)) * 12 + int(match.group(2)) if match else 0


def player_ref(cell):
    return {"fbpb_id": link_id(cell.href), "name": clean_name(cell.text)}


def team_ref(cell):
    return {"team_ref": link_id(cell.href), "team_name": re.sub(r"^[*xyz]\s*", "", cell.text).strip()}


def number(text):
    return as_float(text) if "." in text else as_int(text)


__all__ = ["POSITIONS", "table_records", "parse_us_date", "height_inches", "player_ref", "team_ref",
           "number", "as_int", "as_float", "clean_name", "link_id"]
