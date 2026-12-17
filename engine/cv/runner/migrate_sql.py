"""SQL lexer/validator and DSN parsing/redaction for run.py migrate."""
from __future__ import annotations

import os
import re
from urllib.parse import parse_qs, unquote, urlparse

ADVISORY_LOCK_KEY = 728391045

CREATE_TABLE_SQL = """
create table if not exists public.cv2_migrations (
    name text primary key,
    sha256 text not null,
    applied_at timestamptz not null default now(),
    applied_by text not null
);
alter table public.cv2_migrations enable row level security;
revoke all on table public.cv2_migrations from public;
do $cv2_mig$
begin
    if exists (select 1 from pg_roles where rolname = 'anon') then
        revoke all on table public.cv2_migrations from anon;
    end if;
    if exists (select 1 from pg_roles where rolname = 'authenticated') then
        revoke all on table public.cv2_migrations from authenticated;
    end if;
end
$cv2_mig$;
""".strip()

TX_START_SQL = "select set_config('cv2.mig_txid', txid_current()::text, true);"
TX_VERIFY_SQL = """
do $cv2_txchk$
begin
    if current_setting('cv2.mig_txid', true) is distinct from txid_current()::text then
        raise exception 'migration ended the runner transaction';
    end if;
end
$cv2_txchk$;
""".strip()

SAFE_CHILD_ENV_KEYS = (
    "PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP", "WINDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL",
)


class MigrateError(RuntimeError):
    pass


def _parse_url(url: str, strict: bool = False) -> dict[str, str]:
    """Parse a postgres:// or libpq key=value DSN. In strict mode, reject malformed ports."""
    text = (url or "").strip()
    if not text:
        return {}
    if text.lower().startswith(("postgres://", "postgresql://")):
        u = urlparse(text)
        qs = parse_qs(u.query, keep_blank_values=True)
        out: dict[str, str] = {}
        if u.hostname:
            out["host"] = unquote(u.hostname)
        try:
            if u.port is not None:
                out["port"] = str(u.port)
        except ValueError:
            if strict:
                raise MigrateError("malformed database URL (invalid port)") from None
        if u.path and u.path != "/":
            out["dbname"] = unquote(u.path.lstrip("/"))
        if u.username:
            out["user"] = unquote(u.username)
        if u.password is not None:
            out["password"] = unquote(u.password)
        for k, vals in qs.items():
            kl = k.lower()
            if vals and vals[0]:
                out[kl] = unquote(vals[0])
        return out
    out = {}
    for match in re.finditer(r"(\w+)\s*=\s*(?:'((?:\\.|[^'])*)'|((?:\\.|[^\s'])+))", text):
        raw = match.group(2) if match.group(2) is not None else match.group(3)
        out[match.group(1).lower()] = re.sub(r"\\(.)", r"\1", raw)
    return out


def redact_secrets(text: str, *urls: str | None) -> str:
    """Scrub URLs, query passwords (raw & percent-encoded), and libpq passwords (including escaped spaces)."""
    out = str(text)
    for url in urls:
        if not url:
            continue
        out = out.replace(url, "[REDACTED]")
        parsed = _parse_url(url, strict=False)
        pw = parsed.get("password")
        if pw:
            out = out.replace(pw, "[REDACTED]")
        try:
            u = urlparse(url)
            if u.password and u.password != pw:
                out = out.replace(u.password, "[REDACTED]")
            for raw_qpw in parse_qs(u.query).get("password", []):
                if raw_qpw:
                    out = out.replace(raw_qpw, "[REDACTED]")
                    out = out.replace(unquote(raw_qpw), "[REDACTED]")
        except ValueError:
            pass
    out = re.sub(r"postgres(?:ql)?://[^\s'\"]+", "[REDACTED]", out, flags=re.IGNORECASE)
    out = re.sub(r"([?&]password=)[^&\s'\"]+", r"\1[REDACTED]", out, flags=re.IGNORECASE)
    out = re.sub(r"(\bpassword\s*=\s*)(?:'(?:\\.|[^'])*'|(?:\\.|[^\s'])+)", r"\1[REDACTED]", out, flags=re.IGNORECASE)
    return out


def psql_env_for_url(url: str, base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Minimal child env with PG* variables; rejects malformed DSNs and never inherits CV_DB_URL."""
    parsed = _parse_url(url, strict=True)
    src = os.environ if base_env is None else base_env
    env = {k: src[k] for k in SAFE_CHILD_ENV_KEYS if k in src}
    for key, target in (("host", "PGHOST"), ("port", "PGPORT"), ("dbname", "PGDATABASE"),
                        ("user", "PGUSER"), ("password", "PGPASSWORD"), ("sslmode", "PGSSLMODE")):
        if parsed.get(key):
            env[target] = parsed[key]
    env["PGCLIENTENCODING"] = "UTF8"
    env["PGCONNECT_TIMEOUT"] = "15"
    return env


def _do_block_has_tx_control(body: str) -> str | None:
    """Detect COMMIT/ROLLBACK/ABORT inside a DO block body (PostgreSQL 11+ allows ending outer tx in DO)."""
    cleaned = re.sub(r"--[^\n]*", " ", body)
    cleaned = re.sub(r"'(?:''|[^'])*'", "''", cleaned)
    m = re.search(r"\b(COMMIT|ROLLBACK|ABORT)\b", cleaned, flags=re.IGNORECASE)
    return m.group(1).upper() if m else None


def validate_migration_sql(sql: str) -> str | None:
    """Lex original PostgreSQL SQL (never rewriting it). Rejects ambiguous line separators
    (bare CR, U+0085, U+2028, U+2029) and FF/VT outside literals, transaction control
    (including ABORT and tx control in DO blocks), psql backslash commands, unterminated tokens,
    and nontransactional DDL."""
    n = len(sql)
    i = 0
    line = 1
    for pos, ch in enumerate(sql):
        if ch == "\n":
            line += 1
        elif ch == "\r":
            if pos + 1 >= n or sql[pos + 1] != "\n":
                return f"line {line}: bare carriage return (CR) is not allowed in migration SQL"
        elif ch in ("\u0085", "\u2028", "\u2029"):
            return f"line {line}: unicode line separator U+{ord(ch):04X} is not allowed in migration SQL"

    i = 0
    line = 1
    tokens: list[tuple[str, int]] = []

    while i < n:
        ch = sql[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in ("\f", "\v"):
            return f"line {line}: control character 0x{ord(ch):02X} is not allowed outside string literals"
        if ch in " \t\r":
            i += 1
            continue
        if ch == "\\":
            return f"line {line}: psql meta-command is not allowed in migration SQL"
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            end = sql.find("\n", i + 2)
            i = n if end == -1 else end
            continue
        if ch == "/" and i + 1 < n and sql[i + 1] == "*":
            start_line = line
            depth = 1
            i += 2
            while i < n and depth > 0:
                if sql[i] == "\n":
                    line += 1
                if sql[i:i + 2] == "/*":
                    depth += 1
                    i += 2
                elif sql[i:i + 2] == "*/":
                    depth -= 1
                    i += 2
                else:
                    i += 1
            if depth > 0:
                return f"line {start_line}: unterminated block comment"
            continue
        if ch == "'" or (ch in ("e", "E") and i + 1 < n and sql[i + 1] == "'"):
            start_line = line
            is_escape = ch in ("e", "E")
            i += 2 if is_escape else 1
            closed = False
            while i < n:
                c = sql[i]
                if c == "\n":
                    line += 1
                if is_escape and c == "\\" and i + 1 < n:
                    if sql[i + 1] == "\n":
                        line += 1
                    i += 2
                    continue
                if c == "'":
                    if i + 1 < n and sql[i + 1] == "'":
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return f"line {start_line}: unterminated string literal"
            continue
        if ch == '"':
            start_line = line
            i += 1
            closed = False
            while i < n:
                if sql[i] == "\n":
                    line += 1
                if sql[i] == '"':
                    if i + 1 < n and sql[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                return f"line {start_line}: unterminated quoted identifier"
            continue
        if ch == "$":
            m = re.match(r"\$(?:[A-Za-z_][A-Za-z_0-9]*)?\$", sql[i:])
            if m:
                tag = m.group(0)
                start_line = line
                end = sql.find(tag, i + len(tag))
                if end == -1:
                    return f"line {start_line}: unterminated dollar-quoted block {tag}"
                body = sql[i + len(tag):end]
                prev_tok = tokens[-1][0] if tokens else ""
                if prev_tok == "DO" or (len(tokens) >= 2 and tokens[-2][0] == "DO"):
                    bad_tx = _do_block_has_tx_control(body)
                    if bad_tx:
                        return f"line {start_line}: '{bad_tx}' inside DO block can end the runner transaction"
                line += sql[i:end + len(tag)].count("\n")
                i = end + len(tag)
                continue
        if ch.isalpha() or ch == "_":
            start = i
            while i < n and (sql[i].isalnum() or sql[i] in ("_", "$")):
                i += 1
            tokens.append((sql[start:i].upper(), line))
            continue
        if ch == ";":
            tokens.append((";", line))
        i += 1

    stmt_start = True
    for idx, (tok, lineno) in enumerate(tokens):
        if tok == ";":
            stmt_start = True
            continue
        if tok == "CONCURRENTLY":
            return f"line {lineno}: CONCURRENTLY is not allowed inside a transactional migration"
        if stmt_start:
            stmt_start = False
            if tok in ("BEGIN", "COMMIT", "ROLLBACK", "ABORT", "END", "SAVEPOINT", "RELEASE", "VACUUM", "CLUSTER"):
                return f"line {lineno}: top-level '{tok}' is not allowed in a migration (runner manages the transaction)"
            nxt = tokens[idx + 1][0] if idx + 1 < len(tokens) else ""
            if tok in ("START", "PREPARE") and nxt == "TRANSACTION":
                return f"line {lineno}: top-level '{tok} TRANSACTION' is not allowed in a migration"
    return None


def _sql_lit(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
