import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

STATS = {"pts", "reb", "oreb", "dreb", "ast", "stl", "blk", "tov", "fgm", "fga",
         "tpm", "tpa", "ftm", "fta", "min", "dd", "td", "wins"}
OPS = {">=", "<=", ">", "<", "=="}
POSITIONS = {"PG", "SG", "SF", "PF", "C"}
TIERS = {"easy": 50, "medium": 50, "hard": 50}
MIN_CHALLENGES = 160
MAX_GAMES = 5
PER_GAME_CEILING = {"pts": 45, "reb": 22, "oreb": 8, "dreb": 15, "ast": 16, "stl": 6, "blk": 6,
                    "tov": 2, "fgm": 15, "fga": 25, "tpm": 7, "tpa": 12, "ftm": 14, "fta": 16,
                    "min": 42, "dd": 1, "td": 1}
TOTAL_CEILING = {"pts": 140, "reb": 70, "oreb": 30, "dreb": 50, "ast": 55, "stl": 14, "blk": 16,
                 "tov": 10, "fgm": 55, "fga": 110, "tpm": 22, "tpa": 50, "ftm": 40, "fta": 50,
                 "min": 210, "wins": 5}

KNOWN_SLOTS = {"name", "team", "opp", "pts", "reb", "ast", "stl", "blk", "score", "streak",
               "friend", "friend_team", "pick", "round", "school", "pos", "hometown", "stat",
               "value", "prev", "award", "season", "level", "years", "points", "challenge",
               "old_team", "new_team", "coach", "weeks", "injury", "from_team", "overtimes",
               "play", "contest"}

TEMPLATE_MINIMUMS = {"recap": 25, "draft_pick": 25, "signing": 25, "milestone": 25,
                     "news": 25, "ping": 15, "highlight": 25}
PING_MAX_LEN = 120

COLBY_MINIMUMS = {
    "greetings": (20, None),
    "idle": (40, None),
    "sim_reactions": (None, {"great_game": 10, "bad_game": 10, "benched": 10, "injured": 10,
                             "won": 10, "lost": 10}),
    "level_up": (None, {"promoted_college": 8, "drafted": 8, "retired": 8}),
    "reveal_intros": (8, None),
}

BANNED = [r"\bjourney\w*", r"\bdiv(e|es|ed|ing)\b", r"\btestament\b", r"\belevat\w*",
          r"\bunleash\w*", r"\bembrac\w*", r"\bnavigat\w*", r"\brealm\w*", r"\btapestr\w*",
          r"\bnot just\b", r"\bdelv\w*", r"\bseamless\w*", r"\bgame[- ]changer\b"]
BANNED_CHARS = {"—": "em-dash", "–": "en-dash", "!!": "double exclamation"}
BAD_ORDINALS = re.compile(r"\}(th|st|nd|rd)\b")
SLOT = re.compile(r"\{([^{}]*)\}")
NEAR_DUP = 0.7

errors = []


def fail(where, msg):
    errors.append(f"{where}: {msg}")


def load(rel):
    path = ROOT / rel
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        fail(rel, f"cannot load ({exc})")
        return None


def check_text(where, text, allowed_slots):
    if not isinstance(text, str) or not text.strip():
        fail(where, "empty or not a string")
        return
    if text != text.strip() or "  " in text:
        fail(where, f"stray whitespace: {text!r}")
    lower = text.lower()
    for pattern in BANNED:
        if re.search(pattern, lower):
            fail(where, f"banned word /{pattern}/: {text}")
    for char, label in BANNED_CHARS.items():
        if char in text:
            fail(where, f"{label}: {text}")
    if BAD_ORDINALS.search(text):
        fail(where, f"ordinal glued to a slot breaks on 1/2/3: {text}")
    stripped = SLOT.sub("", text)
    if "{" in stripped or "}" in stripped:
        fail(where, f"unbalanced braces: {text}")
    for slot in SLOT.findall(text):
        if allowed_slots is None:
            fail(where, f"placeholder {{{slot}}} not allowed here: {text}")
        elif slot not in allowed_slots:
            fail(where, f"unknown placeholder {{{slot}}}: {text}")


def normalize(text):
    return re.sub(r"[^a-z0-9{} ]", "", text.lower())


def check_pool(where, items, minimum, allowed_slots, max_len=None):
    if not isinstance(items, list):
        fail(where, "expected a list")
        return
    if minimum and len(items) < minimum:
        fail(where, f"has {len(items)}, needs {minimum}")
    for i, text in enumerate(items):
        check_text(f"{where}[{i}]", text, allowed_slots)
        if max_len and isinstance(text, str) and len(text) > max_len:
            fail(f"{where}[{i}]", f"longer than {max_len} chars: {text}")
    norm = [normalize(t) for t in items if isinstance(t, str)]
    for i in range(len(norm)):
        for j in range(i + 1, len(norm)):
            ratio = difflib.SequenceMatcher(None, norm[i], norm[j]).ratio()
            if ratio > NEAR_DUP:
                fail(where, f"near-duplicate ({ratio:.2f}): {items[i]!r} ~ {items[j]!r}")


def check_challenges():
    data = load("challenges.json")
    if data is None:
        return {}
    if not isinstance(data, list):
        fail("challenges.json", "expected a top-level list")
        return {}
    ids, texts, tiers = set(), [], {t: 0 for t in TIERS}
    for i, ch in enumerate(data):
        where = f"challenges[{i}]"
        if set(ch) != {"id", "tier", "text", "stat_check", "positions"}:
            fail(where, f"bad keys {sorted(ch)}")
            continue
        where = f"challenges[{ch['id']}]"
        if ch["id"] in ids:
            fail(where, "duplicate id")
        ids.add(ch["id"])
        if ch["tier"] not in TIERS:
            fail(where, f"bad tier {ch['tier']}")
        else:
            tiers[ch["tier"]] += 1
        check_text(where, ch["text"], None)
        if len(ch["text"]) > 70:
            fail(where, f"text over 70 chars: {ch['text']}")
        texts.append(ch["text"])
        positions = ch["positions"]
        if positions is not None and (not positions or not set(positions) <= POSITIONS):
            fail(where, f"bad positions {positions}")
        sc = ch["stat_check"]
        if set(sc) != {"stat", "op", "value", "games", "window"}:
            fail(where, f"bad stat_check keys {sorted(sc)}")
            continue
        if sc["stat"] not in STATS:
            fail(where, f"unknown stat {sc['stat']}")
        if sc["op"] not in OPS:
            fail(where, f"bad op {sc['op']}")
        if sc["window"] != "sim":
            fail(where, "window must be 'sim'")
        if not isinstance(sc["value"], (int, float)) or sc["value"] < 0:
            fail(where, f"bad value {sc['value']}")
            continue
        games = sc["games"]
        if games == "total":
            ceiling = TOTAL_CEILING.get(sc["stat"])
            if ceiling is None:
                fail(where, f"stat {sc['stat']} cannot use a total window")
            elif sc["op"] in (">=", ">") and sc["value"] > ceiling:
                fail(where, f"total {sc['value']} {sc['stat']} is not realistic in one sim")
        elif isinstance(games, int) and 1 <= games <= MAX_GAMES:
            ceiling = PER_GAME_CEILING.get(sc["stat"])
            if ceiling is None:
                fail(where, f"stat {sc['stat']} must use a total window")
            elif sc["op"] in (">=", ">") and sc["value"] > ceiling:
                fail(where, f"{sc['value']} {sc['stat']} in a game is not realistic")
            elif sc["op"] in ("<=", "<") and sc["value"] > ceiling:
                fail(where, f"'at most {sc['value']} {sc['stat']}' is too easy")
        else:
            fail(where, f"games must be 1..{MAX_GAMES} or 'total', got {games!r}")
    if len(data) < MIN_CHALLENGES:
        fail("challenges.json", f"has {len(data)}, needs {MIN_CHALLENGES}")
    for tier, minimum in TIERS.items():
        if tiers[tier] < minimum:
            fail("challenges.json", f"tier {tier} has {tiers[tier]}, needs {minimum}")
    groups = {}
    for ch in data:
        groups.setdefault((ch["tier"], ch["stat_check"]["stat"]), []).append(ch["text"])
    for (tier, stat), group in sorted(groups.items()):
        check_pool(f"challenges.{tier}.{stat}", group, 0, None)
    if len(set(texts)) != len(texts):
        fail("challenges.json", "duplicate challenge text")
    covered = set()
    for ch in data:
        covered |= set(ch.get("positions") or POSITIONS)
    if covered != POSITIONS:
        fail("challenges.json", f"positions not covered: {POSITIONS - covered}")
    restricted = {}
    for ch in data:
        for pos in ch.get("positions") or []:
            restricted[pos] = restricted.get(pos, 0) + 1
    for pos in POSITIONS:
        if restricted.get(pos, 0) < 5:
            fail("challenges.json", f"only {restricted.get(pos, 0)} challenges aimed at {pos}")
    return {"challenges": {**tiers, "total": len(data)}}


def declared_slots(where, data):
    slots = data.get("placeholders")
    if not isinstance(slots, list) or not slots:
        fail(where, "missing top-level placeholders list")
        return set()
    unknown = set(slots) - KNOWN_SLOTS
    if unknown:
        fail(where, f"placeholders not in the known set: {sorted(unknown)}")
    return set(slots)


def walk_pools(where, node, minimum, slots, counts, used, max_len=None):
    if isinstance(node, list):
        check_pool(where, node, minimum, slots, max_len)
        counts[where] = len(node)
        for text in node:
            if isinstance(text, str):
                used.update(SLOT.findall(text))
    elif isinstance(node, dict):
        for key, child in node.items():
            walk_pools(f"{where}.{key}", child, minimum, slots, counts, used, max_len)
    else:
        fail(where, "expected list or object")


def check_colby():
    data = load("colby.json")
    if data is None:
        return {}
    slots = declared_slots("colby.json", data)
    counts, used = {}, set()
    for section, (total_min, per_key) in COLBY_MINIMUMS.items():
        node = data.get(section)
        where = f"colby.{section}"
        if node is None:
            fail(where, "missing")
            continue
        if per_key:
            for key, minimum in per_key.items():
                if key not in node:
                    fail(where, f"missing {key}")
                else:
                    walk_pools(f"{where}.{key}", node[key], minimum, slots, counts, used)
        elif isinstance(node, dict):
            walk_pools(where, node, 5, slots, counts, used)
            size = sum(len(v) for v in node.values() if isinstance(v, list))
            if size < total_min:
                fail(where, f"has {size}, needs {total_min}")
        else:
            walk_pools(where, node, total_min, slots, counts, used)
    every = [t for pool in iter_lists(data) for t in pool]
    dupes = {t for t in every if every.count(t) > 1}
    for t in dupes:
        fail("colby.json", f"exact duplicate line: {t}")
    unused = slots - used
    if unused:
        fail("colby.json", f"declared but unused placeholders: {sorted(unused)}")
    return counts


def iter_lists(node):
    if isinstance(node, list):
        yield [t for t in node if isinstance(t, str)]
    elif isinstance(node, dict):
        for key, child in node.items():
            if key != "placeholders":
                yield from iter_lists(child)


def check_templates():
    counts = {}
    folder = ROOT / "templates"
    found = {p.stem for p in folder.glob("*.json")}
    for name in sorted(set(TEMPLATE_MINIMUMS) - found):
        fail(f"templates/{name}.json", "missing")
    for name in sorted(found & set(TEMPLATE_MINIMUMS)):
        rel = f"templates/{name}.json"
        data = load(rel)
        if data is None:
            continue
        slots = declared_slots(rel, data)
        situations = data.get("situations")
        if not isinstance(situations, dict) or not situations:
            fail(rel, "missing situations object")
            continue
        used = set()
        max_len = PING_MAX_LEN if name == "ping" else None
        walk_pools(name, situations, TEMPLATE_MINIMUMS[name], slots, counts, used, max_len)
        every = [t for pool in iter_lists(situations) for t in pool]
        for t in {t for t in every if every.count(t) > 1}:
            fail(rel, f"exact duplicate line: {t}")
        unused = slots - used
        if unused:
            fail(rel, f"declared but unused placeholders: {sorted(unused)}")
        if "{name}" not in json.dumps(situations) and "name" in slots:
            fail(rel, "never uses {name}")
    return counts


def check_college_pitches():
    data = load("college_pitches.json")
    if data is None:
        return {}
    for team, lines in data.items():
        check_pool(f"college_pitches.{team}", lines, 3, {"pos", "name", "team"})
    every = [t for lines in data.values() for t in lines]
    for t in {t for t in every if every.count(t) > 1}:
        fail("college_pitches.json", f"exact duplicate line: {t}")
    return {"college_pitches": len(every)}


QUEST_STATS = {"pts", "reb", "ast", "stl", "blk", "tpm", "ftm", "fta", "fgm", "oreb", "dreb", "min", "tov", "dd"}


def check_quest_templates():
    rel = "challenge_templates.json"
    items = load(rel) or []
    seen = set()
    for t in items:
        where = f"{rel}:{t.get('id')}"
        if t.get("id") in seen:
            fail(where, "duplicate id")
        seen.add(t.get("id"))
        if t.get("stat") not in QUEST_STATS:
            fail(where, f"unknown stat {t.get('stat')}")
        if t.get("mode") not in ("game", "games", "total") or t.get("op") not in (">=", "<="):
            fail(where, "mode must be game/games/total and op >= or <=")
        text = t.get("text", "")
        if t.get("n") is None and "{n}" not in text:
            fail(where, "text needs {n} or a fixed n")
        if ("{g}" in text) != (t.get("mode") == "games"):
            fail(where, "{g} belongs in games mode only")
        if "\u2014" in text or "!" in text:
            fail(where, "no dashes or exclamation marks")
    tiers_ok = {s for s in (t.get("stat") for t in items)}
    if len(tiers_ok) < 6:
        fail(rel, "needs at least 6 different stats so each tier can pick a different one")
    return {"quest templates": len(items)}


REAL_BRANDS = ("nike", "adidas", "reebok", "puma", "under armour", "jordan", "gatorade", "powerade", "coca", "pepsi",
               "sprite", "red bull", "monster", "mcdonald", "burger king", "wendy", "taco bell", "subway", "domino",
               "pizza hut", "papa john", "kfc", "doritos", "lay's", "ford", "toyota", "chevy", "chevrolet", "honda",
               "verizon", "at&t", "t-mobile", "sprint", "geico", "state farm", "allstate", "progressive", "apple",
               "samsung", "google", "amazon", "chase", "wells fargo", "bank of america", "visa", "mastercard", "foot locker")
BRAND_STATS = ("pts", "reb", "ast", "stl", "blk", "tpm")


def check_brand_deals():
    rel = "brand_deals.json"
    data = load(rel)
    if not isinstance(data, dict):
        return {}
    rules, brands = data.get("rules") or {}, data.get("brands") or []
    levels = ("prep", "college", "pro")
    for key in ("slots", "pay_cap", "tiers"):
        if set(rules.get(key) or {}) != set(levels):
            fail(rel, f"rules.{key} needs prep, college and pro")
    for level in levels:
        tiers = (rules.get("tiers") or {}).get(level) or []
        if len(tiers) != 3 or tiers != sorted(tiers) or len(set(tiers)) != 3:
            fail(rel, f"{level} needs three rising fan tiers, got {tiers}")
    for key in ("offer_count", "offer_sims", "cooldown_sims"):
        if not isinstance(rules.get(key), int) or rules[key] < 1:
            fail(rel, f"rules.{key} must be a whole number above zero")
    schema = (ROOT.parent / "db" / "schema.sql").read_text(encoding="utf-8")
    m = re.search(r"\('brand_rules', '(\{.*?\})'\)", schema)
    mirror = json.loads(m.group(1)) if m else None
    if not mirror or mirror.get("slots") != rules.get("slots") or mirror.get("drop") != rules.get("drop"):
        fail(rel, "rules.slots and rules.drop must match the brand_rules setting in db/schema.sql")
    seen_ids, seen_names = set(), set()
    for i, b in enumerate(brands):
        where = f"{rel}[{b.get('id', i)}]"
        for key in ("id", "name", "level", "tier", "pay", "sims", "exposure", "pitch", "goal"):
            if key not in b:
                fail(where, f"missing {key}")
        if b.get("id") in seen_ids or b.get("name") in seen_names:
            fail(where, "duplicate id or name")
        seen_ids.add(b.get("id"))
        seen_names.add(b.get("name"))
        level = b.get("level")
        if level not in levels:
            fail(where, f"unknown level {level}")
            continue
        if b.get("tier") not in (1, 2, 3):
            fail(where, "tier must be 1, 2 or 3")
        cap = rules.get("pay_cap", {}).get(level, 0)
        if not isinstance(b.get("pay"), int) or not 1 <= b["pay"] <= cap:
            fail(where, f"pay must be 1..{cap} (the level's per-sim cap)")
        if not isinstance(b.get("sims"), int) or not 3 <= b["sims"] <= 15:
            fail(where, "sims must be 3..15")
        lower = b.get("name", "").lower()
        for real in REAL_BRANDS:
            if re.search(r"\b" + re.escape(real) + r"\b", lower):
                fail(where, f"looks like a real company ({real}); sponsors must be made up")
        check_text(where + ".name", b.get("name"), set())
        check_text(where + ".pitch", b.get("pitch"), set())
        goal = b.get("goal") or {}
        if goal.get("stat") not in BRAND_STATS:
            fail(where, f"goal stat must be one of {BRAND_STATS}")
        if "{n}" not in goal.get("text", ""):
            fail(where, "goal text needs {n}")
        check_text(where + ".goal", goal.get("text"), {"n", "s"})
        if not isinstance(goal.get("n"), int) or goal["n"] < 1 or goal.get("bonus") not in (1, 2):
            fail(where, "goal needs a default n of at least 1 and a bonus of 1 or 2")
    for level in levels:
        if {b.get("tier") for b in brands if b.get("level") == level} != {1, 2, 3}:
            fail(rel, f"{level} needs sponsors at tiers 1, 2 and 3")
        if sum(1 for b in brands if b.get("level") == level and b.get("tier") == 1) < rules.get("offer_count", 3):
            fail(rel, f"{level} needs at least {rules.get('offer_count', 3)} tier 1 sponsors so a first batch fills up")
    return {"brand deals": len(brands)}


def main():
    counts = {}
    counts.update(check_quest_templates())
    counts.update(check_brand_deals())
    counts.update(check_college_pitches())
    counts.update(check_challenges())
    counts.update(check_colby())
    counts.update(check_templates())
    if "-v" in sys.argv:
        for key, value in counts.items():
            print(f"  {key}: {value}")
    if errors:
        for line in errors:
            print("FAIL", line)
        print(f"{len(errors)} problem(s)")
        return 1
    print("content ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
