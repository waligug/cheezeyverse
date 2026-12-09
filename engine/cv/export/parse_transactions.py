import re

from .parse_common import parse_us_date, team_ref

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}
SIGN = re.compile(r"^(Re-sign|Sign) (PG|SG|SF|PF|C) (.+?) for \$([\d,]+) over (\w+) years?\.?$")
CUT = re.compile(r"^Cut (PG|SG|SF|PF|C) (.+?)\.?$")
ACTIVATE = re.compile(r"^Activate (PG|SG|SF|PF|C) (.+?)\.?$")
INACTIVE = re.compile(r"^Place (PG|SG|SF|PF|C) (.+?) on inactive list\.?$")


def classify(text):
    if m := SIGN.match(text):
        kind = "re_sign" if m.group(1) == "Re-sign" else "sign"
        word = m.group(5).lower()
        years = NUMBER_WORDS.get(word, int(word) if word.isdigit() else None)
        return {"kind": kind, "pos": m.group(2), "name": m.group(3), "salary": int(m.group(4).replace(",", "")), "years": years}
    for pattern, kind in ((CUT, "cut"), (ACTIVATE, "activate")):
        if m := pattern.match(text):
            return {"kind": kind, "pos": m.group(1), "name": m.group(2)}
    if m := INACTIVE.match(text):
        return {"kind": "inactive", "pos": m.group(1), "name": m.group(2)}
    if text.startswith(("Hired", "Gave", "GM ")):
        return {"kind": "staff"}
    return {"kind": "other"}


def parse_transactions(page):
    out = []
    for row in page.rows:
        if len(row.cells) < 3 or not row.cells[1].href:
            continue
        when = parse_us_date(row.cells[0].text)
        if when:
            out.append({"date": when, **team_ref(row.cells[1]), "text": row.cells[2].text,
                        **classify(row.cells[2].text)})
    return out
