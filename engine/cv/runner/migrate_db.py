"""Database client backends (psycopg, psql, throwaway local PGlite) for run.py migrate."""
from __future__ import annotations

import json
import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

from .migrate_sql import (
    ADVISORY_LOCK_KEY,
    CREATE_TABLE_SQL,
    SAFE_CHILD_ENV_KEYS,
    TX_START_SQL,
    TX_VERIFY_SQL,
    MigrateError,
    _parse_url,
    _sql_lit,
    psql_env_for_url,
    redact_secrets,
)

class PsycopgClient:
    driver = "psycopg"

    def __init__(self, url: str):
        import psycopg
        _parse_url(url, strict=True)
        self._psycopg = psycopg
        self._url = url
        self._lock_conn = None

    def _connect(self):
        try:
            return self._psycopg.connect(self._url, autocommit=False, connect_timeout=15)
        except Exception as exc:
            raise MigrateError(redact_secrets(str(exc), self._url)) from None

    @contextmanager
    def advisory_lock(self):
        conn = self._connect()
        try:
            with conn.cursor() as cur:
                cur.execute("select pg_try_advisory_lock(%s)", [ADVISORY_LOCK_KEY])
                got = cur.fetchone()[0]
            conn.commit()
            if not got:
                raise MigrateError("another migration holds the database advisory lock")
            self._lock_conn = conn
            yield
        except MigrateError:
            raise
        except Exception as exc:
            raise MigrateError(redact_secrets(str(exc), self._url)) from None
        finally:
            self._lock_conn = None
            try:
                with conn.cursor() as cur:
                    cur.execute("select pg_advisory_unlock(%s)", [ADVISORY_LOCK_KEY])
                conn.commit()
            except Exception:
                pass
            conn.close()

    def query(self, sql: str, params: tuple | list = ()) -> list[dict]:
        conn = self._lock_conn or self._connect()
        close = self._lock_conn is None
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                cols = [d.name for d in (cur.description or [])]
                rows = cur.fetchall() if cols else []
            conn.commit()
            return [dict(zip(cols, r)) for r in rows]
        except Exception as exc:
            conn.rollback()
            raise MigrateError(redact_secrets(str(exc), self._url)) from None
        finally:
            if close:
                conn.close()

    def execute(self, sql: str, params: tuple | list = ()) -> None:
        conn = self._lock_conn or self._connect()
        close = self._lock_conn is None
        try:
            with conn.cursor() as cur:
                cur.execute(sql, params)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise MigrateError(redact_secrets(str(exc), self._url)) from None
        finally:
            if close:
                conn.close()

    def run_in_tx(self, file_sql: str, record_sql: str, ensure_ledger: bool = False) -> None:
        conn = self._lock_conn or self._connect()
        close = self._lock_conn is None
        try:
            with conn.cursor() as cur:
                cur.execute("set local lock_timeout = '5s'")
                cur.execute(TX_START_SQL)
                if ensure_ledger:
                    cur.execute(CREATE_TABLE_SQL)
                cur.execute(file_sql)
                cur.execute(TX_VERIFY_SQL)
                if record_sql:
                    cur.execute(record_sql)
            conn.commit()
        except Exception as exc:
            conn.rollback()
            raise MigrateError(redact_secrets(str(exc), self._url)) from None
        finally:
            if close:
                conn.close()


class PsqlClient:
    driver = "psql"

    def __init__(self, url: str, psql_bin: str = "psql", runner=subprocess.run):
        _parse_url(url, strict=True)
        self._url = url
        self._psql = psql_bin
        self._runner = runner

    @contextmanager
    def advisory_lock(self):
        yield

    def _run(self, sql: str, extra_args: tuple[str, ...] = ()) -> str:
        cmd = [self._psql, "-w", "-X", "-q", "-v", "ON_ERROR_STOP=1", "--no-psqlrc", *extra_args]
        env = psql_env_for_url(self._url)
        try:
            res = self._runner(cmd, input=sql, capture_output=True, text=True, encoding="utf-8", env=env, timeout=120)
        except FileNotFoundError:
            raise MigrateError("neither psycopg nor psql is available; install psycopg[binary] or PostgreSQL client tools") from None
        except subprocess.TimeoutExpired:
            raise MigrateError("psql timed out after 120s") from None
        except Exception as exc:
            raise MigrateError(redact_secrets(str(exc), self._url)) from None
        if res.returncode != 0:
            err = (res.stderr or res.stdout or f"psql exited {res.returncode}").strip()
            raise MigrateError(redact_secrets(err, self._url))
        return res.stdout

    def query(self, sql: str, params: tuple | list = ()) -> list[dict]:
        rendered = _interpolate(sql, params)
        wrapped = f"select coalesce(json_agg(t), '[]'::json)::text from ({rendered.rstrip().rstrip(';')}) t;\n"
        out = self._run(wrapped, extra_args=("-A", "-t"))
        text = out.strip() or "[]"
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise MigrateError(f"psql returned invalid JSON: {redact_secrets(str(exc), self._url)}") from None
        if not isinstance(data, list):
            raise MigrateError("psql query did not return a JSON array")
        return data

    def execute(self, sql: str, params: tuple | list = ()) -> None:
        self._run(_interpolate(sql, params) + "\n")

    def run_in_tx(self, file_sql: str, record_sql: str, ensure_ledger: bool = False) -> None:
        parts = [
            "BEGIN;",
            "set local lock_timeout = '5s';",
            f"select pg_advisory_xact_lock({ADVISORY_LOCK_KEY});",
            TX_START_SQL,
        ]
        if ensure_ledger:
            parts.append(CREATE_TABLE_SQL)
        parts.append(file_sql)
        parts.append(";")
        parts.append(TX_VERIFY_SQL)
        if record_sql:
            parts.append(record_sql)
        parts.append("COMMIT;")
        self._run("\n".join(parts) + "\n")


class LocalPGliteClient:
    """Throwaway in-process Postgres 16 WASM client for local-only `migrate rehearse`."""
    driver = "pglite"

    def __init__(self, pglite_path: Path):
        js = f"""
import {{ PGlite }} from 'file:///{str(pglite_path).replace(chr(92), '/')}';
import readline from 'node:readline';
const db = new PGlite();
await db.waitReady;
const rl = readline.createInterface({{ input: process.stdin, crlfDelay: Infinity }});
for await (const line of rl) {{
  if (!line.trim()) continue;
  const req = JSON.parse(line);
  try {{
    if (req.op === 'query') {{
      const res = await db.query(req.sql);
      process.stdout.write(JSON.stringify({{ ok: true, rows: res.rows }}) + '\\n');
    }} else if (req.op === 'exec') {{
      await db.exec(req.sql);
      process.stdout.write(JSON.stringify({{ ok: true }}) + '\\n');
    }} else if (req.op === 'tx') {{
      await db.exec('BEGIN;');
      try {{
        await db.exec(req.tx_start);
        if (req.ledger_sql) await db.exec(req.ledger_sql);
        await db.exec(req.file_sql);
        await db.exec(req.tx_verify);
        if (req.record_sql) await db.exec(req.record_sql);
        await db.exec('COMMIT;');
      }} catch (e) {{
        try {{ await db.exec('ROLLBACK;'); }} catch (_) {{}}
        throw e;
      }}
      process.stdout.write(JSON.stringify({{ ok: true }}) + '\\n');
    }}
  }} catch (e) {{
    process.stdout.write(JSON.stringify({{ ok: false, error: e.message || String(e) }}) + '\\n');
  }}
}}
"""
        child_env = {k: os.environ[k] for k in SAFE_CHILD_ENV_KEYS if k in os.environ}
        self._proc = subprocess.Popen(
            ["node", "--input-type=module", "-e", js],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", env=child_env,
        )

    def _call(self, payload: dict) -> dict:
        assert self._proc.stdin and self._proc.stdout
        self._proc.stdin.write(json.dumps(payload) + "\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            err = self._proc.stderr.read() if self._proc.stderr else "pglite exited"
            raise MigrateError(err)
        resp = json.loads(line)
        if not resp.get("ok"):
            raise MigrateError(resp.get("error", "pglite error"))
        return resp

    def query(self, sql: str, params=()) -> list[dict]:
        return self._call({"op": "query", "sql": _interpolate(sql, params)})["rows"]

    def execute(self, sql: str, params=()) -> None:
        self._call({"op": "exec", "sql": _interpolate(sql, params)})

    def run_in_tx(self, file_sql: str, record_sql: str, ensure_ledger: bool = False) -> None:
        self._call({
            "op": "tx",
            "tx_start": TX_START_SQL,
            "ledger_sql": CREATE_TABLE_SQL if ensure_ledger else "",
            "file_sql": file_sql,
            "tx_verify": TX_VERIFY_SQL,
            "record_sql": record_sql,
        })

    def close(self) -> None:
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
            self._proc.wait(timeout=5)
        except Exception:
            self._proc.kill()


def _interpolate(sql: str, params: tuple | list) -> str:
    if not params:
        return sql
    parts = sql.split("%s")
    if len(parts) - 1 != len(params):
        raise MigrateError("parameter count mismatch")
    out = [parts[0]]
    for val, tail in zip(params, parts[1:]):
        if val is None:
            lit = "null"
        elif isinstance(val, bool):
            lit = "true" if val else "false"
        elif isinstance(val, (int, float)):
            lit = str(val)
        else:
            lit = _sql_lit(str(val))
        out.append(lit)
        out.append(tail)
    return "".join(out)


def open_client(url: str, psql_bin: str = "psql"):
    try:
        import psycopg  # noqa: F401
        return PsycopgClient(url)
    except ImportError:
        return PsqlClient(url, psql_bin=psql_bin)


@contextmanager
def _maybe_lock(client):
    lock_cm = getattr(client, "advisory_lock", None)
    if callable(lock_cm):
        with lock_cm():
            yield
    else:
        yield
