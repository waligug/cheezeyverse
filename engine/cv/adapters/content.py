import json

from ..config import REPO
from ..season import tree as tree_mod
from ..season import training


def _json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_templates(repo=REPO):
    folder = repo / "content" / "templates"
    return {path.stem: _json(path) for path in sorted(folder.glob("*.json"))} if folder.exists() else {}


def load_content(repo=REPO):
    game, content = repo / "game", repo / "content"
    raw_tree = _json(game / "tree.json")
    return {
        "challenges": {c["id"]: c for c in _json(content / "challenges.json")},
        "quest_templates": _json(content / "challenge_templates.json") if (content / "challenge_templates.json").exists() else [],
        "cards": {c["id"]: c for c in _json(content / "choice_cards.json")["cards"]},
        "tree": tree_mod.index_tree(raw_tree),
        "raw_tree": raw_tree,
        "training": training.load_training(_json(game / "training.json")),
        "sliders": training.load_sliders(_json(game / "sliders.json")),
        "templates": load_templates(repo),
        "height_per_inch": _json(game / "creator.json").get("height_per_inch", {}) if (game / "creator.json").exists() else {},
        "college_pitches": _json(content / "college_pitches.json") if (content / "college_pitches.json").exists() else {},
        "summer": _json(content / "summer.json") if (content / "summer.json").exists() else None,
    }
