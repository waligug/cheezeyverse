import os

import requests

from .base import TABLES


class SupabaseStore:
    def __init__(self, url=None, key=None, tables=None, session=None, timeout=30):
        self.url = (url or os.environ["CV_SUPABASE_URL"]).rstrip("/")
        service_key = key or os.environ["CV_SUPABASE_SERVICE_KEY"]
        self.tables = dict(TABLES, **(tables or {}))
        self.timeout = timeout
        self.http = session or requests.Session()
        self.headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}",
                        "Content-Type": "application/json"}

    def _endpoint(self, kind):
        return f"{self.url}/rest/v1/{self.tables[kind]}"

    def _send(self, method, kind, params=None, body=None, prefer=None):
        headers = dict(self.headers, **({"Prefer": prefer} if prefer else {}))
        response = self.http.request(method, self._endpoint(kind), params=params, json=body,
                                     headers=headers, timeout=self.timeout)
        if response.status_code >= 300:
            raise RuntimeError(f"supabase {method} {self.tables[kind]} {response.status_code}: {response.text[:200]}")
        return response.json() if response.text else []

    def get(self, kind, key):
        rows = self._send("GET", kind, {"key": f"eq.{key}", "select": "data"})
        return rows[0]["data"] if rows else None

    def put(self, kind, key, data):
        self._send("POST", kind, {"on_conflict": "key"}, {"key": key, "data": data},
                   "resolution=merge-duplicates,return=minimal")

    def insert_new(self, kind, key, data):
        rows = self._send("POST", kind, {"on_conflict": "key"}, {"key": key, "data": data},
                          "resolution=ignore-duplicates,return=representation")
        return bool(rows)

    def list(self, kind, prefix=""):
        params = {"select": "key,data", "order": "key.asc"}
        if prefix:
            params["key"] = f"like.{prefix}*"
        return self._send("GET", kind, params)

    def delete(self, kind, key):
        self._send("DELETE", kind, {"key": f"eq.{key}"}, prefer="return=minimal")
