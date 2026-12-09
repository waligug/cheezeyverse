import difflib
import itertools
import json
import re
import sys
from pathlib import Path

CARDS_PATH = Path(__file__).with_name("choice_cards.json")
EXPECTED_COUNT = 200
LEVELS = {"prep", "college", "pro"}
PATHS = {"shooter", "slasher", "floor_general", "big", "two_way"}
ROLES = {"starter", "bench", "any"}
RATINGS = {"InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness",
           "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping",
           "Strength", "Stamina"}
TENDENCIES = {"3pUsage", "Fouling"}
SLIDERS = {"threes", "attack_rim", "post_up", "pass_first", "crash_boards", "gamble_defense", "physical"}
CARD_KEYS = {"id", "level", "path", "when", "title", "body", "options", "safe_option"}
OPTIONAL_CARD_KEYS = {"tone"}
WHEN_KEYS = {"min_sims_in_season", "role", "context"}
OPTION_KEYS = {"id", "label", "result", "effects"}
EFFECT_KEYS = {"points", "ratings", "tendencies", "sliders", "morale", "team_move"}
BANNED = [r"\bjourney", r"\bdiv(e|es|ed|ing)\b", r"\btestament", r"\belevat", r"\bunleash",
          r"\bembrac", r"\bnavigat", r"\brealm", r"\btapestr", r"it'?s not just",
          r"little did you know", "—", "–", "!"]
POINTS_RANGE = (-5, 15)
MORALE_RANGE = (-3, 3)
RATING_STEP_MAX = 3
RATING_GAIN_MAX = 3
TENDENCY_STEP_MAX = 5
SLIDER_STEP_MAX = 1
TITLE_WORDS = (2, 5)
BODY_SENTENCES = (1, 3)
LABEL_WORDS_MAX = 8
RESULT_WORDS_MAX = 18
RESULT_SENTENCES_MAX = 2
SIMILAR_BODY_RATIO = 0.6

problems = []


def problem(card_id, msg):
    problems.append(f"{card_id}: {msg}")


def sentences(text):
    return len([s for s in re.split(r"(?<=[.?])\s+", text.strip()) if s])


def words(text):
    return len(text.split())


def upside(e):
    gains = sum(v for v in e["ratings"].values() if v > 0)
    return max(e["points"], 0) + 2 * gains + max(e["morale"], 0)


def has_downside(e):
    return (e["points"] < 0 or e["morale"] < 0 or e["team_move"]
            or any(v < 0 for v in e["ratings"].values()))


def check_text(cid, field, text, placeholders):
    if not isinstance(text, str) or not text.strip():
        problem(cid, f"{field} is empty")
        return
    low = text.lower()
    for pattern in BANNED:
        if re.search(pattern, low):
            problem(cid, f"{field} has banned text /{pattern}/: {text}")
    for slot in re.findall(r"\{[^}]*\}", text):
        if slot not in placeholders:
            problem(cid, f"{field} uses undocumented placeholder {slot}")


def check_effects(cid, e):
    if not isinstance(e, dict) or set(e) != EFFECT_KEYS:
        problem(cid, f"effects keys wrong: {sorted(e) if isinstance(e, dict) else e}")
        return False
    if not isinstance(e["points"], int) or not POINTS_RANGE[0] <= e["points"] <= POINTS_RANGE[1]:
        problem(cid, f"points out of range: {e['points']}")
    if not isinstance(e["morale"], int) or not MORALE_RANGE[0] <= e["morale"] <= MORALE_RANGE[1]:
        problem(cid, f"morale out of range: {e['morale']}")
    if not isinstance(e["team_move"], bool):
        problem(cid, "team_move must be a bool")
    for group, allowed, step in (("ratings", RATINGS, RATING_STEP_MAX),
                                 ("tendencies", TENDENCIES, TENDENCY_STEP_MAX),
                                 ("sliders", SLIDERS, SLIDER_STEP_MAX)):
        for k, v in e[group].items():
            if k not in allowed:
                problem(cid, f"unknown {group} key {k}")
            if not isinstance(v, int) or v == 0 or abs(v) > step:
                problem(cid, f"{group}.{k} step out of range: {v}")
    if sum(v for v in e["ratings"].values() if v > 0) > RATING_GAIN_MAX:
        problem(cid, "rating gains above +3 total")
    return True


def check_card(card, doc):
    cid = card.get("id", "?")
    keys = set(card)
    if not CARD_KEYS <= keys or keys - CARD_KEYS - OPTIONAL_CARD_KEYS:
        problem(cid, f"card keys wrong: {sorted(keys)}")
        return
    if not re.fullmatch(r"cc_\d{3}", cid):
        problem(cid, "id must look like cc_001")
    if "tone" in card and card["tone"] not in doc.get("tones", []):
        problem(cid, f"unknown tone {card['tone']}")
    if not isinstance(card["level"], list) or not card["level"] or not set(card["level"]) <= LEVELS:
        problem(cid, f"bad level {card['level']}")
    if card["path"] is not None and card["path"] not in PATHS:
        problem(cid, f"bad path {card['path']}")
    when = card["when"]
    if not isinstance(when, dict) or set(when) != WHEN_KEYS:
        problem(cid, f"when keys wrong: {when}")
    else:
        if not isinstance(when["min_sims_in_season"], int) or when["min_sims_in_season"] < 0:
            problem(cid, "min_sims_in_season must be an int >= 0")
        if when["role"] not in ROLES:
            problem(cid, f"bad role {when['role']}")
        if when["context"] is not None and when["context"] not in doc.get("contexts", {}):
            problem(cid, f"undocumented context {when['context']}")

    placeholders = doc.get("placeholders", {})
    check_text(cid, "title", card["title"], placeholders)
    check_text(cid, "body", card["body"], placeholders)
    if not TITLE_WORDS[0] <= words(card["title"]) <= TITLE_WORDS[1]:
        problem(cid, f"title should be 2-5 words: {card['title']}")
    if not BODY_SENTENCES[0] <= sentences(card["body"]) <= BODY_SENTENCES[1]:
        problem(cid, f"body should be 1-3 sentences: {card['body']}")

    options = card["options"]
    if not isinstance(options, list) or not 2 <= len(options) <= 3:
        problem(cid, "needs 2 or 3 options")
        return
    ids = [o.get("id") for o in options]
    if ids != list("abc"[:len(options)]):
        problem(cid, f"option ids should be a, b, c in order: {ids}")
    effects = {}
    for o in options:
        oid = f"{cid}.{o.get('id')}"
        if set(o) != OPTION_KEYS:
            problem(oid, f"option keys wrong: {sorted(o)}")
            continue
        check_text(oid, "label", o["label"], placeholders)
        check_text(oid, "result", o["result"], placeholders)
        if words(o["label"]) > LABEL_WORDS_MAX:
            problem(oid, f"label over {LABEL_WORDS_MAX} words: {o['label']}")
        if words(o["result"]) > RESULT_WORDS_MAX or sentences(o["result"]) > RESULT_SENTENCES_MAX:
            problem(oid, f"result too long: {o['result']}")
        if check_effects(oid, o["effects"]):
            effects[o["id"]] = o["effects"]

    safe = card["safe_option"]
    if safe not in effects:
        problem(cid, f"safe_option {safe} is not an option")
        return
    if has_downside(effects[safe]):
        problem(cid, "safe option has a downside")
    others = [upside(e) for k, e in effects.items() if k != safe]
    if others and upside(effects[safe]) >= max(others):
        problem(cid, "safe option should have less upside than the best other option")
    if all(not has_downside(e) for e in effects.values()) and len({upside(e) for e in effects.values()}) == 1:
        problem(cid, "options are all the same value, no real trade-off")


def check_set(doc):
    cards = doc.get("cards")
    if not isinstance(cards, list):
        problem("file", "cards must be a list")
        return
    if len(cards) != EXPECTED_COUNT:
        problem("file", f"expected {EXPECTED_COUNT} cards, found {len(cards)}")
    for key in ("placeholders", "contexts", "tones"):
        if key not in doc:
            problem("file", f"missing top-level {key}")
    for card in cards:
        check_card(card, doc)

    for field in ("id", "title"):
        seen = {}
        for card in cards:
            value = str(card.get(field, "")).strip().lower()
            if value in seen:
                problem(card.get("id"), f"duplicate {field} with {seen[value]}: {card.get(field)}")
            seen[value] = card.get("id")

    results = {}
    for card in cards:
        for o in card.get("options", []):
            text = str(o.get("result", "")).strip().lower()
            if text in results:
                problem(card["id"], f"result repeated from {results[text]}: {o.get('result')}")
            results[text] = card["id"]

    bodies = [(c.get("id"), str(c.get("body", "")).lower()) for c in cards]
    for (a_id, a), (b_id, b) in itertools.combinations(bodies, 2):
        matcher = difflib.SequenceMatcher(None, a, b)
        if matcher.real_quick_ratio() > SIMILAR_BODY_RATIO and matcher.quick_ratio() > SIMILAR_BODY_RATIO \
                and matcher.ratio() > SIMILAR_BODY_RATIO:
            problem(f"{a_id}/{b_id}", f"bodies too similar ({matcher.ratio():.2f})")


def summary(doc):
    cards = doc.get("cards", [])
    by_level, by_tone, by_role, by_path = {}, {}, {}, {}
    for c in cards:
        lv = "all" if len(c["level"]) == 3 else "+".join(c["level"])
        by_level[lv] = by_level.get(lv, 0) + 1
        by_tone[c.get("tone")] = by_tone.get(c.get("tone"), 0) + 1
        by_role[c["when"]["role"]] = by_role.get(c["when"]["role"], 0) + 1
        by_path[c["path"] or "none"] = by_path.get(c["path"] or "none", 0) + 1
    for name, counts in (("level", by_level), ("tone", by_tone), ("role", by_role), ("path", by_path)):
        print(f"{name}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))


def main():
    doc = json.loads(CARDS_PATH.read_text(encoding="utf-8"))
    check_set(doc)
    summary(doc)
    for p in problems:
        print(p)
    print(f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
