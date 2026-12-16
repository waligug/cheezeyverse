import os
import time

import requests

RETRY_STATUS = {429, 502, 503, 504, 520, 521, 522, 523, 524}
RETRY_WAITS = (2, 5, 10)
NEVER_REACHED = {429, 521, 522, 523, 525}


def _eq(match):
    return {k: f"eq.{v}" for k, v in (match or {}).items()}


def in_list(values):
    return "in.(" + ",".join(str(v) for v in values) + ")"


class HttpRest:
    """The few PostgREST verbs the gateway needs. db/tests/run_engine.py swaps in a Postgres-backed twin."""

    def __init__(self, url=None, key=None, session=None, timeout=30):
        self.url = (url or os.environ["CV_SUPABASE_URL"]).rstrip("/")
        service_key = key or os.environ["CV_SUPABASE_SERVICE_KEY"]
        self.http = session or requests.Session()
        self.timeout = timeout
        self.headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}", "Content-Type": "application/json"}

    def _send(self, method, path, params=None, body=None, prefer=None):
        headers = dict(self.headers, **({"Prefer": prefer} if prefer else {}))
        safe = method in ("GET", "PATCH", "DELETE") or bool((params or {}).get("on_conflict"))
        for wait in RETRY_WAITS + (None,):
            try:
                response = self.http.request(method, f"{self.url}/rest/v1/{path}", params=params, json=body,
                                             headers=headers, timeout=self.timeout)
            except requests.exceptions.ConnectTimeout:
                if wait is None:
                    raise
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
                if wait is None or not safe:
                    raise
            else:
                gateway = response.status_code in NEVER_REACHED  # 502 and 520 may come after the database ran it
                if wait is None or response.status_code not in RETRY_STATUS or not (safe or gateway):
                    break
            time.sleep(wait)
        if response.status_code >= 300:
            raise RuntimeError(f"supabase {method} {path} {response.status_code}: {response.text[:300]}")
        return response.json() if response.text else []

    def select(self, table, match=None, columns="*", order=None, limit=None, extra=None):
        params = {"select": columns, **_eq(match), **(extra or {})}
        if order:
            params["order"] = order
        if limit:
            params["limit"] = limit
        return self._send("GET", table, params)

    def insert(self, table, rows, conflict=None, ignore=False, returning=False):
        rows = rows if isinstance(rows, list) else [rows]
        if not rows:
            return []
        prefer = ["return=representation" if returning else "return=minimal"]
        params = {}
        if conflict:
            params["on_conflict"] = conflict
            prefer.append("resolution=ignore-duplicates" if ignore else "resolution=merge-duplicates")
        return self._send("POST", table, params, rows, ",".join(prefer))

    def patch(self, table, match, body, extra=None):
        return self._send("PATCH", table, {**_eq(match), **(extra or {})}, body, "return=representation")

    def delete(self, table, match):
        return self._send("DELETE", table, _eq(match), prefer="return=minimal")

    def rpc(self, name, args):
        result = self._send("POST", f"rpc/{name}", body=args)
        return None if result == [] else result
