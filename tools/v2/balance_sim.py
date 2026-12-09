import argparse
import csv
import json
import random
import statistics as st
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = ROOT / "game"
FIXTURES = ROOT / "fixtures" / "exports"

POT = {"InsideScoring": "PotInside", "JumpShot": "PotJumpShot", "FtShot": "PotFtShot", "3pShot": "Pot3pShot",
       "Handling": "PotHandling", "Passing": "PotPassing", "PostDefense": "PotPostDefense",
       "PerimeterDefense": "PotPerimeterDefense", "Stealing": "PotStealing", "Blocking": "PotBlocking",
       "OReb": "PotOReb", "DReb": "PotDReb"}
ATHLETIC = ["Quickness", "Jumping", "Strength", "Stamina"]
RATINGS = list(POT) + ATHLETIC
SKILL = [r for r in RATINGS if r != "Stamina"]
KEYS = {
    "shooter": ["3pShot", "JumpShot", "FtShot", "Handling", "PerimeterDefense", "Quickness", "Passing", "Stealing"],
    "slasher": ["InsideScoring", "Jumping", "Quickness", "FtShot", "Strength", "Handling", "JumpShot", "Passing"],
    "playmaker": ["Passing", "Handling", "Quickness", "JumpShot", "3pShot", "Stealing", "PerimeterDefense", "FtShot"],
    "big": ["InsideScoring", "PostDefense", "Blocking", "DReb", "OReb", "Strength", "Jumping", "FtShot"],
    "stopper": ["PerimeterDefense", "Stealing", "Quickness", "PostDefense", "Strength", "Blocking", "Jumping", "JumpShot"],
}
SIMS_PER_SEASON = 14
FIRST_AGE, LAST_AGE = 14, 36
DEV_RATE = [(17, 0.06), (21, 0.10), (30, 0.20), (33, 0.10), (99, 0.0)]
DECLINE = {34: 2.0, 35: 3.0, 36: 4.0}
ATHLETIC_GROWTH = [(17, 1.5), (21, 1.0), (29, 0.0), (33, -1.0), (99, -2.0)]
INJURY_CHANCE = 0.08
OFF = set()
INCOME = {"focused": 13.5, "scattered": 13.5, "casual": 10.7}
LOGIN = {"focused": 1.0, "scattered": 1.0, "casual": 0.5}


def level_of(age):
    return "prep" if age <= 17 else "college" if age <= 21 else "pro"


def lookup(table, x):
    for edge, v in table:
        if x <= edge:
            return v
    return table[-1][1]


def load_rules():
    tree = json.loads((GAME / "tree.json").read_text(encoding="utf-8"))
    training = json.loads((GAME / "training.json").read_text(encoding="utf-8"))
    sliders = json.loads((GAME / "sliders.json").read_text(encoding="utf-8"))
    return tree, training, sliders


def top8(ratings):
    return sum(sorted((ratings[r] for r in SKILL), reverse=True)[:8]) / 8


def league_table(name, floor):
    path = FIXTURES / name
    rows = list(csv.DictReader(open(path, encoding="latin-1")))
    vals = [top8({r: float(row[r]) for r in SKILL}) for row in rows]
    return sorted((v for v in vals if v > floor), reverse=True)


def leagues():
    pro = league_table("cv-pro-aged.csv", 20)
    prep = league_table("cv-prep-young.csv", 20)
    n = 240
    q = lambda xs, i: xs[min(len(xs) - 1, int(i * len(xs) / n))]
    college = [(q(prep, i) + q(pro, i)) / 2 for i in range(n)]
    return {"prep": prep, "college": college, "pro": pro}


def rank_in(table, value):
    return 1 + sum(1 for v in table if v > value)


class Player:
    def __init__(self, path, rng, rules, strategy):
        self.tree, self.training, self.sliders = rules
        self.path, self.rng, self.strategy = path, rng, strategy
        keys = KEYS[path]
        self.keys = keys
        self.r = {}
        for i, k in enumerate(RATINGS):
            if k == keys[0]:
                base = rng.uniform(54, 60)
            elif k in keys:
                base = rng.uniform(36, 52)
            else:
                base = rng.uniform(20, 36)
            self.r[k] = base
        self.p = {k: min(80, self.r[k] + (rng.uniform(8, 16) if k in keys else rng.uniform(3, 10))) for k in POT}
        self.owned, self.blocked = set(), set()
        self.points, self.pps, self.aging = 0.0, 0.0, 0.0
        self.bonus = {}
        self.ranges = {s["id"]: [-1, 1] for s in self.sliders["sliders"]}
        self.spec = None
        self.sig = None
        self.spent_level = 0
        self.focus = None
        self._best_spec = None

    def apply(self, node):
        fx = node["effects"]
        for k, v in fx.get("ratings", {}).items():
            self.r[k] += v
            if k in POT:
                self.p[k] = max(self.p[k], self.r[k])
        rating_of = {v: k for k, v in POT.items()}
        cap = self.tree["potential_soft_cap"]
        for k, v in fx.get("potentials", {}).items():
            r = rating_of[k]
            full = max(0, min(v, cap["above"] - self.p[r]))
            self.p[r] += full + (v - full) * cap["keep"]
        for k, v in fx.get("training_bonus", {}).items():
            self.bonus[k] = self.bonus.get(k, 0) + v
        for k, v in fx.get("slider_range", {}).items():
            if v > 0:
                self.ranges[k][1] = 2
            else:
                self.ranges[k][0] = -2
        self.aging = min(self.tree.get("aging_cap", 0.6), self.aging + fx.get("aging", 0))
        self.pps += fx.get("points_per_sim", 0)

    def available(self, level):
        open_levels = ["prep", "college", "pro"][: ["prep", "college", "pro"].index(level) + 1]
        out = []
        for n in self.tree["nodes"]:
            if n["id"] in self.owned or n["id"] in self.blocked or n["level"] not in open_levels:
                continue
            if n["path"] not in ("core", self.path):
                continue
            if n["specialty"] and self.spec and n["specialty"] != self.spec:
                continue
            if not all(r in self.owned for r in n["requires"]):
                continue
            out.append(n)
        return out

    def buy(self, node):
        self.owned.add(node["id"])
        self.blocked |= set(node["excludes"])
        self.points -= node["cost"]
        self.spent_level += node["cost"]
        if node["kind"] == "specialty":
            self.spec = node["specialty"]
        if node["kind"] == "signature":
            self.sig = node["id"]
        self.apply(node)

    def value(self, node, age):
        fx = node["effects"]
        left = max(1, 32 - age)
        v = 0.0
        need = lambda x: max(0.2, min(1.5, (105 - x) / 30))
        for k, d in fx.get("ratings", {}).items():
            v += d * (need(self.r[k]) if k in self.keys else 0.25)
        rating_of = {pv: k for k, pv in POT.items()}
        for k, d in fx.get("potentials", {}).items():
            r = rating_of[k]
            v += d * (0.6 * need(self.p[r]) if r in self.keys else 0.1)
        v += sum(fx.get("training_bonus", {}).values()) * 2.5 * left
        v += fx.get("aging", 0) * (30 if age >= 26 else 10)
        v += fx.get("points_per_sim", 0) * left * SIMS_PER_SEASON * 0.12
        v += 2 * len(fx.get("slider_range", {}))
        if node["kind"] in ("path", "specialty"):
            v += 1000
        return v / node["cost"]

    def shop(self, age):
        if "tree" in OFF:
            return
        level = level_of(age)
        while True:
            avail = self.available(level)
            if self.strategy == "focused":
                avail = [n for n in avail if self.fits(n)]
                avail.sort(key=lambda n: -self.value(n, age))
            else:
                self.rng.shuffle(avail)
            avail = [n for n in avail if n["kind"] != "path" or n["path"] == self.path]
            pick = next((n for n in avail if n["cost"] <= self.points), None)
            if not pick:
                return
            if self.strategy == "focused" and avail and avail[0] is not pick and avail[0]["kind"] != "node":
                return
            self.buy(pick)

    def fits(self, node):
        if node["kind"] == "specialty":
            return node["specialty"] == self.best_spec()
        if node["kind"] == "signature":
            return node["path"] == self.path
        return True

    def best_spec(self):
        if self._best_spec:
            return self._best_spec
        best, score = None, -1
        for n in self.tree["nodes"]:
            if n["kind"] == "specialty" and n["path"] == self.path:
                rating_of = {pv: r for r, pv in POT.items()}
                tot = sum(d * max(0.2, (100 - self.p[rating_of[k]]) / 30)
                          for m in self.tree["nodes"] if m["specialty"] == n["specialty"]
                          for k, d in m["effects"].get("potentials", {}).items() if rating_of[k] in self.keys)
                if tot > score:
                    best, score = n["specialty"], tot
        self._best_spec = best
        return best

    def rating_mult(self, value):
        for row in self.training["rating_mult"]:
            if value < row["below"]:
                return row["mult"]
        return self.training["rating_mult"][-1]["mult"]

    def grow(self, k, amount):
        if amount > 0:
            amount *= self.rating_mult(self.r[k])
        elif self.r[k] <= self.sliders["drift_floor"]:
            return
        self.r[k] += amount
        if k in POT and self.r[k] > self.p[k]:
            self.p[k] = self.r[k]

    def pick_focus(self):
        best, score = None, -1
        for f in self.training["focuses"]:
            s = sum(self.rating_mult(self.r[k]) for k in f["ratings"] if k in self.keys)
            if s > score:
                best, score = f, s
        return best

    def slider_steps(self):
        if self.strategy != "focused" or "sliders" in OFF:
            return {}
        out = {}
        for s in self.sliders["sliders"]:
            def net(side):
                g = sum(v for k, v in s[side]["growth"].items() if k in self.keys)
                d = sum(v for k, v in s[side]["drift"].items() if k in self.keys)
                return g + d
            plus, minus = net("plus"), net("minus")
            lo, hi = self.ranges[s["id"]]
            if plus > 0 and plus >= minus:
                out[s["id"]] = hi
            elif minus > 0:
                out[s["id"]] = lo
        return out

    def train(self, age, steps, confirmed):
        t = self.training
        level = level_of(age)
        mult = (1 if confirmed else t["unset_mult"]) * t["level_mult"][level] * lookup([(row["max_age"], row["mult"]) for row in t["age_mult"]], age)
        if self.focus and "training" not in OFF:
            bonus = min(t["bonus_cap"], self.bonus.get(self.focus["id"], 0) + self.bonus.get("all", 0))
            for k in self.focus["ratings"]:
                self.grow(k, self.focus["per_sim"] * mult * (1 + bonus))
        by_id = {s["id"]: s for s in self.sliders["sliders"]}
        for sid, step in steps.items():
            side = by_id[sid]["plus" if step > 0 else "minus"]
            for k, v in side["growth"].items():
                self.grow(k, v * abs(step))
            for k, v in side["drift"].items():
                self.grow(k, v * abs(step))

    def season(self, age):
        focus_ids = [f for f in self.training["focuses"]]
        for sim in range(SIMS_PER_SEASON):
            self.points += INCOME[self.strategy] + self.pps + self.rng.uniform(-2, 2)
            confirmed = self.rng.random() < LOGIN[self.strategy]
            if confirmed:
                if self.strategy == "focused":
                    self.focus = self.pick_focus()
                elif self.strategy == "scattered":
                    self.focus = self.rng.choice(focus_ids)
                elif self.focus is None or sim == 0:
                    self.focus = self.pick_focus()
                self.shop(age)
            self.train(age, self.slider_steps(), confirmed)
        self.develop(age)

    def develop(self, age):
        k = lookup(DEV_RATE, age)
        for r in POT:
            gap = self.p[r] - self.r[r]
            if gap > 0:
                self.r[r] += k * gap * self.rng.uniform(0.6, 1.4)
            else:
                self.r[r] = self.p[r]
        for r in ATHLETIC:
            self.r[r] += lookup(ATHLETIC_GROWTH, age) * (1 - self.aging if age > 29 else 1)
        drop = DECLINE.get(age, 5.0 if age > 36 else 0.0) * (1 - self.aging)
        if drop:
            for r in RATINGS:
                d = drop * self.rng.uniform(0.5, 1.5) * (1.3 if r in ATHLETIC else 1)
                self.r[r] -= d
                if r in POT:
                    self.p[r] -= d
        if level_of(age) == "pro" and self.rng.random() < INJURY_CHANCE:
            for r in self.rng.sample(SKILL, 2):
                self.r[r] -= 3

    def promote(self):
        gift = min(self.tree["prestige"]["max"], self.spent_level * self.tree["prestige"]["per_points_spent"])
        self.points += gift
        self.spent_level = 0


def career(path, strategy, seed, rules, tables):
    rng = random.Random(seed)
    pl = Player(path, rng, rules, strategy)
    if strategy == "scattered":
        pl.path = rng.choice(list(KEYS))
    out = []
    for age in range(FIRST_AGE, LAST_AGE + 1):
        if age in (18, 22):
            pl.promote()
        pl.season(age)
        lv = level_of(age)
        score = top8(pl.r)
        out.append({"age": age, "level": lv, "top8": score, "best": max(pl.r[k] for k in SKILL),
                    "rank": rank_in(tables[lv], score), "spent": sum(n["cost"] for n in pl.tree["nodes"]
                                                                      if n["id"] in pl.owned),
                    "bank": pl.points})
    return out


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def report(strategy, runs, rules, tables, show_ages):
    careers = [career(list(KEYS)[i % 5], strategy, 1000 + i, rules, tables) for i in range(runs)]
    print(f"\n== {strategy} ({runs} careers) ==")
    print("age level   top8 p10/med/p90     best  rank p10/med/p90   spent  bank")
    for i, age in enumerate(range(FIRST_AGE, LAST_AGE + 1)):
        if age not in show_ages:
            continue
        rows = [c[i] for c in careers]
        t = [r["top8"] for r in rows]
        rk = [r["rank"] for r in rows]
        print(f"{age:3} {rows[0]['level']:7} {pct(t, .1):5.1f} {st.median(t):5.1f} {pct(t, .9):5.1f}  "
              f"{st.median(r['best'] for r in rows):5.1f}  {pct(rk, .9):4} {st.median(rk):5.0f} {pct(rk, .1):4}  "
              f"{st.median(r['spent'] for r in rows):6.0f} {st.median(r['bank'] for r in rows):5.0f}")
    peak = [min(r["rank"] for r in c if 27 <= r["age"] <= 31) for c in careers]
    top3_seasons = [sum(1 for r in c if r["level"] == "pro" and r["rank"] <= 3) for c in careers]
    print(f"peak rank 27-31: median {st.median(peak):.0f}, top 3 {sum(p <= 3 for p in peak) / runs:.0%}, "
          f"top 10 {sum(p <= 10 for p in peak) / runs:.0%}, top 50 {sum(p <= 50 for p in peak) / runs:.0%}, "
          f"worst {max(peak)}")
    print(f"pro seasons in the top 3: median {st.median(top3_seasons):.0f}, 3 or more "
          f"{sum(s >= 3 for s in top3_seasons) / runs:.0%}")
    by_path = {}
    for i, p in enumerate(peak):
        by_path.setdefault(list(KEYS)[i % 5], []).append(p)
    print("median peak rank by path: " + ", ".join(f"{k} {st.median(v):.0f}" for k, v in by_path.items()))
    return careers


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--off", choices=["tree", "training", "sliders"], action="append", default=[])
    ap.add_argument("--strategy", choices=["focused", "scattered", "casual", "all"], default="all")
    args = ap.parse_args()
    rules = load_rules()
    OFF.update(args.off)
    tables = leagues()
    print("AI league top8 (mean of best 8 skill ratings): "
          + ", ".join(f"{lv} #1 {t[0]:.0f} #3 {t[2]:.0f} #10 {t[9]:.0f} #50 {t[49]:.0f} median {st.median(t):.0f}"
                      for lv, t in tables.items()))
    show = [14, 15, 17, 18, 19, 21, 22, 23, 24, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36]
    for s in (["focused", "scattered", "casual"] if args.strategy == "all" else [args.strategy]):
        report(s, args.runs, rules, tables, show)


if __name__ == "__main__":
    main()
