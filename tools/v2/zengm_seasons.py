#!/usr/bin/env python3
"""Dev check: a fresh generated universe plus one friend, N full seasons through the real daily runner and the
real ZenGM runner. Prints stat and rating audits each season and follows the friend's stats from Prep to Pro.

    CV_SIM_DIR=/path/to/built/runner python3 tools/v2/zengm_seasons.py --seasons 3 --out /tmp/cv-export
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine" / "tests"))
sys.path.insert(0, str(ROOT / "engine"))

import test_e2e_fake_game as e2e  # noqa: E402
import test_zengm as t  # noqa: E402
from cv.season.audit import rating_audit, stat_audit  # noqa: E402
from cv.adapters.bootstrap import new_universe  # noqa: E402
from cv.zengm import world as wd  # noqa: E402
from cv.zengm.sim import NodeRunner  # noqa: E402


def setup(sim_dir):
    cfg = t.rfakes.make_config(CV_ENGINE="zengm", CV_PUBLISH="0")
    t.hubmod.reset_hubs()
    clock = {"now": e2e.datetime(2030, 10, 1, 19, 30, tzinfo=e2e.timezone.utc)}
    gateway = t.MemoryGateway([e2e.friend_row()])
    hub = t.hubmod.install_hub(cfg, t.hubmod.Hub(cfg, kv=t.JsonStore(cfg.data_dir / "store"), gateway=gateway,
                                                 content=t.load_content(cfg.repo), clock=lambda: clock["now"]))
    gateway.nodes[e2e.FRIEND_DB_ID] = {n["id"] for n in hub.content["raw_tree"]["nodes"]
                                       if n["level"] == "prep" and n["path"] == "core"}
    hub._uni = new_universe(cfg, seed="check")
    svc = t.rfakes.make_services(cfg, season=t.SeasonAdapter(cfg), store=t.EngineStore(cfg), writer=t.UniWriter(cfg),
                                 exporter=t.SiteExporter(cfg))
    svc.game = t.ZenGMGame(cfg, hub=hub, runner=t.zfakes.FakeRunner() if sim_dir == "fake" else NodeRunner(sim_dir))
    svc.guard = None
    hub.save()
    return cfg, hub, gateway, svc, clock


def friend_report(cfg, hub):
    f = e2e.friend(hub)
    page = cfg.web_data_dir / "players" / f"{f['id']}.json"
    data = json.loads(page.read_text()) if page.exists() else {}
    seasons = [(s.get("season"), s.get("level") or s.get("league"), s.get("gp"), s.get("pts")) for s in data.get("seasons", [])]
    return f"{f['name']} {f['level']} age {f['age']} | engine career {f.get('career', {}).get('games')} gp, " \
           f"{f.get('career', {}).get('pts')} pts | site seasons {seasons} | site career gp {data.get('career', {}).get('gp')}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seasons", type=int, default=3)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    cfg, hub, gateway, svc, clock = setup(os.environ["CV_SIM_DIR"])
    start, first, problems = time.time(), hub.uni["calendar"]["season"], []
    done = set()
    for _ in range(400):
        assert e2e.run_once(svc, hub, gateway, clock) == 0, e2e.LOG[-6:]
        cal = hub.uni["calendar"]
        f = e2e.friend(hub)
        if cal["phase"] == "offseason" and f["level"] != "pro":
            f["class_year"], f["age"] = 4, 17 if f["level"] == "prep" else 21
        for key in ("prep", "college", "pro"):
            world = wd.load(cfg.save_dir(key))
            if world and world.get("champions") and (key, world["season"]) not in done \
                    and any(c["season"] == world["season"] for c in world["champions"]):
                done.add((key, world["season"]))
                stats = [s for s in world["stats"].values() if s["gp"] >= 10]
                ppg = sum(r["home"] + r["away"] for r in world["results"].values()) / max(1, len(world["results"])) / 2
                lead = {k: round(max((s[k] / s["gp"] for s in stats), default=0), 1) for k in ("pts", "reb", "ast")}
                print(f"{key} {world['season']}: team ppg {ppg:.1f}, leaders {lead}, champion {world['champions'][0]['champion']}"
                      f" ({round(time.time() - start)}s)", flush=True)
                found = stat_audit(world)
                problems += [f"{key} {world['season']}: {p}" for p in found]
                for p in found:
                    print("   AUDIT", p)
        if cal["phase"] == "preseason" and cal["season"] not in {s for _, s in done} and cal["season"] > first:
            found = rating_audit(hub.uni)
            problems += [f"ratings {cal['season']}: {p}" for p in found]
            print("  ", friend_report(cfg, hub), flush=True)
        if cal["season"] >= first + args.seasons and cal["phase"] == "preseason":
            break
    print("\nfinal:", friend_report(cfg, hub))
    if args.out:
        shutil.rmtree(args.out, ignore_errors=True)
        shutil.copytree(cfg.web_data_dir, args.out)
    print("audit:", "ok" if not problems else "\n  " + "\n  ".join(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
