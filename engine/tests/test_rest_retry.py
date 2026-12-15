import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cv.store import rest  # noqa: E402

rest.RETRY_WAITS = (0, 0, 0)


class Resp:
    def __init__(self, code, text="[]"):
        self.status_code, self.text = code, text

    def json(self):
        return []


class Flaky:
    def __init__(self, plan):
        self.plan, self.calls = list(plan), 0

    def request(self, *a, **k):
        self.calls += 1
        step = self.plan.pop(0)
        if isinstance(step, Exception):
            raise step
        return Resp(step)


def client(plan):
    return rest.HttpRest("http://x", "k", session=Flaky(plan))


def test_get_retries_ssl_and_522():
    c = client([requests.exceptions.SSLError("eof"), 522, 200])
    assert c.select("t") == [] and c.http.calls == 3


def test_plain_insert_not_resent_after_dropped_connection():
    c = client([requests.exceptions.ConnectionError("reset"), 200])
    try:
        c.insert("ledger", [{"a": 1}])
        raise AssertionError("should not retry")
    except requests.exceptions.ConnectionError:
        assert c.http.calls == 1


def test_upsert_retries():
    c = client([503, 200])
    c.insert("t", [{"a": 1}], conflict="a")
    assert c.http.calls == 2


def test_gives_up():
    c = client([522, 522, 522, 522])
    try:
        c.select("t")
        raise AssertionError("should fail")
    except RuntimeError as err:
        assert "522" in str(err) and c.http.calls == 4


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("rest retry tests ok")
