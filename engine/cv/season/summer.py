"""Your Summer: in the day before the offseason sim a friend plays his summer one choice at a time on his page. Every
pick is stored with a roll the database made, so the offseason replays exactly what he saw. Odds are whole basis
points. web/js/me/summer.js is the same game for the page and engine/tests/fixtures/summer_parity.json keeps them equal."""
import hashlib
import json
import math
import os
import random
from pathlib import Path

from . import fans as fans_mod
from . import trust
from .cards import apply_effects
from .constants import RATING_MAX, RATINGS
from .points import make_entry
from .util import clamp, rng_for

GRADES = ("great", "fine", "bust")
LEVELS = ("prep", "college", "pro")
VET_AGE = 30
RULES = 2  # replay rules revision, the same in web/js/me/summer.js and cv2_summer_build(). Raise it when play() pays picks differently.
REPLAY = "14523bdb25317e10"  # what this build's replay pays: content/summer_check.py computes it and keeps it equal everywhere


def build_key(content):
    """The build a run is priced with: content version, rules, content numbers and replay. The page sends it with every
    pick and the database refuses a pick from any other build."""
    return f"{content.get('version')}.{RULES}.{content.get('math')}.{REPLAY}"
BP = 10000
ENERGY_EDGE = 500
REPEAT_BUST = 1500
TIRED_SHIFT = 2500
REPEAT_HALF = ("points", "fans")
ROLLS = 1000000
FOCUS_FALLBACK = ("JumpShot", "Handling")
BLANK_TWIST = {"text": "", "options": [{"label": ""}, {"label": ""}]}
ARCHIVE = Path(__file__).resolve().parents[3] / "content"  # summer-v{N}.json: the numbers of an older version, kept until settled
REPRICE = "CV_SUMMER_REPRICE"  # set to 1 to settle runs this engine cannot replay by today's rules, each journal saying so


class SummerRefused(RuntimeError):
    """The offseason stops before Summer pays anyone: a started run would be paid differently from what he was shown."""


def band_of(player, level=None):
    level = level or player.get("level")
    if level == "pro":
        return "vet" if (player.get("age") or 0) >= VET_AGE else "pro"
    return level or "prep"


def frozen(run, season):
    """The run he started this season, with what the database froze at his first pick (level, focus, ratings,
    content version). Anything else counts as no run."""
    ok = isinstance(run, dict) and run.get("season") == season and isinstance(run.get("picks"), list)
    return run if ok else {}


def run_level(run, season):
    level = frozen(run, season).get("level")
    return level if level in LEVELS else None


def menu(content, player):
    band = player if isinstance(player, str) else band_of(player)
    return [a for a in content["activities"] if band in a["bands"]]


def crews(content):
    return {c["id"]: c for c in content["crews"]}


def finales_for(content, band):
    return (content.get("finales") or {}).get(band) or []


def steps_for(content, band):
    return 1 + 2 * content["weeks"] + (1 if finales_for(content, band) else 0)


def bp(x):
    x = x or 0
    return -math.floor(-x * BP + 0.5) if x < 0 else math.floor(x * BP + 0.5)


def odds_bp(act, crew, energy, repeat, edge=0, away=False):
    """Great, fine and bust in basis points. Work goes better on a full tank, the same thing two weeks running goes
    worse, his crew leans on it, the twist option moves it, and a tired week cannot be great. On a tired week the twist
    option moves chance between fine and bust instead. A week he never played (away) is a bust."""
    tired = energy + act["energy"] < 0
    if away:
        return {"great": 0, "fine": 0, "bust": BP, "total": BP, "tired": tired}
    great, fine, bust = (bp(x) for x in act["odds"])
    shift = bp((crew.get("great") or {}).get(act["kind"], 0))
    great, fine = great + shift, fine - shift
    risk = bp((crew.get("bust") or {}).get(act["kind"], 0))
    bust, fine = bust + risk, fine - risk
    if act["kind"] == "work":
        e = ENERGY_EDGE * (energy - 3)
        great, fine = great + e, fine - e
    t = bp(edge)
    if not tired:
        great, fine = great + t, fine - t
    if repeat:
        half = great // 2
        fine, great, bust = fine + great - half - REPEAT_BUST, half, bust + REPEAT_BUST
    if tired:
        bust, fine, great = bust + great + TIRED_SHIFT - t, fine - TIRED_SHIFT + t, 0
    great, fine, bust = max(0, great), max(0, fine), max(0, bust)
    return {"great": great, "fine": fine, "bust": bust, "total": great + fine + bust, "tired": tired}


def percent(o):
    t = o["total"]
    return [(200 * o[g] + t) // (2 * t) if t else 0 for g in GRADES]


def grade_of(o, r):
    x = (r % BP) * o["total"] // BP
    return "great" if x < o["great"] else "fine" if x < o["great"] + o["fine"] else "bust"


def focus_ratings(player, training, run=None, season=None):
    """His training focus as ratings. A started run uses the focus frozen at his first pick, so changing it later
    cannot move what a revealed week pays."""
    focuses = (training or {}).get("focuses") or {}
    if isinstance(focuses, list):
        focuses = {f["id"]: f for f in focuses}
    run = frozen(run, season)
    stored = run.get("focus_ratings")  # mapped by the database at his first pick, so a later training change cannot move it
    if isinstance(stored, list) and stored and all(x in RATINGS for x in stored):
        return tuple(stored)
    pick = run["focus"] if "focus" in run else (player.get("week") or {}).get("focus") or player.get("last_focus")
    focus = focuses.get(pick) if isinstance(pick, str) else None
    return tuple(focus["ratings"]) if focus else FOCUS_FALLBACK


def _number(x, default):
    ok = isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)
    return x if ok else default


def _band_bp(rows, x, inclusive):
    for limit, value in rows:
        if x <= limit if inclusive else x < limit:
            return value
    return rows[-1][1] if rows else BP


def point_cost(growth, age, rating):
    """Budget one rating point costs, in basis points: more the older he is and the higher the rating already is."""
    scale = _band_bp(growth["age"], age, True) * _band_bp(growth["rating"], rating, False) // BP
    return (BP * BP + scale - 1) // scale if scale > 0 else None


def grow(effects, g):
    """Rating points go through his summer budget g = {growth, base, age, used, gained}. Returns the effects he really
    gets and the points the summer could not pay. g is changed only when g["live"] is true."""
    ups = effects.get("ratings") or {}
    if not g or not g.get("growth") or not ups:
        return effects, {}
    used, gained = g["used"], dict(g["gained"])
    got, capped = {}, {}
    for name in sorted(ups):
        n = int(ups[name])
        for _ in range(max(0, n)):
            now = _number(g["base"].get(name), 50) + gained.get(name, 0)
            cost = point_cost(g["growth"], g["age"], now)
            if now < RATING_MAX and cost and used + cost <= g["growth"]["budget"]:
                used, gained[name], got[name] = used + cost, gained.get(name, 0) + 1, got.get(name, 0) + 1
            else:
                capped[name] = capped.get(name, 0) + 1
        if n < 0:
            gained[name], got[name] = gained.get(name, 0) + n, n
    if g.get("live"):
        g["used"], g["gained"] = used, gained
    out = {k: v for k, v in effects.items() if k != "ratings"}
    if got:
        out["ratings"] = got
    return out, capped


def concrete(effects, focus=FOCUS_FALLBACK):
    """Exact effects: "focus": n becomes +1 on the first n ratings of his own training focus."""
    effects = effects or {}
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in effects.items() if k != "focus" and v}
    names = tuple(focus or ()) or FOCUS_FALLBACK
    for n in range(int(effects.get("focus", 0))):
        name = names[n % len(names)]
        out.setdefault("ratings", {})[name] = out.get("ratings", {}).get(name, 0) + 1
    return out


def add(total, effects):
    for k, v in effects.items():
        if isinstance(v, dict):
            for name, n in v.items():
                total.setdefault(k, {})[name] = total.get(k, {}).get(name, 0) + n
        else:
            total[k] = total.get(k, 0) + v
    return total


def filled(text, fill):
    text = text or ""
    for key, value in fill.items():
        text = text.replace("{" + key + "}", str(value))
    return text


def hurts(effects):
    """Only what costs him: an unearned week or crew never pays anything."""
    return {k: v for k, v in effects.items() if not isinstance(v, dict) and v < 0}


def week_effects(effects, o, grade, repeat, away, focus):
    """A tired or away bust keeps only what hurts. A repeat week pays half the points and fans."""
    effects = concrete(effects, focus)
    if grade == "bust" and (o["tired"] or away):
        effects = hurts(effects)
    if repeat:
        effects = {k: v // 2 if k in REPEAT_HALF and v > 0 else v for k, v in effects.items()}
    return {k: v for k, v in effects.items() if v}


def line_at(lines, r):
    return (r // BP) % len(lines) if lines else 0


def fresh(n, r, used):
    """Entry r picks out of n, skipping the ones in used (seen this summer). Once all n are used the pool starts over,
    never with the one just seen. used is changed."""
    if n <= 1:
        return 0
    if len(used) >= n:
        del used[:-1]
    i = r % n
    while i in used:
        i = (i + 1) % n
    used.append(i)
    return i


def _roll(p):
    r = p.get("r") if isinstance(p, dict) else None
    return r if isinstance(r, int) and not isinstance(r, bool) and r >= 0 else 0


def stored_picks(run, season, steps):
    """His picks for this summer, cleaned to {c, r}. Choices are checked against the content later."""
    if not isinstance(run, dict) or run.get("season") != season or not isinstance(run.get("picks"), list):
        return []
    return [{"c": p.get("c") if isinstance(p, dict) and isinstance(p.get("c"), str) else "", "r": _roll(p)} for p in run["picks"][:steps]]


def filled_picks(content, band, picks, seed, season, player_id):
    """Finish a summer he did not finish: default crew and weeks, twist "b", no finale. Rolls come from the seed."""
    out = list(picks)
    for step in range(len(out), steps_for(content, band)):
        r = rng_for(seed, "summer", season, player_id, step).randrange(ROLLS)
        if step == 0:
            c = content["default"]["crew"]
        elif step <= 2 * content["weeks"]:
            c = content["default"]["weeks"][band][(step - 1) // 2] if step % 2 else "b"
        else:
            c = ""
        out.append({"c": c, "r": r, "mine": False})
    return out


def _crew_pending(content, band):
    return {"kind": "crew", "week": 0, "options": [{"id": c["id"], "name": c["names"][band], "blurb": c["blurbs"][band],
                                                    "great": c.get("great") or {}, "bust": c.get("bust") or {}, "effects": c.get("effects") or {}}
                                                   for c in content["crews"]]}


def _mark(rules, energy, away):
    """Fresh needs a summer he played every week of. Cooked counts either way."""
    if energy >= rules["fresh"]["energy"] and not away:
        return "fresh"
    return "cooked" if energy <= rules["cooked"]["energy"] else None


def _endings(content, crew, band, weeks, energy, r, mine, fill):
    """mine = (all steps his, any step his, crew his). A partial run gets its own line, a no-show the unplanned one."""
    rules = content["endings"]
    every, some, crew_mine = mine

    def line(lines):
        return filled(lines[(r // 100) % len(lines)], fill) if lines else ""
    end = []
    if not every:
        kind = "partial" if some and rules.get("partial") else "unplanned"
        end.append({"id": kind, "text": line(rules[kind].get("lines")), "effects": {}})
    v = rules["variety"]
    played = [w for w in weeks if not w["away"]]
    kinds = {w["kind"] for w in played}
    if (len(played) == content["weeks"] and len({w["activity"] for w in played}) == len(played) and len(kinds) >= v["kinds"]
            and (not v.get("need") or v["need"] in kinds)):
        end.append({"id": "variety", "text": line(v["lines"]), "effects": dict(v["effects"])})
    mark = _mark(rules, energy, len(played) < len(weeks))
    if mark:
        end.append({"id": mark, "text": line(rules[mark]["lines"]), "effects": dict(rules[mark]["effects"])})
    showed = crew_mine and len(played) == len(weeks) == content["weeks"]  # the crew pays only if he was there every week
    paid = dict(crew.get("effects") or {}) if showed else hurts(crew.get("effects") or {})
    if paid:
        end.append({"id": "crew", "text": line((crew.get("lines") or {}).get(band)), "effects": paid})
    return end


def _ends_after(content, weeks, energy):
    """The end-of-summer marks a finale option would cause, so the option shows its real result."""
    rules = content["endings"]
    mark = _mark(rules, energy, any(w["away"] for w in weeks))
    return [{"id": mark, "effects": dict(rules[mark]["effects"])}] if mark else []


def play(content, band, picks, focus=FOCUS_FALLBACK, fill=None, growth=None):
    """The summer after these picks. A pick with "mine": False is a filled default (no finale, not his summer).
    growth = {"ratings": his ratings, "age": n} runs rating points through the summer budget in content["growth"]."""
    steps = steps_for(content, band)
    acts = {a["id"]: a for a in menu(content, band)}
    top = content["energy"]["max"]
    st = {"step": min(len(picks), steps), "done": False, "planned": False, "band": band, "crew": None, "crew_name": None,
          "energy": content["energy"]["start"], "max_energy": top, "weeks": [], "pending": None, "finale": None, "end": [], "totals": {}}
    if not picks:
        return dict(st, pending=_crew_pending(content, band))
    g = {"growth": content.get("growth"), "base": dict((growth or {}).get("ratings") or {}),
         "age": _number((growth or {}).get("age"), 0), "used": 0, "gained": {}, "live": True}
    peek = dict(g, live=False)
    crew = crews(content).get(picks[0]["c"]) or crews(content)[content["default"]["crew"]]
    st.update(crew=crew["id"], crew_name=crew["names"][band])
    fill = dict(fill or {}, crew=crew["names"][band])
    last, shown = None, {}
    for w in range(content["weeks"]):
        energy = st["energy"]
        peek.update(used=g["used"], gained=g["gained"])
        if len(picks) <= 1 + 2 * w:
            opts = []
            for a in acts.values():
                o = odds_bp(a, crew, energy, a["id"] == last)
                great = grow(week_effects(a["grades"]["great"]["effects"], dict(o, tired=False), "great", a["id"] == last, False, focus), peek)[0]
                opts.append(dict(id=a["id"], act=a, name=filled(a["name"], fill), kind=a["kind"], energy=a["energy"], repeat=a["id"] == last,
                                 tired=o["tired"], odds=percent(o), great=great))
            st["pending"] = {"kind": "activity", "week": w + 1, "options": opts}
            return st
        pa = picks[1 + 2 * w]
        act = acts.get(pa["c"]) or acts[content["default"]["weeks"][band][w]]
        twists = act.get("twists") or [BLANK_TWIST]
        index = fresh(len(twists), pa["r"], shown.setdefault(act["id"], []))  # no scene twice until he has seen them all
        twist, repeat = twists[index], act["id"] == last
        base = clamp(energy + act["energy"], 0, top)
        if len(picks) <= 2 + 2 * w:
            st["pending"] = {"kind": "twist", "week": w + 1, "activity": act["id"], "act": act, "name": filled(act["name"], fill),
                             "repeat": repeat, "index": index, "tired": energy + act["energy"] < 0, "text": filled(twist["text"], fill),
                             "options": [{"pick": "ab"[i], "label": filled(opt.get("label"), fill), "energy": opt.get("energy", 0),
                                          "edge": opt.get("edge", 0), "effects": grow(concrete(opt.get("effects"), focus), peek)[0],
                                          "odds": percent(odds_bp(act, crew, energy, repeat, opt.get("edge", 0))),
                                          "after": (after := clamp(energy + act["energy"] + opt.get("energy", 0), 0, top)), "gain": after - base}
                                         for i, opt in enumerate(twist["options"])]}
            return st
        pt = picks[2 + 2 * w]
        pick = pt["c"] if pt["c"] in ("a", "b") else "b"
        opt = twist["options"][0 if pick == "a" else 1]
        away = pt.get("mine") is False
        o = odds_bp(act, crew, energy, repeat, opt.get("edge", 0), away)
        grade = grade_of(o, pt["r"])
        lines = act.get("tired_lines") if o["tired"] and grade == "bust" and act.get("tired_lines") else act["grades"][grade]["lines"]
        if away and content.get("away_lines"):
            lines = content["away_lines"]
        pool = "away" if away and content.get("away_lines") else act["id"] + (":tired" if lines is act.get("tired_lines") else ":" + grade)
        n = fresh(len(lines or []), pt["r"] // BP, shown.setdefault(pool, []))
        twist_effects = concrete(opt.get("effects"), focus)
        if away or (o["tired"] and grade == "bust"):  # a bonus he had to show up for is not paid on a week he did not
            twist_effects = hurts(twist_effects)
        effects, capped = grow(add(week_effects(act["grades"][grade]["effects"], o, grade, repeat, away, focus), twist_effects), g)
        st["energy"] = clamp(energy + act["energy"] + opt.get("energy", 0), 0, top)
        row = {"week": w + 1, "activity": act["id"], "name": filled(act["name"], fill), "kind": act["kind"], "grade": grade,
               "tired": o["tired"], "repeat": repeat, "away": away, "line_index": n, "text": filled(lines[n], fill) if lines else "",
               "effects": effects, "before": energy, "energy": st["energy"], "odds": percent(o),
               "twist": {"index": index, "text": filled(twist["text"], fill), "pick": pick, "label": filled(opt.get("label"), fill),
                         "effects": twist_effects, "energy": opt.get("energy", 0)}}
        if capped:
            row["capped"] = capped
        if not away and (pa["c"] != act["id"] or pt["c"] != pick):
            row["swapped"] = True
        st["weeks"].append(row)
        add(st["totals"], effects)
        last = act["id"]
    finales = finales_for(content, band)
    if finales:
        index = picks[2 * content["weeks"]]["r"] % len(finales)
        fin = finales[index]
        if len(picks) < steps:
            peek.update(used=g["used"], gained=g["gained"])
            opts = []
            for o in fin["options"]:
                after = clamp(st["energy"] + o.get("energy", 0), 0, top)
                eff, capped = grow(concrete(o.get("effects"), focus), peek)
                opts.append({"id": o["id"], "label": filled(o.get("label"), fill), "energy": o.get("energy", 0), "effects": eff,
                             "after": after, "gain": after - st["energy"], "ends": _ends_after(content, st["weeks"], after)})
                if capped:
                    opts[-1]["capped"] = capped
            st["pending"] = {"kind": "finale", "week": content["weeks"] + 1, "index": index, "text": filled(fin["text"], fill), "options": opts}
            return st
        fp = picks[steps - 1]
        opt = next((o for o in fin["options"] if o["id"] == fp["c"]), None) if fp.get("mine", True) else None
        swapped = fp.get("mine", True) and opt is None and bool(fin["options"])
        opt = fin["options"][0] if swapped else opt
        if opt:
            n = line_at(opt.get("lines"), fp["r"])
            st["energy"] = clamp(st["energy"] + opt.get("energy", 0), 0, top)
            effects, capped = grow(concrete(opt.get("effects"), focus), g)
            st["finale"] = {"index": index, "text": filled(fin["text"], fill), "pick": opt["id"], "label": filled(opt.get("label"), fill),
                            "line_index": n, "line": filled(opt["lines"][n], fill) if opt.get("lines") else "",
                            "effects": effects, "energy": opt.get("energy", 0)}
            if capped:
                st["finale"]["capped"] = capped
            if swapped:
                st["finale"]["swapped"] = True
            add(st["totals"], effects)
    mine = [p.get("mine", True) for p in picks[:steps]]
    st["planned"] = all(mine)
    st["end"] = _endings(content, crew, band, st["weeks"], st["energy"], picks[steps - 1]["r"], (all(mine), any(mine), mine[0]), fill)
    for row in st["end"]:
        add(st["totals"], row["effects"])
    return dict(st, done=True, step=steps)


def replay(content, player, run, season, focus=FOCUS_FALLBACK, fill=None, seed=None):
    """The state after his stored picks, like the page shows it. With a seed the rest of the summer is filled in.
    A started run replays with the level and ratings frozen at his first pick."""
    band = band_of(player, run_level(run, season))
    picks = stored_picks(run, season, steps_for(content, band))
    if seed is not None:
        picks = filled_picks(content, band, picks, seed, season, player["id"])
    fill = dict({"name": player.get("name", "")}, **(fill or {}))
    base = frozen(run, season).get("ratings")
    growth = {"ratings": base if isinstance(base, dict) else player.get("ratings") or {}, "age": player.get("age")}
    return dict(play(content, band, picks, focus, fill, growth), season=season)


def replay_fingerprint(content):
    """What the replay pays, not its words: 1,600 seeded summers (finished, half finished and filled by the engine).
    A run stores this at its first pick; the same content under other code, or other content, gives another one."""
    r, out = random.Random(2), []
    for band in ("prep", "college", "pro", "vet"):
        ids = [a["id"] for a in menu(content, band)]
        for i in range(400 if ids else 0):
            picks = [{"c": r.choice([c["id"] for c in content["crews"]]), "r": r.randrange(10 ** 6)}]
            for _ in range(content["weeks"]):
                picks += [{"c": r.choice(ids[:3] if i % 2 else ids), "r": r.randrange(10 ** 6)}, {"c": r.choice("ab"), "r": r.randrange(10 ** 6)}]
            fins = finales_for(content, band)
            if fins:
                picks.append({"c": r.choice(fins[picks[-2]["r"] % len(fins)]["options"])["id"], "r": r.randrange(10 ** 6)})
            if i % 3 == 0:
                picks = filled_picks(content, band, picks[:r.randrange(len(picks))], str(i), 2026, "q")
            st = play(content, band, picks, ("F1", "F2", "F3"), {}, {"ratings": {"F1": 60, "F2": 118}, "age": 20 + i % 15})
            out.append([[w["activity"], w["grade"], w["twist"]["index"], w["twist"]["pick"], w["effects"], w["energy"], w["away"]] for w in st["weeks"]]
                       + [(st["finale"] or {}).get("pick"), (st["finale"] or {}).get("effects"), [[e["id"], e["effects"]] for e in st["end"]], st["totals"]])
    return hashlib.sha256(json.dumps(out, sort_keys=True).encode()).hexdigest()[:16]


_PRINTS = {}


def unreplayable(content, run, season):
    """None when this engine pays a started run exactly as the page showed it, else why not, in words Gug can act on."""
    run = frozen(run, season)
    if not run.get("picks"):
        return None
    lacks = [k for k in ("version", "rules", "math", "replay", "focus_ratings") if k not in run]
    if lacks:
        return f"it was started before runs stored their build (no {', '.join(lacks)})"
    if run["rules"] != RULES:
        return f"it was started under replay rules {run['rules']} and this engine only has rules {RULES}"
    if run["version"] == content.get("version"):
        if run["math"] != content.get("math") or run["replay"] != REPLAY:
            return f"version {run['version']} changed after it started (it stored math {run['math']}, replay {run['replay']})"
        return None
    old, found = pinned(content, run, season)
    if not found:
        return f"content/summer-v{run['version']}.json is missing"
    key = (old.get("version"), old.get("math"))
    if key not in _PRINTS:
        _PRINTS[key] = replay_fingerprint(old)
    if old.get("math") != run["math"] or _PRINTS[key] != run["replay"]:
        return f"content/summer-v{run['version']}.json no longer replays the way it did when he started (this engine gives replay {_PRINTS[key]})"
    return None


def pinned(content, run, season):
    """The content his run was priced with at his first pick, and whether it is that one. An older version comes from
    the archive. If it is gone, the summer is priced with the content now and says so."""
    run = frozen(run, season)
    want = run.get("version")
    if not isinstance(want, int) or isinstance(want, bool):
        return content, not run.get("picks")  # a started run with no version cannot say what it was priced with
    if want == content.get("version"):
        return content, True
    try:
        old = json.loads((Path(ARCHIVE) / f"summer-v{want}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return content, False
    return (old, True) if isinstance(old, dict) and old.get("version") == want else (content, False)


def _age_note(content, player, run, season):
    """The age the page played with is stored at his first pick. The engine's own age prices the summer, and if the
    stored one would price it differently the journal says so."""
    saw, used = frozen(run, season).get("age"), player.get("age")
    if not isinstance(saw, int) or isinstance(saw, bool) or not isinstance(used, (int, float)) or saw == used:
        return None
    level = run_level(run, season) or player.get("level")
    rows = (content.get("growth") or {}).get("age") or []
    same = band_of({"level": level, "age": saw}) == band_of({"level": level, "age": used}) and _band_bp(rows, saw, True) == _band_bp(rows, used, True)
    return None if same else {"saw": saw, "used": used}


def resolve(content, player, run, season, seed="cv", training=None, fill=None, sim_id=None):
    """Play his whole summer out. Pure: returns the journal and changes nothing. sim_id is the offseason sim settling
    it: a run started on a sim that was replaced carries over with the same picks and prices, and says so."""
    bad = unreplayable(content, run, season)  # any build difference, archives included: flagged in the journal
    content, kept = pinned(content, run, season)
    kept = kept and not bad
    was = frozen(run, season)
    st = replay(content, player, run, season, focus_ratings(player, training, run, season), fill, seed)
    keys = ("season", "band", "planned", "crew", "crew_name", "energy", "totals", "weeks", "finale", "end")
    out = {k: st[k] for k in keys}
    out["version"] = content.get("version")
    out["content_changed"] = not kept
    if was.get("carried_from") is not None:  # the database moved it to a new sim at a later pick
        out["carried_from"] = was["carried_from"]
    elif sim_id is not None and was.get("sim_id") is not None and str(was["sim_id"]) != str(sim_id):
        out["carried_from"] = was["sim_id"]
    age = _age_note(content, player, run, season)
    if age:
        out["age_changed"] = age
    if was.get("picks") and was.get("rules") != RULES:  # only these rules are here: settled by them, and said so
        out["rules_changed"] = {"saw": was.get("rules") if isinstance(was.get("rules"), int) else None, "used": RULES}
    return out


def apply(player, journal):
    """Give him what the journal says. Returns the ledger entries for the points."""
    sim_id = f"offseason-{journal['season']}"
    rows = journal["weeks"] + ([dict(journal["finale"], id="finale")] if journal.get("finale") else []) + journal["end"]
    for row in rows:
        effects = dict(row["effects"])
        coach = effects.pop("trust", 0)
        effects.pop("points", 0)
        apply_effects(player, effects)
        if coach:
            trust.bump(player, coach, "summer", row.get("name") or row.get("label") or row["id"])
    player["summer"] = journal
    points = journal["totals"].get("points", 0)
    return [make_entry(sim_id, player["id"], "summer", points)] if points > 0 else []


def refusals(players, content, season):
    """Pure: what step_summer would refuse for these friends, so the runner can say so before the claim."""
    friends = [p for p in players if p.get("friend") and p.get("status") == "active"
               and (p.get("summer") or {}).get("season") != season]
    if not content:
        played = any(frozen(p.get("summer_run"), season).get("picks") for p in friends)
        return ["content/summer.json is missing, so friends who played their summer cannot be paid"] if played else []
    stuck = [f"{p['id']} ({p.get('name')}): {why}" for p in friends if "replay" in frozen(p.get("summer_run"), season)
             and (why := unreplayable(content, p.get("summer_run"), season))]
    if not stuck or os.environ.get(REPRICE) == "1":
        return []
    return [f"{len(stuck)} summer run(s) cannot be paid the way they were shown: {'; '.join(stuck[:5])}"]


def step_summer(uni, cfg):
    """Offseason step: every friend's summer, played or not. Runs once per season per friend."""
    from . import points as points_mod
    content, season = cfg.summer, uni["calendar"]["season"]
    friends = [p for p in sorted((p for p in uni["players"].values() if p.get("friend") and p["status"] == "active"), key=lambda p: p["id"])
               if (p.get("summer") or {}).get("season") != season]
    if not content:
        if any(frozen(p.get("summer_run"), season).get("picks") for p in friends):
            raise SummerRefused("content/summer.json is missing, so friends who played their summer cannot be paid; "
                                "put it back from the release that served the window, then run again")
        return {"skipped": True}
    # a run with a stored build this engine cannot replay stops here; one from before runs stored a build (none live) is
    # settled now and flagged in its journal
    stuck = [f"{p['id']} ({p.get('name')}): {why}" for p in friends if "replay" in frozen(p.get("summer_run"), season)
             and (why := unreplayable(content, p.get("summer_run"), season))]
    if stuck and os.environ.get(REPRICE) != "1":
        raise SummerRefused(f"{len(stuck)} summer run(s) cannot be paid the way they were shown: {'; '.join(stuck[:5])}. Put back "
                            f"the content/summer-v*.json and engine from the release that served the window, then run again. "
                            f"To settle them by today's rules instead, each journal saying so, run once with {REPRICE}=1")
    done = 0
    for p in friends:
        fill = cfg.summer_fill(p, uni) if cfg.summer_fill else {}
        sim_id = ((uni.get("db") or {}).get("current") or {}).get("id")
        journal = resolve(content, p, p.get("summer_run"), season, cfg.seed, cfg.training, fill, sim_id)
        start = int(p.get("fans", 0))
        points_mod.post(uni, apply(p, journal))
        fans_mod.summer_fans(uni, p, int(p.get("fans", 0)) - start)
        uni.setdefault("events", []).append({"id": f"summer:{season}:{p['id']}", "type": "summer_done", "payload": {
            "player_id": p["id"], "name": p["name"], "crew": journal["crew_name"], "planned": journal["planned"],
            "weeks": [{"name": w["name"], "grade": w["grade"]} for w in journal["weeks"]],
            "finale": (journal["finale"] or {}).get("label")}})
        done += 1
    return {"friends": done}
