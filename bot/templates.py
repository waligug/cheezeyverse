from __future__ import annotations

import json
import random
import re
from pathlib import Path

from .store import Store

KEEP_RECENT = 10
SLOT = re.compile(r"\{(\w+)\}")

BUILTIN = {
    "recap": {
        "default": ["Sim {day} is in the books. {headline}", "Another day, another sim. {headline}"],
        "headline": ["{headline}"],
    },
    "draft_pick": {
        "default": ["Pick {pick}: {team} take {name}.", "With pick {pick}, {team} select {name}."],
        "first_overall": ["With the first pick, {team} select {name}."],
    },
    "signing": {
        "default": ["{name} signs with {school}.", "{name} is headed to {school}."],
        "top_recruit": ["{name} signs with {school}. The biggest fish in the class."],
    },
    "milestone": {
        "default": ["{name} just did something worth a post. {text}"],
        "career_high": ["{name} set a career high: {value} {stat}."],
        "record": ["{name} now holds a record: {value} {stat}."],
        "career_total": ["{name} has {value} {stat}."],
        "award": ["{name} wins {award}."],
        "hall_of_fame": ["{name} is going into the Hall of Fame."],
    },
    "ping": {
        "default": ["{name}, check the site."],
        "card_waiting": ["{name}, a choice card is waiting for you."],
        "challenge_done": ["{name}, your challenge is done."],
        "trait_earned": ["{name}, you earned a trait."],
        "drafted": ["{name}, you got drafted."],
        "signed": ["{name}, you signed."],
        "award": ["{name}, you won {award}."],
        "career_high": ["{name}, new career high."],
        "highlight": ["{name}, you made the highlight reel."],
        "move_request": ["{name}, your ask is in. Nothing moves until the offseason."],
        "transfer_offers": ["{name}, teams want you. Go pick one before the offseason sim."],
        "moved": ["{name}, you have a new team. Go earn those minutes."],
        "move_denied": ["{name}, no move this time. You stay put."],
    },
    "news": {"default": ["{headline}"]},
    "new_player": {
        "linked": ["{mention} just made **{name}**. Shades of {comps}."],
        "unlinked": ["New player: **{name}**. Shades of {comps}."],
        "linked_plain": ["{mention} just made **{name}**."],
        "default": ["New player: **{name}**."],
    },
    "highlight": {
        "default": ["{text}"],
        "clutch": ["{name} made {play}. {team} beat {opp} {score}."],
        "triple_double": ["Triple-double for {name}: {pts}, {reb} and {ast} against {opp}."],
        "big_night": ["{name} scored {pts} against {opp}."],
        "all_star": ["{name} won the {contest}."],
        "marathon": ["{team} beat {opp} {score} after {overtimes} overtimes."],
    },
}


class _Missing(dict):
    def __missing__(self, key):
        return ""


class TemplateBook:
    def __init__(self, directory: str | Path, store: Store, rng: random.Random | None = None):
        self.directory = Path(directory)
        self.store = store
        self.rng = rng or random.Random()
        self._cache: dict[str, dict] = {}

    def _pools(self, file: str) -> dict[str, list[str]]:
        if file not in self._cache:
            pools: dict[str, list[str]] = {}
            path = self.directory / f"{file}.json"
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                raw = {}
            if isinstance(raw, dict):
                for sub, items in (raw.get("situations") or {}).items():
                    if isinstance(items, dict):
                        items = items.get("headlines")
                    if isinstance(items, list):
                        pools[sub] = [v for v in items if isinstance(v, str)]
                for key, value in raw.items():
                    if key in ("situations", "placeholders"):
                        continue
                    if isinstance(value, list):
                        pools[key] = [v for v in value if isinstance(v, str)]
                    elif isinstance(value, dict):
                        for sub, items in value.items():
                            if isinstance(items, list):
                                pools[sub] = [v for v in items if isinstance(v, str)]
            self._cache[file] = pools
        return self._cache[file]

    def _candidates(self, file: str, situation: str) -> list[list[str]]:
        loaded = self._pools(file)
        builtin = BUILTIN.get(file, {})
        return [
            loaded.get(situation) or [],
            builtin.get(situation) or [],
            loaded.get("default") or [],
            builtin.get("default") or ["{name}"],
        ]

    def pick(self, file: str, situation: str, **fields) -> str:
        have = {k for k, v in fields.items() if v not in (None, "")}
        key = f"{file}/{situation}"
        recent = self.store.section("recent_templates").setdefault(key, [])
        for pool in self._candidates(file, situation):
            usable = [t for t in pool if set(SLOT.findall(t)) <= have]
            fresh = [t for t in usable if t not in recent]
            choice_from = fresh or [t for t in usable if t != (recent[-1] if recent else None)] or usable
            if choice_from:
                text = self.rng.choice(choice_from)
                recent.append(text)
                del recent[:-KEEP_RECENT]
                return text.format_map(_Missing({k: v for k, v in fields.items() if v is not None}))
        return str(fields.get("name") or "")
