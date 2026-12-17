import difflib
import itertools
import json
import re
import sys
from pathlib import Path

CARDS_PATH = Path(__file__).with_name("choice_cards.json")
EXPECTED_COUNT = 200
LEVELS = {"prep", "college", "pro"}
PATHS = {"shooter", "slasher", "playmaker", "big", "stopper"}
RATINGS = {"InsideScoring", "JumpShot", "FtShot", "3pShot", "Handling", "Passing", "Quickness",
           "PostDefense", "PerimeterDefense", "Stealing", "Blocking", "OReb", "DReb", "Jumping",
           "Strength", "Stamina"}
TENDENCIES = {"3pUsage", "Fouling"}
SLIDERS = {"threes", "attack_rim", "post_up", "pass_first", "crash_boards", "gamble_defense", "physical"}
CARD_KEYS = {"id", "level", "path", "when", "title", "body", "options", "safe_option"}
OPTIONAL_CARD_KEYS = {"tone"}
WHEN_KEYS = {"moment"}
OPTION_KEYS = {"id", "label", "result", "lesson", "effects"}
EFFECT_KEYS = {"points", "ratings", "tendencies", "sliders", "morale", "team_move", "fans", "trust"}
BANNED = [r"\bjourney", r"\bdiv(e|es|ed|ing)\b", r"\btestament", r"\belevat", r"\bunleash",
          r"\bembrac", r"\bnavigat", r"\brealm", r"\btapestr", r"it'?s not just",
          r"little did you know", "—", "–", "!"]
POINTS_RANGE = (0, 15)
MORALE_RANGE = (-3, 3)
FANS_RANGE = (-60, 250)
TRUST_RANGE = (-3, 3)
TRUST_SHARE = (0.15, 0.4)
RATING_STEP_MAX = 3
RATING_GAIN_MAX = 3
TENDENCY_STEP_MAX = 5
SLIDER_STEP_MAX = 1
TITLE_WORDS = (2, 5)
BODY_SENTENCES = (1, 3)
LABEL_WORDS_MAX = 8
RESULT_WORDS_MAX = 18
RESULT_SENTENCES_MAX = 2
LESSON_CHARS_MAX = 110
LESSON_OPENER_SHARE_MAX = 0.10
SIMILAR_BODY_RATIO = 0.6

# The site shows each option's result and lesson next to the player's real box scores, so the
# text may only claim what the effects really do. What the engine does with each effect:
#   points      skill-tree currency
#   ratings     permanent rating change, used by the game sim
#   tendencies  3pUsage (how often he looks for threes) and Fouling, used by the game sim
#   sliders     nudge to his play-style setting, used by the game sim
#   morale      mood: scales how much weekly training sticks, drifts back toward normal
#   fans        a fan count on his page, no gameplay effect yet
#   trust       coach's trust, which scales his playing time in the game sim
#   team_move   does nothing, so it must stay false
# There is no chemistry, trade, transfer or contract effect. A card is dealt because of one moment
# (when.moment): something the player really did last sim. Its text may quote that moment's facts
# through placeholders and may not state any other box-score fact.

# How many cards each moment needs. Every moment must also cover each level at least twice.
QUOTA = {
    "bench": 8, "deep_bench": 8, "dnp": 7,
    "starter": 6, "sixth_man": 4, "rotation": 6, "minutes_up": 5, "minutes_down": 5,
    "after_win": 6, "after_loss": 6, "big_game": 5, "rough_game": 5, "scoreless": 5,
    "hot_hand": 5, "cold_hand": 5, "from_deep": 4, "bricks": 4, "free_throw_woes": 3, "turnovers": 4,
    "foul_trouble": 4, "boards": 4, "dimes": 4, "stocks": 4, "career_high": 3, "double_double": 3, "player_of_game": 3,
    "debut": 3, "first_start": 3, "spot_start": 3, "game_winner": 3, "player_of_week": 3, "milestone": 3, "injured": 3,
    "preseason": 3, "playoffs": 3,
    "quest_hit": 5, "quest_miss": 5, "no_show": 4, "rating_up": 5, "new_move": 4,
    "brand_deal": 3, "fans_milestone": 3, "mood_high": 3, "mood_low": 3, "points_banked": 3, "offseason": 3, "mop_up": 6,
}
LEVEL_COVER = 2
# Moments where the text may talk about minutes, the bench or starting, because that is the fact.
MINUTES_MOMENTS = {"dnp", "mop_up", "minutes_up", "minutes_down", "first_start", "spot_start", "debut", "starter",
                   "sixth_man", "rotation", "bench", "deep_bench"}
RESULT_MOMENTS = {"after_win", "after_loss", "game_winner"}

# A lesson that names a skill must sit on a card whose effects touch that skill.
SKILL_WORDS = [
    (r"\bjump ?shot|\bjumpers?\b|\bmid ?range\b|\bpull ?ups?\b", {"JumpShot"}),
    (r"\bthrees?\b|\bthree point", {"3pShot", "3pUsage", "threes"}),
    (r"\bfree throws?\b", {"FtShot"}),
    (r"\bhandles?\b|\bhandling\b|\bdribbl", {"Handling"}),
    (r"\bpass(ing|es|er)?\b", {"Passing", "pass_first"}),
    (r"\bquick(ness|er)?\b|\bspeed\b|\bfaster\b", {"Quickness"}),
    (r"\bdefen[cs]e\b|\bdefensive\b", {"PostDefense", "PerimeterDefense", "Stealing", "Blocking",
                                         "DReb", "gamble_defense"}),
    (r"\bsteals?\b|\bstealing\b", {"Stealing", "gamble_defense"}),
    (r"\bblocks?\b|\bblocking\b", {"Blocking"}),
    (r"\brebound|\bboards\b|\bbox(ing)? out", {"OReb", "DReb", "crash_boards"}),
    (r"\bstrength\b|\bstronger\b|\bphysical\b", {"Strength", "physical"}),
    (r"\bstamina\b", {"Stamina"}),
    (r"\bjumping\b", {"Jumping"}),
    (r"\binside\b|\bthe rim\b|\bpaint\b", {"InsideScoring", "attack_rim", "post_up"}),
    (r"\bpost\b|\bposting up\b|\bpost up\b", {"post_up", "PostDefense", "InsideScoring"}),
    (r"\bshoot|\bshots?\b", {"JumpShot", "3pShot", "FtShot", "InsideScoring", "3pUsage", "threes"}),
    (r"\bfoul", {"Fouling"}),
]

# Mechanics that do not exist. Checked in bodies, labels, results and lessons.
NO_SUCH_MECHANIC = [
    r"\btrad(e|es|ed|ing)\b", r"\btransfer", r"\bportal\b",
    r"\bchemistry\b", r"\breputation\b", r"\bunlock", r"\beligib", r"\bcontract\b",
]
# Trust and minutes are real, but only a trust effect moves them. A result or lesson may talk about them only
# when its own option changes trust. A body may, when the moment itself is about minutes.
TRUST_TALK = [
    r"\bcoach(es|'s)?\b[^.]{0,25}\b(notic|remember|won't forget|never forget|trust)", r"\btrust",
    r"\b(get|gets|got|earn|earns|more|lose|loses|heavy|limited) minutes\b", r"\bplaying time\b",
    r"\bstarting (spot|role|job|lineup|five)\b", r"\bdepth chart\b",
]
MINUTES_TALK = [r"\bstarter\b", r"\bbenched\b", r"\brotation\b", r"\b(your|his|play(s|ing)?) minutes\b"]
INJURY_TALK = [r"\binjur"]

# Results must not invent box-score facts the player's real games may contradict.
BOX_SCORE = [
    r"\b\d+ (of|for) \d+\b",
    r"\b(scored?|scores|drop(s|ped)?|hit|hits|made|make|makes|sink|sinks|bury|buries|drains?|swish(es)?)"
    r" (\d+|your first|his first|a three|three|four|five|six|both|everything)\b",
    r"\byou score\b",
    r"\b\d+ (points|rebounds|assists|boards|threes|steals|blocks|turnovers|fouls)\b",
    r"\b(two|three|four|\d+) (quick )?fouls\b",
    r"\bfirst shot (drops|falls|goes in)\b",
    r"\bwin the\b", r"\byou win\b", r"\byou (lose|lost) (the|by|it|that one)\b", r"\bwin by\b", r"\blose the (game|next)\b",
    r"\bmiss(es|ed)? (both|everything|the first|your first|\d+)\b",
    r"\bswish\b", r"\btech(nical)?s?\b", r"\bhold(s)? him to\b", r"\b\d+ to \d+ run\b",
    r"\boff the bench\b", r"\b(you|he) (bury|buries|drain|drains|sink|sinks) it\b",
    r"\bto the line \d+ times\b", r"\bmakes? about half\b",
]

# Bodies, labels and results are checked against BOX_SCORE. Text that matches a pattern on
# purpose is listed here as (where, pattern, reason), where is "cc_015.body", "cc_001.b.label"
# or "cc_001.b" for a result. Scores from games outside the sim don't match the patterns
# anyway, e.g. cc_032.a "He beats you 11 to 9" is a pickup game at the park.
BOX_SCORE_EXCEPTIONS = [
    ("cc_015.body", r"\b(scored?|scores|drop(s|ped)?|hit|hits|made|make|makes|sink|sinks|bury|buries|drains?|swish(es)?)"
     r" (\d+|your first|his first|a three|three|four|five|six|both|everything)\b",
     "a teammate's bet about tonight, not a claim about what happened"),
]

problems = []


def problem(card_id, msg):
    problems.append(f"{card_id}: {msg}")


def sentences(text):
    return len([s for s in re.split(r"(?<=[.?])\s+", text.strip()) if s])


def words(text):
    return len(text.split())


def upside(e):
    gains = sum(v for v in e["ratings"].values() if v > 0)
    return max(e["points"], 0) + 2 * gains + max(e["morale"], 0) + 2 * max(e["trust"], 0)


def has_downside(e):
    return (e["points"] < 0 or e["morale"] < 0 or e["team_move"] or e["trust"] < 0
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
    if type(e["fans"]) is not int or not FANS_RANGE[0] <= e["fans"] <= FANS_RANGE[1]:
        problem(cid, f"fans must be an int from {FANS_RANGE[0]} to {FANS_RANGE[1]}: {e['fans']}")
    if type(e["trust"]) is not int or not TRUST_RANGE[0] <= e["trust"] <= TRUST_RANGE[1]:
        problem(cid, f"trust must be an int from {TRUST_RANGE[0]} to {TRUST_RANGE[1]}: {e['trust']}")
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


def effect_keys(e):
    return set(e["ratings"]) | set(e["tendencies"]) | set(e["sliders"])


def effect_values(e):
    values = {abs(e["points"]), abs(e["morale"]), abs(e["fans"]), abs(e["trust"])}
    for group in ("ratings", "tendencies", "sliders"):
        values |= {abs(v) for v in e[group].values()}
    return values


def box_score_exempt(oid, pattern):
    return any(x_oid == oid and x_pattern == pattern for x_oid, x_pattern, _ in BOX_SCORE_EXCEPTIONS)


def check_story(where, field, text, moment=None, trust=False):
    """Bodies, labels and results must not claim missing mechanics or invent box-score facts. `moment` is set for a
    body, which may state what its moment makes true. `trust` says this option really changes trust."""
    low = re.sub(r"\{[a-z_]+\}", "", text.lower())
    banned = list(NO_SUCH_MECHANIC)
    if not trust:
        banned += TRUST_TALK
    if not trust and moment not in MINUTES_MOMENTS:
        banned += MINUTES_TALK
    if moment != "injured":
        banned += INJURY_TALK
    for pattern in banned:
        if re.search(pattern, low):
            problem(where, f"{field} claims something its effects or moment don't back /{pattern}/: {text}")
    for pattern in BOX_SCORE:
        if moment in RESULT_MOMENTS and re.search(r"win|lose|lost", pattern):
            continue
        if re.search(pattern, low) and not box_score_exempt(where, pattern):
            problem(where, f"{field} invents a box-score fact /{pattern}/: {text}")


def check_truth(cid, options, effects):
    """Lessons and results may only claim what the effects on this card really do."""
    card_keys = set().union(*(effect_keys(e) for e in effects.values())) if effects else set()
    card_values = set().union(*(effect_values(e) for e in effects.values())) if effects else set()
    card_has_mood = any(e["morale"] for e in effects.values())
    card_has_fans = any(e["fans"] for e in effects.values())
    for o in options:
        oid = f"{cid}.{o['id']}"
        e = effects[o["id"]]
        if e["team_move"] is not False:
            problem(oid, "team_move must be false, it does nothing in the engine")
        lesson, result = o["lesson"], o["result"]
        low = lesson.lower()
        for number in re.findall(r"\d+", lesson):
            if int(number) not in card_values:
                problem(oid, f"lesson number {number} is not an effect value on this card: {lesson}")
        for pattern, keys in SKILL_WORDS:
            if re.search(pattern, low) and not keys & card_keys:
                problem(oid, f"lesson names a skill /{pattern}/ no effect on this card touches: {lesson}")
        if re.search(r"\bmood\b", low) and not card_has_mood:
            problem(oid, f"lesson mentions mood but no option on this card changes it: {lesson}")
        if re.search(r"\bfans?\b", low) and not card_has_fans:
            problem(oid, f"lesson mentions fans but no option on this card changes them: {lesson}")
        card_has_trust = any(x["trust"] for x in effects.values())
        for pattern in NO_SUCH_MECHANIC + ([] if card_has_trust else TRUST_TALK + MINUTES_TALK) + INJURY_TALK:
            if re.search(pattern, low):
                problem(oid, f"lesson claims something no effect on this card backs /{pattern}/: {lesson}")
        check_story(oid, "result", result, trust=bool(e["trust"]))
        check_story(f"{oid}.label", "label", o["label"], trust=card_has_trust)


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
    if not isinstance(when, dict) or set(when) != WHEN_KEYS or when["moment"] not in doc.get("moments", {}):
        problem(cid, f"when must be one known moment: {when}")
        return
    moment = when["moment"]
    facts = ["{" + f + "}" for f in doc["moments"][moment]["facts"]]
    placeholders = set(doc.get("placeholders", {})) | set(facts)
    if facts and not any(f in card["body"] for f in facts):
        problem(cid, f"body must quote at least one fact of its moment {moment}: {', '.join(facts)}")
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
        if not isinstance(o["lesson"], str):
            problem(oid, "lesson must be a string")
        elif o["lesson"]:
            check_text(oid, "lesson", o["lesson"], placeholders)
            if len(o["lesson"]) > LESSON_CHARS_MAX:
                problem(oid, f"lesson over {LESSON_CHARS_MAX} chars: {o['lesson']}")
        if words(o["label"]) > LABEL_WORDS_MAX:
            problem(oid, f"label over {LABEL_WORDS_MAX} words: {o['label']}")
        if words(o["result"]) > RESULT_WORDS_MAX or sentences(o["result"]) > RESULT_SENTENCES_MAX:
            problem(oid, f"result too long: {o['result']}")
        if check_effects(oid, o["effects"]):
            effects[o["id"]] = o["effects"]

    check_story(f"{cid}.body", "body", card["body"], moment=moment)
    check_truth(cid, [o for o in options if set(o) == OPTION_KEYS and o["id"] in effects], effects)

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


def check_set(doc, shard=False):
    cards = doc.get("cards")
    if not isinstance(cards, list):
        problem("file", "cards must be a list")
        return
    if not shard and len(cards) != EXPECTED_COUNT:
        problem("file", f"expected {EXPECTED_COUNT} cards, found {len(cards)}")
    for key in ("placeholders", "moments", "tones"):
        if key not in doc:
            problem("file", f"missing top-level {key}")
    if set(doc.get("moments", {})) != set(QUOTA) or sum(QUOTA.values()) != EXPECTED_COUNT:
        problem("file", "QUOTA and the moments list must name the same moments and add up to the card count")
    for card in cards:
        check_card(card, doc)
    check_spread(cards, shard)

    for field in ("id", "title"):
        seen = {}
        for card in cards:
            value = str(card.get(field, "")).strip().lower()
            if value in seen:
                problem(card.get("id"), f"duplicate {field} with {seen[value]}: {card.get(field)}")
            seen[value] = card.get("id")

    for field in ("result", "lesson"):
        seen = {}
        for card in cards:
            for o in card.get("options", []):
                text = str(o.get(field, "")).strip().lower()
                if field == "lesson" and not text:
                    continue
                if text in seen:
                    problem(card["id"], f"{field} repeated from {seen[text]}: {o.get(field)}")
                seen[text] = card["id"]

    lessons = [str(o.get("lesson", "")) for card in cards for o in card.get("options", []) if str(o.get("lesson", "")).strip()]
    openers = {}
    for text in lessons:
        opener = " ".join(re.findall(r"[a-z']+", text.lower())[:2])
        openers[opener] = openers.get(opener, 0) + 1
    for opener, count in sorted(openers.items()):
        if lessons and count / len(lessons) > LESSON_OPENER_SHARE_MAX:
            problem("file", f"{count} of {len(lessons)} lessons start with '{opener}', vary them more")

    bodies = [(c.get("id"), str(c.get("body", "")).lower()) for c in cards]
    for (a_id, a), (b_id, b) in itertools.combinations(bodies, 2):
        matcher = difflib.SequenceMatcher(None, a, b)
        if matcher.real_quick_ratio() > SIMILAR_BODY_RATIO and matcher.quick_ratio() > SIMILAR_BODY_RATIO \
                and matcher.ratio() > SIMILAR_BODY_RATIO:
            problem(f"{a_id}/{b_id}", f"bodies too similar ({matcher.ratio():.2f})")


def check_spread(cards, shard):
    """Every moment gets its share of cards and can always find one for a player at any level."""
    by_moment = {}
    for card in cards:
        by_moment.setdefault((card.get("when") or {}).get("moment"), []).append(card)
    for moment, want in QUOTA.items():
        mine = by_moment.get(moment, [])
        if shard and not mine:
            continue
        if len(mine) != want:
            problem("file", f"moment {moment} needs {want} cards, has {len(mine)}")
        for level in sorted(LEVELS):
            open_cards = [c for c in mine if level in c.get("level", []) and c.get("path") is None]
            if len(open_cards) < min(LEVEL_COVER, want):
                problem("file", f"moment {moment} needs {LEVEL_COVER} cards with no path for {level}, has {len(open_cards)}")
    with_trust = [c for c in cards if any(o.get("effects", {}).get("trust") for o in c.get("options", []))]
    share = len(with_trust) / max(1, len(cards))
    if not TRUST_SHARE[0] <= share <= TRUST_SHARE[1]:
        problem("file", f"{len(with_trust)} of {len(cards)} cards change trust, keep it between "
                        f"{TRUST_SHARE[0]:.0%} and {TRUST_SHARE[1]:.0%}")


def summary(doc):
    cards = doc.get("cards", [])
    by_level, by_tone, by_moment, by_path = {}, {}, {}, {}
    for c in cards:
        lv = "all" if len(c["level"]) == 3 else "+".join(c["level"])
        by_level[lv] = by_level.get(lv, 0) + 1
        by_tone[c.get("tone")] = by_tone.get(c.get("tone"), 0) + 1
        moment = (c.get("when") or {}).get("moment")
        by_moment[moment] = by_moment.get(moment, 0) + 1
        by_path[c["path"] or "none"] = by_path.get(c["path"] or "none", 0) + 1
    for name, counts in (("level", by_level), ("tone", by_tone), ("moment", by_moment), ("path", by_path)):
        print(f"{name}: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: str(kv[0]))))


def main(argv):
    """`choice_cards_check.py` checks the real file. `choice_cards_check.py shard.json` checks a part of it
    (a file with just {"cards": [...]}) against the real file's moments, placeholders and tones."""
    doc = json.loads(CARDS_PATH.read_text(encoding="utf-8"))
    shard = len(argv) > 1
    if shard:
        doc = dict(doc, cards=json.loads(Path(argv[1]).read_text(encoding="utf-8"))["cards"])
    check_set(doc, shard)
    summary(doc)
    for p in problems:
        print(p)
    print(f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
