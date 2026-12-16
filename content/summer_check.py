"""Checks content/summer.json. Run: python -I content/summer_check.py
Give it a lines file ({"activities": {id: {great, fine, bust, tired}}, "crews": {id: {band: [...]}}}) to check new lines alone."""
import hashlib
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
BANDS = ("prep", "college", "pro", "vet")
KINDS = {"work": (-2, -1), "life": (-1, 0), "people": (0, 1), "nothing": (2, 2)}
GRADES = ("great", "fine", "bust")
RATINGS = {"InsideScoring", "JumpShot", "3pShot", "FtShot", "Handling", "Passing", "PerimeterDefense", "PostDefense",
           "Stealing", "Blocking", "OReb", "DReb", "Quickness", "Jumping", "Strength", "Stamina"}
EFFECT_KEYS = {"points", "ratings", "morale", "fans", "trust", "focus"}
LIMITS = {"points": (0, 15), "morale": (-3, 5), "fans": (0, 80), "trust": (-2, 2), "focus": (0, 3)}
SLOTS = {"name", "city", "coach", "crew"}
MENU_SIZE = (8, 10)
LINES_PER_GRADE, TIRED_LINES, CREW_LINES, END_LINES = 6, 4, 4, 5
LINE_LEN = (30, 150)
SCENE_LEN, LABEL_LEN = (60, 230), (6, 40)
TWISTS, FINALES, FINALE_OPTIONS, FINALE_LINES = 4, 2, 3, 3
EDGES, TWIST_ENERGY = (-0.1, 0, 0.1, 0.15), (-1, 0, 1)
TWIST_LIMITS = {"points": (0, 5), "morale": (-2, 2), "fans": (0, 20), "trust": (-1, 1)}
TWIST_VALUE, FINALE_VALUE = (-1, 3), (1, 4)
NEAR_DUP = 0.72
BANNED = [r"\bjourney\w*", r"\btestament\b", r"\belevat\w*", r"\bunleash\w*", r"\bembrac\w*", r"\bnavigat\w*", r"\brealm\w*",
          r"\btapestr\w*", r"\bnot just\b", r"\bdelv\w*", r"\bseamless\w*", r"\bgame[- ]changer\b"]
PAY_TALK = re.compile(r"\b(paid|pays?|paycheck|money|cash|check|tips|bonus|payday|envelope)\b", re.I)
SKILL_TALK = re.compile(r"\b(shoot\w*|shot|threes?|jumpers?|free throws?|dribbl\w*|rebound\w*|pass\w*|defen\w*|block\w*|steal\w*)\b", re.I)
NO_PAY = re.compile(r"\b(no|not|nothing|without|never|nobody|kept)\b", re.I)
CLASH = ("mascot",)
AGE_COVER = 22
NO_PAY_CLAIM = re.compile(r"\b(paid (you )?nothing|pays nothing|no check|no pay|without pay|no money|not a (dime|cent|penny)|unpaid"
                          r"|did not pay|never paid|got nothing out of it|nothing came of it)\b", re.I)
TEXT_KEYS = {"text", "label", "lines", "tired_lines", "away_lines", "names", "blurbs", "blurb", "name", "placeholders", "kinds", "math"}
NUMBER_TALK = re.compile(r"[+-]\d|\b\d+ (points?|fans?|trust)\b|\brating\b", re.I)
FOCUS = ("F1", "F2", "F3")
problems = []


def fail(where, text):
    problems.append(f"{where}: {text}")


def check_effects(where, e, worst=False):
    for k in e:
        if k not in EFFECT_KEYS:
            fail(where, f"unknown effect {k}")
    for k, (lo, hi) in LIMITS.items():
        if not lo <= e.get(k, 0) <= hi:
            fail(where, f"{k} {e[k]} outside {lo}..{hi}")
    for name, n in e.get("ratings", {}).items():
        if name not in RATINGS or not 1 <= n <= 2:
            fail(where, f"bad rating effect {name} {n}")


def worth(e):
    return (e.get("points", 0) + 3 * (sum(e.get("ratings", {}).values()) + e.get("focus", 0)) + e.get("morale", 0)
            + e.get("fans", 0) / 10 + 2 * e.get("trust", 0))


def check_line(where, text, seen):
    if not isinstance(text, str) or not LINE_LEN[0] <= len(text) <= LINE_LEN[1]:
        return fail(where, f"line must be {LINE_LEN[0]} to {LINE_LEN[1]} characters: {text!r}")
    if text != text.strip() or "  " in text or text[-1] not in ".?!":
        fail(where, f"stray space or no end mark: {text!r}")
    for bad, label in (("—", "em-dash"), ("–", "en-dash"), ("!!", "double exclamation"), (";", "semicolon")):
        if bad in text:
            fail(where, f"{label}: {text}")
    for pattern in BANNED:
        if re.search(pattern, text.lower()):
            fail(where, f"banned word /{pattern}/: {text}")
    if NUMBER_TALK.search(text):
        fail(where, f"a line must not state numbers or ratings, the page shows the real ones: {text}")
    for slot in re.findall(r"\{([^{}]*)\}", text):
        if slot not in SLOTS:
            fail(where, f"unknown placeholder {{{slot}}}: {text}")
    for other_where, other in seen:
        if SequenceMatcher(None, text.lower(), other.lower()).ratio() >= NEAR_DUP:
            fail(where, f"too close to {other_where}: {text}")
    seen.append((where, text))


def check_text(where, text, span, seen, end=True):
    """A scene or a button label: same word rules as a line, its own length."""
    if not isinstance(text, str) or not span[0] <= len(text) <= span[1]:
        return fail(where, f"must be {span[0]} to {span[1]} characters: {text!r}")
    if text != text.strip() or "  " in text or (text[-1] in ".?!") != end:
        fail(where, f"stray space or wrong end mark: {text!r}")
    for bad in ("—", "–", "!!", ";"):
        if bad in text:
            fail(where, f"{bad} is not allowed: {text}")
    for pattern in BANNED:
        if re.search(pattern, text.lower()):
            fail(where, f"banned word /{pattern}/: {text}")
    if NUMBER_TALK.search(text):
        fail(where, f"must not state numbers or ratings: {text}")
    for slot in re.findall(r"\{([^{}]*)\}", text):
        if slot not in SLOTS:
            fail(where, f"unknown placeholder {{{slot}}}: {text}")
    for other_where, other in seen:
        if SequenceMatcher(None, text.lower(), other.lower()).ratio() >= NEAR_DUP:
            fail(where, f"too close to {other_where}: {text}")
    seen.append((where, text))


def option_value(o):
    return round(o.get("edge", 0) * 20 + o.get("energy", 0) * 2 + worth(o.get("effects", {})), 2)


def check_option(where, o, limits, span, edges=EDGES):
    for k in o:
        if k not in ("id", "label", "energy", "edge", "effects", "lines"):
            fail(where, f"unknown key {k}")
    if o.get("energy", 0) not in TWIST_ENERGY or o.get("edge", 0) not in edges:
        fail(where, f"energy {o.get('energy')} or edge {o.get('edge')} is not allowed")
    if o.get("edge", 0) > 0 and o.get("energy", 0) >= 0 and worth(o.get("effects", {})) >= 0:
        fail(where, "better odds must cost energy or something else")
    e = o.get("effects", {})
    for k, v in e.items():
        if k == "ratings" and "ratings" in limits:
            if any(name not in RATINGS or n != 1 for name, n in v.items()) or len(v) > 1:
                fail(where, f"bad rating effect {v}")
        elif k not in limits or isinstance(v, dict) or not limits[k][0] <= v <= limits[k][1] or v == 0:
            fail(where, f"effect {k} {v} is not allowed here")
    if not span[0] <= option_value(o) <= span[1]:
        fail(where, f"is worth {option_value(o)}, must be {span[0]} to {span[1]}")


def check_named(where, o):
    """An option that names a skill must pay that skill, not whatever he happens to train."""
    if "focus" in (o.get("effects") or {}) and SKILL_TALK.search(o.get("label") or ""):
        fail(where, f"names a skill but pays his training focus: {o.get('label')}")


def shape(o):
    return (o.get("edge", 0), o.get("energy", 0), worth(o.get("effects", {})))


def full_tank(o, base):
    """What an option gives when he is at full energy: energy he cannot hold is wasted, so only a cost counts."""
    e, fx = o.get("effects", {}), o.get("effects", {}).get("ratings", {})
    return (o.get("edge", 0), min(base + o.get("energy", 0), 0), e.get("points", 0), e.get("fans", 0), e.get("morale", 0),
            e.get("trust", 0), sum(fx.values()) + e.get("focus", 0))


def check_choice(where, options, base=0):
    """No option may be at least as good as another one in every way, also at full energy. base is the week's own
    energy, added before the option's."""
    for a in options:
        for b in options:
            if a is b:
                continue
            if all(x >= y for x, y in zip(shape(a), shape(b))):
                fail(where, f"option {a.get('label')!r} beats or equals {b.get('label')!r} in every way")
            elif all(x >= y for x, y in zip(full_tank(a, base), full_tank(b, base))):
                fail(where, f"option {a.get('label')!r} beats or equals {b.get('label')!r} at full energy")


def check_twists(where, twists, seen, labels, base=0):
    if not isinstance(twists, list) or len(twists) != TWISTS:
        return fail(where, f"needs exactly {TWISTS} twists")
    for n, t in enumerate(twists):
        here = f"{where}.twist[{n}]"
        check_text(here, t.get("text"), SCENE_LEN, seen)
        options = t.get("options") or []
        if len(options) != 2:
            fail(here, "needs exactly 2 options")
            continue
        for m, o in enumerate(options):
            check_text(f"{here}.{'ab'[m]}", o.get("label"), LABEL_LEN, labels, end=False)
            check_named(f"{here}.{'ab'[m]}", o)
            check_option(f"{here}.{'ab'[m]}", o, TWIST_LIMITS, TWIST_VALUE)
        check_choice(here, options, base)


def check_finales(band, finales, seen, labels):
    limits = dict(TWIST_LIMITS, focus=(1, 1), ratings=None)
    if not isinstance(finales, list) or len(finales) != FINALES:
        return fail(f"finales.{band}", f"needs exactly {FINALES} finales")
    for n, f in enumerate(finales):
        here = f"finales.{band}[{n}]"
        check_text(here, f.get("text"), SCENE_LEN, seen)
        options = f.get("options") or []
        if len(options) != FINALE_OPTIONS or len({o.get("id") for o in options}) != FINALE_OPTIONS:
            fail(here, f"needs {FINALE_OPTIONS} options with different ids")
            continue
        for o in options:
            there = f"{here}.{o.get('id')}"
            check_text(there, o.get("label"), LABEL_LEN, labels, end=False)
            check_named(there, o)
            check_option(there, o, limits, FINALE_VALUE, edges=(0,))
            check_lines(there, o.get("lines"), FINALE_LINES, seen)
        check_choice(here, options)


def check_lines(where, lines, need, seen):
    if not isinstance(lines, list) or len(lines) < need:
        return fail(where, f"has {len(lines) if isinstance(lines, list) else 0} lines, needs {need}")
    for n, text in enumerate(lines):
        check_line(f"{where}[{n}]", text, seen)


def check_rules(data):
    acts = {a["id"]: a for a in data["activities"]}
    if len(acts) != len(data["activities"]):
        fail("activities", "duplicate id")
    for band in BANDS:
        mine = [a for a in data["activities"] if band in a["bands"]]
        if not MENU_SIZE[0] <= len(mine) <= MENU_SIZE[1]:
            fail(band, f"menu has {len(mine)} activities")
        for kind in KINDS:
            if not any(a["kind"] == kind for a in mine):
                fail(band, f"no {kind} activity")
        picks = data["default"]["weeks"][band]
        if len(picks) != data["weeks"] or any(p not in {a["id"] for a in mine} for p in picks):
            fail(band, "default weeks are not on this band's menu")
    for a in data["activities"]:
        where = a["id"]
        lo, hi = KINDS.get(a["kind"], (0, 0))
        if a["kind"] not in KINDS or not lo <= a["energy"] <= hi:
            fail(where, f"kind {a['kind']} cannot have energy {a['energy']}")
        if len(a["odds"]) != 3 or abs(sum(a["odds"]) - 1) > 1e-6:
            fail(where, "odds must be three numbers that add to 1")
        for grade in GRADES:
            check_effects(f"{where}.{grade}", a["grades"][grade]["effects"])
        great, fine, bust = (worth(a["grades"][g]["effects"]) for g in GRADES)
        if not great > fine > bust:
            fail(where, f"great, fine and bust must get worse in that order ({great}, {fine}, {bust})")
        if a["energy"] < 0 and not a.get("tired_lines"):
            fail(where, "can leave him tired, so it needs tired_lines (a tired bust pays nothing)")
        scenes = " ".join(t.get("text", "") for t in a.get("twists") or []).lower()
        for word in CLASH:
            if word in scenes and any(word in l.lower() for g in GRADES for l in a["grades"][g]["lines"]):
                fail(where, f"a twist names this week's {word}, so result lines must not name another one")
    v = data["endings"]["variety"]
    if v.get("need") is not None and v["need"] not in KINDS:
        fail("endings.variety", f"need {v['need']} is not a kind")
    check_growth(data.get("growth"))
    if not isinstance(data.get("version"), int) or data["version"] < 1:
        fail("version", "needs a whole number, raise it when the game changes during a summer window")
    ids = [c["id"] for c in data["crews"]]
    if data["default"]["crew"] not in ids:
        fail("default", "unknown crew")
    for c in data["crews"]:
        check_effects(f"crew {c['id']}", c.get("effects", {}))
        for band in BANDS:
            if not c["names"].get(band) or not c["blurbs"].get(band):
                fail(f"crew {c['id']}", f"no name or blurb for {band}")


def fingerprint(data):
    """The numbers behind a version, without its words. A run is priced with the version of its first pick, so these
    may only change with a new version."""
    def strip(node):
        if isinstance(node, dict):
            return {k: strip(v) for k, v in node.items() if k not in TEXT_KEYS}
        return [strip(x) for x in node] if isinstance(node, list) else node
    return hashlib.sha256(json.dumps(strip(data), sort_keys=True).encode()).hexdigest()[:16]


def check_versions(data, folder=HERE):
    v, fp = data.get("version"), fingerprint(data)
    if data.get("math") != fp:
        fail("math", f"the numbers no longer match version {v}. If that version was ever live, save the old file as "
                     f"content/summer-v{v}.json and raise version first. Then set math to the new fingerprint: {fp}")
    for path in sorted(folder.glob("summer-v*.json")):
        old = json.loads(path.read_text(encoding="utf-8"))
        if path.stem != f"summer-v{old.get('version')}" or not isinstance(v, int) or old.get("version") >= v:
            fail(path.name, f"must hold an older version than {v}, named after it")
        elif old.get("math") != fingerprint(old):
            fail(path.name, "an archived version must never change, runs are priced with it")


def engine():
    sys.dont_write_bytecode = True  # nothing new under content/, it ships
    if str(HERE.parent / "engine") not in sys.path:
        sys.path.insert(0, str(HERE.parent / "engine"))
    from cv.season import summer
    return summer


def focus_map(training):
    fs = training.get("focuses") or {}
    return {f["id"]: list(f["ratings"]) for f in (fs if isinstance(fs, list) else fs.values())}


def short(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()[:16]


def replay_print(data):
    """What the replay pays (the engine computes it the same way to test an archive at settlement)."""
    return engine().replay_fingerprint(data)


def build_of(path):
    m = re.search(r"cv2_summer_build\(\).*?select '(\{.*?\})'::jsonb", path.read_text(encoding="utf-8"), re.S)
    return json.loads(m.group(1)) if m else None


def check_build(data, root=HERE.parent):
    """A started run is priced by one build: content version, replay rules, content numbers (math), what the replay pays
    and the training map. The database stores it at the first pick from cv2_summer_build() and the page sends it with
    every pick, so engine, page and both SQL files must name the same build."""
    S = engine()
    page = (root / "web/js/me/summer.js").read_text(encoding="utf-8")
    js = re.search(r"export const RULES = (\d+);", page)
    if not js or int(js.group(1)) != S.RULES:
        fail("rules", f"RULES is {S.RULES} in engine/cv/season/summer.py and {js and js.group(1)} in web/js/me/summer.js")
    paid = replay_print(data)
    if S.REPLAY != paid:
        fail("replay", f"what the replay pays changed (code or numbers). Set REPLAY to {paid!r} in engine/cv/season/summer.py "
                       f"and web/js/me/summer.js, then paste cv2_summer_build() as this checker asks")
    js = re.search(r"export const REPLAY = '(\w+)';", page)
    if not js or js.group(1) != S.REPLAY:
        fail("replay", f"REPLAY is {S.REPLAY!r} in engine/cv/season/summer.py and {js and js.group(1)!r} in web/js/me/summer.js")
    focus = focus_map(json.loads((root / "game/training.json").read_text(encoding="utf-8")))
    want = {"version": data.get("version"), "rules": S.RULES, "math": data.get("math"), "replay": paid, "focus": focus}
    for rel in ("db/functions.sql", "db/migrations/2026-12-17-summer.sql"):
        if build_of(root / rel) != want:
            fail(rel, f"cv2_summer_build() must return '{json.dumps(want)}'::jsonb")


def expected(S, data, act, opt, crew, energy, repeat):
    """What one twist option is worth on average this week: chances times pay, with the tank clamped."""
    o = S.odds_bp(act, crew, energy, repeat, opt.get("edge", 0))
    ev = {"energy": S.clamp(energy + act["energy"] + opt.get("energy", 0), 0, data["energy"]["max"])}
    for grade in GRADES:
        twist = S.concrete(opt.get("effects"), FOCUS)
        if o["tired"] and grade == "bust":
            twist = S.hurts(twist)
        e = S.add(S.week_effects(act["grades"][grade]["effects"], o, grade, repeat, False, FOCUS), twist)
        for k, v in list(e.items()) + list(e.get("ratings", {}).items()):
            if k != "ratings":
                ev[k] = ev.get(k, 0) + v * o[grade] / o["total"]
    return ev


def beats(x, y):
    d = [x.get(k, 0) - y.get(k, 0) for k in set(x) | set(y)]
    return min(d) >= -1e-9 and max(d) > 1e-9


def check_expected(data):
    """Better odds are only worth what they pay. In every crew, repeat and energy state, neither twist option may be at
    least as good on average in every way and better in one. Same for finale options at every energy."""
    S, states, bad = engine(), 0, {}
    top = data["energy"]["max"]
    for a in data["activities"]:
        for i, t in enumerate(a.get("twists") or []):
            for crew in data["crews"]:
                for repeat in (False, True):
                    for e in range(top + 1):
                        states += 1
                        A, B = (expected(S, data, a, o, crew, e, repeat) for o in t["options"])
                        for win, (x, y) in enumerate(((A, B), (B, A))):
                            if beats(x, y):
                                bad.setdefault(f"{a['id']}.twist[{i}]: {t['options'][win].get('label')!r} beats "
                                               f"{t['options'][1 - win].get('label')!r}", []).append(f"{crew['id']} e{e}{' repeat' if repeat else ''}")
    for band, finales in (data.get("finales") or {}).items():
        for n, f in enumerate(finales):
            for e in range(top + 1):
                vec = [dict(S.concrete(o.get("effects"), FOCUS), energy=S.clamp(e + o.get("energy", 0), 0, top)) for o in f["options"]]
                for x, ox in zip(vec, f["options"]):
                    flat = lambda v: {**{k: w for k, w in v.items() if k != "ratings"}, **v.get("ratings", {})}
                    for y, oy in zip(vec, f["options"]):
                        if x is not y and beats(flat(x), flat(y)):
                            bad.setdefault(f"finales.{band}[{n}]: {ox.get('id')!r} beats {oy.get('id')!r}", []).append(f"e{e}")
    for where, at in bad.items():
        fail(where, f"on average at least as good in every way in {len(at)} states, e.g. {', '.join(at[:3])}")
    return states, sum(len(v) for v in bad.values())


def most_paid(e):
    return max(e.get("points", 0), 0) + max(e.get("fans", 0), 0)


def check_pay_claims(data):
    """A line that says the week paid nothing must sit where nothing can be paid. Tired and away busts keep only what
    hurts (twist and all), so their lines may say it. A result line shows with its grade and any twist option."""
    def check(where, lines, paid):
        for n, text in enumerate(lines or []):
            if paid and NO_PAY_CLAIM.search(text):
                fail(f"{where}[{n}]", f"says nothing was paid, but this row pays points or fans: {text}")
    for a in data["activities"]:
        twist = max((most_paid(o.get("effects", {})) for t in a.get("twists") or [] for o in t.get("options", [])), default=0)
        for grade in GRADES:
            check(f"{a['id']}.{grade}", a["grades"][grade]["lines"], most_paid(a["grades"][grade]["effects"]) + twist)
    for band, finales in (data.get("finales") or {}).items():
        for n, f in enumerate(finales):
            for o in f.get("options", []):
                check(f"finales.{band}[{n}].{o.get('id')}", o.get("lines"), most_paid(o.get("effects", {})))
    for key, rule in data["endings"].items():
        check(f"endings.{key}", rule.get("lines"), most_paid(rule.get("effects", {})))
    for c in data["crews"]:
        for band, lines in (c.get("lines") or {}).items():
            check(f"crew {c['id']}.{band}", lines, most_paid(c.get("effects", {})))


def check_growth(g):
    """Rating points cost budget by age and rating, in basis points. Prep and college ages share the first age row."""
    if not isinstance(g, dict) or not isinstance(g.get("budget"), int) or g["budget"] < 10000:
        return fail("growth", "needs a whole number budget of at least 10000")
    for key in ("age", "rating"):
        rows = g.get(key)
        ok = isinstance(rows, list) and rows and all(isinstance(r, list) and len(r) == 2 and all(isinstance(x, int) for x in r)
                                                    and 1 <= r[1] <= 10000 for r in rows)
        if not ok or [r[0] for r in rows] != sorted({r[0] for r in rows}) or [r[1] for r in rows] != sorted((r[1] for r in rows), reverse=True):
            fail(f"growth.{key}", "needs [limit, basis points] rows, limits going up and rates going down")
    if isinstance(g.get("age"), list) and g["age"] and g["age"][0][0] < AGE_COVER:
        fail("growth.age", f"the first row must cover every age up to {AGE_COVER}")


def check_unpaid(where, lines):
    """Tired and away busts pay nothing. A line may say so, but no sentence may talk about pay as if he got some."""
    for n, text in enumerate(lines or []):
        if any(PAY_TALK.search(part) and not NO_PAY.search(part) for part in re.split(r"(?<=[.?!])\s+", text)):
            fail(f"{where}[{n}]", f"this week pays nothing, the line must not say he got paid: {text}")


def check_all_lines(data):
    seen = []
    for a in data["activities"]:
        for grade in GRADES:
            check_lines(f"{a['id']}.{grade}", a["grades"][grade]["lines"], LINES_PER_GRADE, seen)
        if a["kind"] == "work" or a.get("tired_lines"):
            check_lines(f"{a['id']}.tired", a.get("tired_lines"), TIRED_LINES, seen)
            check_unpaid(f"{a['id']}.tired", a.get("tired_lines"))
    check_lines("away_lines", data.get("away_lines"), END_LINES, seen)
    check_unpaid("away_lines", data.get("away_lines"))
    for c in data["crews"]:
        if c.get("effects"):
            for band in BANDS:
                check_lines(f"crew {c['id']}.{band}", c["lines"].get(band), CREW_LINES, seen)
    for key in ("variety", "fresh", "cooked", "unplanned", "partial"):
        check_lines(f"endings.{key}", (data["endings"].get(key) or {}).get("lines"), END_LINES, seen)
    scenes, labels = [], []
    for a in data["activities"]:
        check_twists(a["id"], a.get("twists"), scenes, labels, a.get("energy", 0))
    for band in BANDS:
        check_finales(band, data.get("finales", {}).get(band), scenes, labels)


def merge(data, lines):
    """Put a writer's lines file into the rules. Unknown ids are reported."""
    acts = {a["id"]: a for a in data["activities"]}
    for aid, grades in lines.get("activities", {}).items():
        if aid not in acts:
            fail(aid, "no such activity")
            continue
        for grade in GRADES:
            if grade in grades:
                acts[aid]["grades"][grade]["lines"] = grades[grade]
        if "tired" in grades:
            acts[aid]["tired_lines"] = grades["tired"]
    crews = {c["id"]: c for c in data["crews"]}
    for cid, by_band in lines.get("crews", {}).items():
        if cid not in crews:
            fail(cid, "no such crew")
            continue
        crews[cid]["lines"].update(by_band)
    for key, rows in lines.get("endings", {}).items():
        data["endings"][key]["lines"] = rows
    for aid, twists in lines.get("twists", {}).items():
        if aid not in acts:
            fail(aid, "no such activity")
            continue
        acts[aid]["twists"] = twists
    data.setdefault("finales", {}).update(lines.get("finales", {}))
    return data


def main(argv):
    data = json.loads((HERE / "summer.json").read_text(encoding="utf-8"))
    check_rules(data)
    if len(argv) > 1:
        lines = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        seen = []
        for aid, grades in lines.get("activities", {}).items():
            act = next((a for a in data["activities"] if a["id"] == aid), None)
            for grade in GRADES:
                check_lines(f"{aid}.{grade}", grades.get(grade), LINES_PER_GRADE, seen)
            if act and act["kind"] == "work":
                check_lines(f"{aid}.tired", grades.get("tired"), TIRED_LINES, seen)
        for cid, by_band in lines.get("crews", {}).items():
            for band, rows in by_band.items():
                check_lines(f"crew {cid}.{band}", rows, CREW_LINES, seen)
        for key, rows in lines.get("endings", {}).items():
            check_lines(f"endings.{key}", rows, END_LINES, seen)
        scenes, labels = [], []
        for aid, twists in lines.get("twists", {}).items():
            check_twists(aid, twists, scenes, labels)
        for band, finales in lines.get("finales", {}).items():
            check_finales(band, finales, scenes, labels)
        merge(json.loads(json.dumps(data)), lines)
    else:
        check_all_lines(data)
        check_pay_claims(data)
        check_versions(data)
        check_expected(data)
        check_build(data)
    for p in problems:
        print(p)
    print(f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
