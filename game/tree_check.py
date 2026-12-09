import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEVELS = ["prep", "college", "pro"]
RATINGS = {"InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness", "PostDefense",
           "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping", "Strength", "Stamina"}
POTENTIALS = {"PotInside", "PotJumpShot", "PotFtShot", "Pot3pShot", "PotHandling", "PotPassing", "PotOReb",
              "PotDReb", "PotPostDefense", "PotPerimeterDefense", "PotStealing", "PotBlocking"}
TENDENCIES = {"3pUsage", "Fouling"}
EFFECT_KEYS = {"ratings", "potentials", "tendencies", "slider_range", "training_bonus", "aging", "points_per_sim"}
BANNED = ["—", "–", "dive in", "testament", "elevate", "journey", "unleash", "tapestry", "!"]
KINDS = {"node", "path", "specialty", "signature"}

PAY_PER_SIM = 12
SIMS = {"prep": 56, "college": 56, "pro": 168}
MAX_WAIT = {"prep": 4, "college": 6, "pro": 16}
FIRST_SEASON_SIMS = 14


class Report:
    def __init__(self):
        self.errors = []

    def fail(self, msg):
        self.errors.append(msg)


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))


def check_shape(tree, sliders, training, rep):
    by_id = {}
    for n in tree["nodes"]:
        if n["id"] in by_id:
            rep.fail(f"duplicate id {n['id']}")
        by_id[n["id"]] = n
    paths = {p["id"] for p in tree["paths"]}
    specs = {s["id"]: s for s in tree["specialties"]}
    slider_ids = {s["id"] for s in sliders["sliders"]}
    focus_ids = {f["id"] for f in training["focuses"]} | {"all"}
    for p in tree["paths"]:
        if by_id.get(p["pick"], {}).get("kind") != "path":
            rep.fail(f"path {p['id']} has no pick node")
        if sum(1 for s in specs.values() if s["path"] == p["id"]) != 3:
            rep.fail(f"path {p['id']} needs exactly 3 specialties")
    for s in specs.values():
        if s["path"] not in paths or by_id.get(s["pick"], {}).get("kind") != "specialty":
            rep.fail(f"specialty {s['id']} is broken")
    for g in tree["signatures"]:
        node = by_id.get(g["id"])
        if not node or node["kind"] != "signature" or node["level"] != "pro":
            rep.fail(f"signature {g['id']} has no pro signature node")
        if g["path"] != "any" and g["path"] not in paths:
            rep.fail(f"signature {g['id']} names unknown path {g['path']}")
    for n in tree["nodes"]:
        nid = n["id"]
        if n["level"] not in LEVELS:
            rep.fail(f"{nid}: bad level")
        if n["path"] != "core" and n["path"] not in paths:
            rep.fail(f"{nid}: bad path")
        if n["specialty"] is not None and (n["specialty"] not in specs or specs[n["specialty"]]["path"] != n["path"]):
            rep.fail(f"{nid}: bad specialty")
        if n.get("kind") not in KINDS:
            rep.fail(f"{nid}: bad kind")
        if not isinstance(n["cost"], int) or n["cost"] <= 0:
            rep.fail(f"{nid}: cost must be a positive integer")
        for ref in n["requires"] + n["excludes"]:
            if ref not in by_id:
                rep.fail(f"{nid}: unknown node {ref}")
            elif ref == nid:
                rep.fail(f"{nid}: refers to itself")
        for ref in n["excludes"]:
            if ref in by_id and nid not in by_id[ref]["excludes"]:
                rep.fail(f"{nid}: excludes {ref} but not the other way round")
        for ref in n["requires"]:
            if ref in by_id and LEVELS.index(by_id[ref]["level"]) > LEVELS.index(n["level"]):
                rep.fail(f"{nid}: requires a higher level node {ref}")
        check_text(n, rep)
        check_effects(n, slider_ids, focus_ids, rep)
    return by_id


def check_text(n, rep):
    for field in ("name", "text"):
        value = n[field]
        if re.search(r"\d", value):
            rep.fail(f"{n['id']}: {field} has a number")
        low = value.lower()
        for bad in BANNED:
            if bad in low:
                rep.fail(f"{n['id']}: {field} uses {bad!r}")
    if len(n["name"]) > 22:
        rep.fail(f"{n['id']}: name too long")


def check_effects(n, slider_ids, focus_ids, rep):
    fx = n["effects"]
    nid = n["id"]
    if not fx:
        rep.fail(f"{nid}: does nothing")
    for k in fx:
        if k not in EFFECT_KEYS:
            rep.fail(f"{nid}: unknown effect {k}")
    allowed = {"ratings": RATINGS, "potentials": POTENTIALS, "tendencies": TENDENCIES,
               "slider_range": slider_ids, "training_bonus": focus_ids}
    for k, names in allowed.items():
        for name, v in fx.get(k, {}).items():
            if name not in names:
                rep.fail(f"{nid}: {k} names unknown {name}")
            if not isinstance(v, (int, float)) or v == 0:
                rep.fail(f"{nid}: {k}.{name} must be a non-zero number")
    for name, v in fx.get("slider_range", {}).items():
        if v not in (1, -1):
            rep.fail(f"{nid}: slider_range opens one step at a time")
    if fx.get("aging") and n["level"] != "pro":
        rep.fail(f"{nid}: aging is pro only")


def ancestors(nid, by_id, rep, stack=()):
    if nid in stack:
        rep.fail(f"cycle through {' -> '.join(stack + (nid,))}")
        return set()
    out = set()
    for r in by_id[nid]["requires"]:
        if r in by_id:
            out |= {r} | ancestors(r, by_id, rep, stack + (nid,))
    return out


def check_reachable(tree, by_id, rep):
    closure = {}
    for nid in by_id:
        closure[nid] = ancestors(nid, by_id, rep)
    if rep.errors:
        return closure
    for nid, anc in closure.items():
        need = anc | {nid}
        clash = [(a, x) for a in need for x in by_id[a]["excludes"] if x in need]
        if clash:
            rep.fail(f"{nid}: can never be bought, it needs {clash[0][0]} and {clash[0][1]}")
        n = by_id[nid]
        if n["path"] != "core" and n["kind"] != "path" and f"pick.{n['path']}" not in need:
            rep.fail(f"{nid}: path node does not need its path pick")
        if n["specialty"] and n["kind"] != "specialty" and f"pick.{n['specialty']}" not in need:
            rep.fail(f"{nid}: specialty node does not need its specialty pick")
        for a in anc:
            if by_id[a]["path"] not in ("core", n["path"]):
                rep.fail(f"{nid}: needs {a} from another path")
    return closure


def builds(tree):
    for p in tree["paths"]:
        for s in (s for s in tree["specialties"] if s["path"] == p["id"]):
            for g in (g for g in tree["signatures"] if g["path"] in (p["id"], "any")):
                yield p, s, g


def build_nodes(tree, p, s, g):
    picks = {p["pick"], s["pick"], g["id"]}
    out = []
    for n in tree["nodes"]:
        if n["kind"] in ("path", "specialty", "signature") and n["id"] not in picks:
            continue
        if n["path"] not in ("core", p["id"]):
            continue
        if n["specialty"] not in (None, s["id"]):
            continue
        out.append(n)
    return out


def engaged_run(nodes):
    owned, points, pps, log = set(), 0.0, 0.0, []
    blocked = set()
    for li, level in enumerate(LEVELS):
        open_levels = LEVELS[:li + 1]
        wait, worst, first_gap, ran_out_at = 0, 0, False, None
        spent_here = 0
        for sim in range(SIMS[level]):
            points += PAY_PER_SIM + pps
            bought = False
            while True:
                avail = [n for n in nodes if n["id"] not in owned and n["id"] not in blocked
                         and n["level"] in open_levels and all(r in owned for r in n["requires"])]
                if not avail and ran_out_at is None:
                    ran_out_at = sim
                pick = min((n for n in avail if n["cost"] <= points),
                           key=lambda n: (n["kind"] == "node", n["cost"]), default=None)
                if not pick:
                    break
                owned.add(pick["id"])
                blocked |= set(pick["excludes"])
                points -= pick["cost"]
                spent_here += pick["cost"]
                pps += pick["effects"].get("points_per_sim", 0)
                bought = True
            wait = 0 if bought else wait + 1
            worst = max(worst, wait)
            if sim < FIRST_SEASON_SIMS and level == "prep" and not bought:
                first_gap = True
        log.append((level, worst, first_gap, ran_out_at, spent_here))
        points += min(spent_here * 0.05, 40)
    return log


def check_economy(tree, rep, verbose):
    worst = {}
    for p, s, g in builds(tree):
        nodes = build_nodes(tree, p, s, g)
        name = f"{p['id']}/{s['id'].split('.')[1]}/{g['id']}"
        for level, wait, first_gap, ran_out, spent in engaged_run(nodes):
            total = sum(n["cost"] for n in nodes if n["level"] == level)
            row = worst.setdefault(level, [0, 10**9, 0, 10**9])
            row[0] = max(row[0], wait)
            row[1] = min(row[1], ran_out if ran_out is not None else SIMS[level])
            row[2] = max(row[2], total)
            row[3] = min(row[3], total)
            if wait > MAX_WAIT[level]:
                rep.fail(f"{name}: {level} has a {wait} sim wait with nothing affordable")
            if first_gap:
                rep.fail(f"{name}: first prep season has a sim with nothing affordable")
            if ran_out is not None:
                rep.fail(f"{name}: runs out of {level} nodes at sim {ran_out} of {SIMS[level]}")
    if verbose:
        for level, (wait, ran_out, hi, lo) in worst.items():
            print(f"  {level:8} longest wait {wait} sims, build cost {lo}-{hi}, first ran out at sim {ran_out}")


def main():
    verbose = "-v" in sys.argv
    tree, sliders, training = load("tree.json"), load("sliders.json"), load("training.json")
    rep = Report()
    by_id = check_shape(tree, sliders, training, rep)
    if not rep.errors:
        check_reachable(tree, by_id, rep)
    if not rep.errors:
        check_economy(tree, rep, verbose)
    counts = {lv: sum(1 for n in tree["nodes"] if n["level"] == lv) for lv in LEVELS}
    print(f"{len(tree['nodes'])} nodes: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    for e in rep.errors[:40]:
        print("FAIL", e)
    if rep.errors:
        print(f"{len(rep.errors)} problems")
        sys.exit(1)
    print("tree ok")


if __name__ == "__main__":
    main()
