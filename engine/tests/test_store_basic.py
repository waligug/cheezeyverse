import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.season import points
from cv.season import journal as jr
from cv.store import JsonStore, SupabaseStore


class FakeResponse:
    def __init__(self, rows, status=200):
        self.rows, self.status_code = rows, status
        self.text = "x" if rows is not None else ""

    def json(self):
        return self.rows


class FakeSession:
    def __init__(self):
        self.rows, self.calls = {}, []

    def request(self, method, url, params=None, json=None, headers=None, timeout=None):
        self.calls.append((method, url, params, json, headers))
        table = url.rsplit("/", 1)[1]
        store = self.rows.setdefault(table, {})
        if method == "GET":
            key = (params or {}).get("key", "")
            if key.startswith("eq."):
                row = store.get(key[3:])
                return FakeResponse([row] if row else [])
            return FakeResponse(sorted(store.values(), key=lambda r: r["key"]))
        if method == "POST":
            ignore = "ignore-duplicates" in headers["Prefer"]
            if json["key"] in store and ignore:
                return FakeResponse([])
            store[json["key"]] = dict(json)
            return FakeResponse([json] if "representation" in headers["Prefer"] else None)
        if method == "DELETE":
            store.pop(params["key"][3:], None)
            return FakeResponse(None)


def exercise(store):
    assert store.get("state", "a") is None
    store.put("state", "a", {"n": 1})
    store.put("state", "a", {"n": 2})
    assert store.get("state", "a") == {"n": 2}
    assert store.insert_new("journal", "s1:p1:sim_pay", {"amount": 10}) is True
    assert store.insert_new("journal", "s1:p1:sim_pay", {"amount": 10}) is False
    assert [r["key"] for r in store.list("journal")] == ["s1:p1:sim_pay"]
    store.delete("state", "a")
    assert store.get("state", "a") is None


def test_json_store():
    with tempfile.TemporaryDirectory() as root:
        exercise(JsonStore(root))


def test_supabase_store_shape():
    session = FakeSession()
    store = SupabaseStore(url="https://x.supabase.co/", key="svc", session=session)
    exercise(store)
    method, url, params, body, headers = session.calls[0]
    assert url == "https://x.supabase.co/rest/v1/cv2_engine_state"
    assert headers["apikey"] == "svc" and headers["Authorization"] == "Bearer svc"


def test_ledger_flush_idempotent_across_stores():
    with tempfile.TemporaryDirectory() as root:
        store = JsonStore(root)
        uni = {"players": {"p1": {"id": "p1"}}}
        entries = points.sim_pay("s1", "p1", points.summarize([{"pts": 5}]))
        points.post(uni, entries)
        for _ in range(2):
            for entry in uni["ledger"].values():
                store.insert_new("journal", entry["key"], entry)
        assert len(store.list("journal")) == 1
        holder = {}
        jr.run_step(holder, "r", "a", {}, lambda w: {"x": 1}, lambda h: store.put("state", "uni", h))
        assert store.get("state", "uni")["journal"]["r"]["a"]["status"] == "done"
        assert jr.mirror_rows(holder["journal"], "r")[0]["key"] == "r:a"


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
