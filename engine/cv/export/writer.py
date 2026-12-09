import json
import os
from pathlib import Path


def dumps(data):
    return json.dumps(data, indent=1, ensure_ascii=False, default=str, sort_keys=False) + "\n"


def write_json(path, data):
    """Atomic write; skips the write when the bytes would not change so file times only move on real news."""
    path = Path(path)
    text = dumps(data)
    if path.exists() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)
    return True


def read_json(path, default=None):
    path = Path(path)
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return default
