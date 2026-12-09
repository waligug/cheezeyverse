import json
import os
import tempfile
from pathlib import Path
from urllib.parse import quote, unquote


class JsonStore:
    def __init__(self, root):
        self.root = Path(root)

    def _path(self, kind, key):
        return self.root / kind / (quote(key, safe="") + ".json")

    def get(self, kind, key):
        try:
            return json.loads(self._path(kind, key).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None

    def put(self, kind, key, data):
        path = self._path(kind, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)

    def insert_new(self, kind, key, data):
        if self._path(kind, key).exists():
            return False
        self.put(kind, key, data)
        return True

    def list(self, kind, prefix=""):
        folder = self.root / kind
        if not folder.exists():
            return []
        rows = []
        for path in sorted(folder.glob("*.json")):
            key = unquote(path.stem)
            if key.startswith(prefix):
                rows.append({"key": key, "data": json.loads(path.read_text(encoding="utf-8"))})
        return rows

    def delete(self, kind, key):
        try:
            self._path(kind, key).unlink()
        except FileNotFoundError:
            pass
