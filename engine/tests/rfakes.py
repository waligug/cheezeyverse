import atexit
import os
import shutil
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv import config as cfgmod  # noqa: E402
from cv.runner.adapters import Services  # noqa: E402
from cv.runner.notify import EventLog  # noqa: E402
from cv.runner.protocols import Change, Step  # noqa: E402


class Crash(BaseException):
    """Stands in for a power cut: nothing in the runner may catch it."""


def temp_dir(prefix="cv-test-"):
    path = tempfile.mkdtemp(prefix=prefix)
    atexit.register(shutil.rmtree, path, True)
    return Path(path)


def make_config(tmp: Path | None = None, **env):
    tmp = Path(tmp or temp_dir())
    docs = tmp / "docs"
    for i, name in enumerate(("CV_Prep", "CV_College", "CV_Pro")):
        d = docs / "leaguedata" / name
        d.mkdir(parents=True)
        (d / "league.dat").write_bytes(f"{name}|day0".encode())
        (d / "saveinfo.dat").write_bytes(struct.pack("<2d", 0.5, 46000.0 + i))
        (d / "html").mkdir()
        (d / "html" / "index.htm").write_text("old")
    base = {"CV_DATA_DIR": str(tmp / "var"), "CV_DOCS_DIR": str(docs), "CV_RETRY_WAIT": "0",
            "CV_WEB_DATA_DIR": str(tmp / "web-data"), "CV_BACKUPS_KEEP": "3"}
    base.update(env)
    return cfgmod.load(env=base, dotenv=None)


class FakeGame:
    def __init__(self, config, fail=None, crash=None):
        self.cfg, self.fail, self.crash = config, dict(fail or {}), dict(crash or {})
        self.active = None
        self.calls = []
        self.closed = 0
        self.leagues_seen = []

    def healthy(self):
        return self.active is not None

    def close(self, force=False):
        self.closed += 1
        self.active = None

    def load(self, save_name):
        self.calls.append(("load", save_name))
        self.active = save_name

    def run_phase(self, kind, days=0, days_left=None, on_day=None, league=None):
        self.calls.append(("phase", self.active, kind, days, days_left))
        self.leagues_seen.append(league)
        self._maybe("phase")
        return days

    def save(self):
        self.calls.append(("save", self.active))
        path = self.cfg.leaguedata / self.active / "league.dat"
        if self.crash.pop(("save-partial", self.active), None):
            path.write_bytes(path.read_bytes()[:5])
            raise Crash()
        self._maybe("save")
        path.write_bytes(path.read_bytes() + b"|simmed")
        os.utime(path, (path.stat().st_atime, path.stat().st_mtime + 3))
        if self.crash.pop(("after-save", self.active), None):
            raise Crash()
        return path

    def export_html(self):
        self.calls.append(("html", self.active))
        self._maybe("html")
        if self.crash.pop(("html", self.active), None):
            raise Crash()
        out = self.cfg.leaguedata / self.active / "html"
        (out / "index.htm").write_text("new")
        return out

    def _maybe(self, where):
        if self.fail.get((where, self.active), 0) > 0:
            self.fail[(where, self.active)] -= 1
            raise RuntimeError(f"{where} failed for {self.active}")

    def count(self, kind, league=None):
        return sum(1 for c in self.calls if c[0] == kind and (league is None or c[1] == league))


class FakeSeason:
    def __init__(self, kind="regular", days=14, days_left=40):
        self.kind, self.days, self.days_left = kind, days, days_left
        self.recorded = []

    def next_step(self, leagues):
        return Step(f"s1-{self.kind}-{len(self.recorded) + 1:02d}", self.kind, self.days, tuple(leagues),
                    {k: self.days_left for k in leagues}, "test step")

    def record_step(self, step, results):
        self.recorded.append((step.key, {k: r.days_simmed for k, r in results.items()}))


class FakeStore:
    def __init__(self, extra=None):
        self.applied = {}
        self.extra = extra or {}

    def pending_changes(self, league):
        done = set(self.applied.get(league, []))
        made = [Change(f"{league}-a", "node", {}), Change(f"{league}-b", "slider", {})]
        made += [Change(cid, cid.split(":")[0], payload) for cid, payload in self.extra.get(league, [])]
        return [c for c in made if c.id not in done]

    def mark_applied(self, league, ids):
        self.applied.setdefault(league, []).extend(ids)


class FakeWriter:
    def __init__(self, crash_on=None, short=False, fail_on=None):
        self.calls = []
        self.crash_on, self.short, self.fail_on = crash_on, short, fail_on

    def apply(self, save_dir, league, changes):
        self.calls.append(league)
        path = Path(save_dir) / "league.dat"
        if self.crash_on == league:
            self.crash_on = None
            path.write_bytes(path.read_bytes() + b"|half")
            raise Crash()
        if self.fail_on == league:
            self.fail_on = None
            raise RuntimeError(f"the {league} save refused the write")
        path.write_bytes(path.read_bytes() + b"|applied")
        ids = [c.id for c in changes]
        return ids[:-1] if self.short else ids


class FakeExporter:
    def __init__(self):
        self.calls = []

    def export(self, step, results, out_dir):
        self.calls.append(step.key)
        return []


def make_services(config, game=None, season=None, store=None, writer=None, exporter=None):
    published, events = [], EventLog(config.events_path)

    def publish(cfg, message):  # a publisher that finishes at once and says so, like run.py publish
        published.append(message)
        events.emit("publish_done", pushed=True, message=message)
        return 4242
    svc = Services(config, season or FakeSeason(), store or FakeStore(), writer or FakeWriter(),
                   exporter or FakeExporter(), events, game or FakeGame(config), publish)
    svc.published = published
    return svc


def dat(config, name):
    return (config.leaguedata / name / "league.dat").read_bytes().decode()
