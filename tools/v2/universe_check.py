#!/usr/bin/env python3
"""Build a fresh ZenGM-mode universe, run N offseasons on it (no games) and report whether it stays realistic:
OVR by league and class each season, name variety, nationality mix. Exit 1 if the audit finds a problem.

    python3 tools/v2/universe_check.py --seasons 15
"""
import argparse
import statistics as st
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))

from cv import config as cfgmod  # noqa: E402
from cv.adapters.bootstrap import new_universe  # noqa: E402
from cv.season import progression as prog  # noqa: E402
from cv.season import contracts as money  # noqa: E402
from cv.season.audit import rating_audit  # noqa: E402
from cv.season.generate import overall  # noqa: E402


def quiet_universe():
    tmp = Path(tempfile.mkdtemp())
    cfg = cfgmod.load(env={"CV_ENGINE": "zengm", "CV_DATA_DIR": str(tmp / "var"), "CV_DOCS_DIR": str(tmp / "docs"),
                           "CV_WEB_DATA_DIR": str(tmp / "web")}, dotenv=None)
    return new_universe(cfg)


def fake_records(uni, season):
    import random
    rng = random.Random(f"records:{season}")
    for team in uni["teams"].values():
        team["wins"] = rng.randint(4, 26)
        team["losses"] = 30 - team["wins"]


def offseason(uni, cfg):
    uni["calendar"]["phase"] = "offseason"
    fake_records(uni, uni["calendar"]["season"])
    prog.run_offseason(uni, cfg, save=lambda *a: None)
    uni["calendar"]["season"] += 1
    uni["calendar"]["phase"] = "preseason"


def table(uni):
    rows = {}
    for p in uni["players"].values():
        if p["status"] == "active" and p.get("team"):
            key = (p["level"], p["class_year"] if p["level"] != "pro" else min(p["age"], 34) // 3 * 3)
            rows.setdefault(p["level"], []).append(overall(p))
            rows.setdefault(key, []).append(overall(p))
    return rows


def line(xs):
    xs = sorted(xs)
    q = lambda f: xs[int(f * (len(xs) - 1))]
    return f"n={len(xs):3d} mean {st.mean(xs):5.1f} p10 {q(.1):5.1f} p50 {q(.5):5.1f} p90 {q(.9):5.1f} max {xs[-1]:5.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, default=15)
    args = ap.parse_args()
    uni = quiet_universe()
    cfg = prog.ProgressionConfig(contracts=True)
    first = uni["calendar"]["season"]
    names = Counter(p["name"].split(" ")[0] for p in uni["players"].values())
    nations = Counter((p["level"], p.get("nationality")) for p in uni["players"].values())
    print("first names: distinct", len(names), "most used", names.most_common(3))
    for level in ("prep", "college", "pro"):
        mix = sorted(((n, c) for (lv, c), n in nations.items() if lv == level), reverse=True)[:8]
        print(f"{level} nations:", ", ".join(f"{c} {n}" for n, c in mix))
    problems = []
    for n in range(args.seasons + 1):
        rows = table(uni)
        print(f"\n== season {uni['calendar']['season']} (year {n}) ==")
        for key in ("prep", "college", "pro"):
            print(f"  {key:8s}", line(rows[key]))
        if n in (0, args.seasons):
            for key in sorted(k for k in rows if isinstance(k, tuple)):
                print(f"    {key[0]:8s} {'class' if key[0] != 'pro' else 'age'} {key[1]:2d}", line(rows[key]))
        season = uni["calendar"]["season"]
        pays = [money.payroll([p for p in uni["players"].values() if p.get("team") == t and p["status"] == "active"], season) / 1e6
                for t in money.league_teams(uni, "pro")]
        print(f"  payroll  mean {st.mean(pays):5.1f}M min {min(pays):5.1f}M max {max(pays):5.1f}M | pro fa {sum(1 for p in uni['players'].values() if p['status'] == 'fa' and p['level'] == 'pro')}")
        found = rating_audit(uni) + money.contract_audit(uni)
        problems += [f"season {uni['calendar']['season']}: {p}" for p in found]
        if n < args.seasons:
            offseason(uni, cfg)
    dupes = [n for n, c in Counter(p["name"] for p in uni["players"].values() if p["status"] == "active").items() if c > 1]
    print("\nduplicate active names:", dupes[:5] or "none", "| seasons", first, "to", uni["calendar"]["season"])
    print("audit:", "ok" if not problems else "\n  " + "\n  ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
