import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

SECTION_CLASSES = {"tableheader", "newheader", "plainheader"}


@dataclass
class Cell:
    text: str = ""
    href: str = ""
    cls: str = ""
    bg: str = ""
    colspan: int = 1


@dataclass
class Row:
    cells: list = field(default_factory=list)
    cls: str = ""

    def texts(self):
        return [c.text for c in self.cells]

    @property
    def filled(self):
        return [c for c in self.cells if c.text]


@dataclass
class Page:
    title: str
    rows: list


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.title = ""
        self._in_title = False
        self._tables = []

    def _table(self):
        return self._tables[-1] if self._tables else None

    def _close_cell(self):
        t = self._table()
        if t and t["cell"] is not None:
            t["cell"].text = re.sub(r"\s+", " ", t["cell"].text.replace("\xa0", " ")).strip()
            t["row"].cells.append(t["cell"])
            t["cell"] = None

    def _close_row(self):
        self._close_cell()
        t = self._table()
        if t and t["row"] is not None:
            self.rows.append(t["row"])
            t["row"] = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        elif tag == "table":
            self._tables.append({"row": None, "cell": None, "bg": ""})
        elif tag == "tr" and self._table():
            self._close_row()
            self._table()["row"] = Row(cls=a.get("class") or "")
        elif tag in ("td", "th") and self._table():
            t = self._table()
            self._close_cell()
            if t["row"] is None:
                t["row"] = Row()
            if not t["bg"] and a.get("bgcolor"):
                t["bg"] = a["bgcolor"]
            t["cell"] = Cell(cls=a.get("class") or "", bg=a.get("bgcolor") or "",
                             colspan=int(a.get("colspan") or 1) if str(a.get("colspan") or "1").isdigit() else 1)
        elif tag == "a" and self._table() and self._table()["cell"] is not None:
            cell = self._table()["cell"]
            if not cell.href and a.get("href"):
                cell.href = a["href"]
        elif tag == "br" and self._table() and self._table()["cell"] is not None:
            self._table()["cell"].text += " "

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        elif tag in ("td", "th"):
            self._close_cell()
        elif tag == "tr":
            self._close_row()
        elif tag == "table" and self._tables:
            self._close_row()
            finished = self._tables.pop()
            if self._table() and self._table()["cell"] is not None and finished["bg"]:
                self._table()["cell"].bg = finished["bg"]

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        t = self._table()
        if t and t["cell"] is not None:
            t["cell"].text += data


def decode(raw):
    for encoding in ("utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def parse_html(html):
    collector = _Collector()
    collector.feed(html)
    collector.close()
    rows = [r for r in collector.rows if any(c.text for c in r.cells)]
    return Page(re.sub(r"\s+", " ", collector.title).strip(), rows)


def read_page(path):
    return parse_html(decode(Path(path).read_bytes()))


def sections(rows):
    """[(title, rows)] split on single-cell header rows (class tableheader/newheader)."""
    out, current = [], ("", [])
    for row in rows:
        if len(row.filled) == 1 and row.filled[0].cls in SECTION_CLASSES:
            if current[0] or current[1]:
                out.append(current)
            current = (row.filled[0].text, [])
        else:
            current[1].append(row)
    if current[0] or current[1]:
        out.append(current)
    return out


def link_id(href):
    match = re.search(r"(?:player|roster|box|coach)([\d-]+)\.htm", href or "")
    return match.group(1) if match else ""


def clean_name(text):
    return re.sub(r"\s+", " ", text.replace("*", "")).strip()


def as_int(text, default=0):
    try:
        return int(str(text).replace(",", "").replace("$", "").strip())
    except ValueError:
        return default


def as_float(text, default=0.0):
    try:
        return float(str(text).replace(",", "").replace("$", "").strip() or default)
    except ValueError:
        return default
