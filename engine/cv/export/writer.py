import json
import os
from pathlib import Path


def _scalar(value):
    return not isinstance(value, (dict, list, tuple))


def _encode(value, depth):
    if isinstance(value, dict) and value:
        pad = "\n" + " " * (depth + 1)
        body = ",".join(pad + json.dumps(str(k), ensure_ascii=False) + ": " + _encode(v, depth + 1) for k, v in value.items())
        return "{" + body + "\n" + " " * depth + "}"
    if isinstance(value, (list, tuple)) and value and not all(_scalar(v) for v in value):
        pad = "\n" + " " * (depth + 1)
        return "[" + ",".join(pad + _encode(v, depth + 1) for v in value) + "\n" + " " * depth + "]"
    return json.dumps(value, ensure_ascii=False, default=str)


def dumps(data):
    """Indented JSON, but a list of plain values stays on one line so compact rows (game logs) stay small."""
    return _encode(data, 0) + "\n"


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
