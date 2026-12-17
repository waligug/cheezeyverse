"""SQL migration runner (`run.py migrate`) and admin setting CLI (`run.py setting`)."""
from __future__ import annotations

import getpass
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .control import RunnerState, local_now
from .daily import EXIT_FATAL, EXIT_OK
from .migrate_db import (
    LocalPGliteClient,
    PsqlClient,
    PsycopgClient,
    _interpolate,
    _maybe_lock,
    open_client,
)
from .migrate_sql import (
    ADVISORY_LOCK_KEY,
    CREATE_TABLE_SQL,
    SAFE_CHILD_ENV_KEYS,
    TX_START_SQL,
    TX_VERIFY_SQL,
    MigrateError,
    _do_block_has_tx_control,
    _parse_url,
    _sql_lit,
    psql_env_for_url,
    redact_secrets,
    validate_migration_sql,
)

ALLOWED_SETTINGS = ("fans_v2_enabled", "moves_enabled", "sims_paused")
GAME_TABLES = ("cv2_sims", "cv2_players", "cv2_settings")
LEGACY_BASE_NAMES = (
    "2026-12-15-multi.sql",
    "2026-12-16-fans.sql",
    "2026-12-16-moves.sql",
    "2026-12-17-summer.sql",
    "2026-12-18-windows.sql",
)
SIM_GUARD_MINUTES = 30
PGLITE_DEFAULT = Path(r"C:\claude\cv2-scratch-local\pg\node_modules\@electric-sql\pglite\dist\index.js")


def migrations_dir(config) -> Path:
    return Path(config.repo) / "db" / "migrations"


def bytes_sha256(raw: bytes) -> str:
    return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()


def file_sha256(path: Path) -> str:
    return bytes_sha256(path.read_bytes())


def list_migration_files(mig_dir: Path) -> list[Path]:
    if not mig_dir.exists():
        return []
    return sorted(
        p for p in mig_dir.iterdir()
        if p.is_file() and p.name.endswith(".sql") and not p.name.endswith(".down.sql")
    )


def down_file_for(mig_dir: Path, name: str) -> Path | None:
    stem = name[:-4] if name.endswith(".sql") else name
    for cand in (mig_dir / f"{stem}.down.sql", mig_dir / f"{name}.down.sql"):
        if cand.is_file():
            return cand
    return None


def _table_exists(client, table: str) -> bool:
    rows = client.query("select to_regclass(%s) is not null as ok", [f"public.{table}"])
    return bool(rows and rows[0].get("ok"))


def applied_rows(client) -> tuple[bool, list[dict]]:
    if not _table_exists(client, "cv2_migrations"):
        return False, []
    rows = client.query(
        "select name, sha256, applied_at::text as applied_at, applied_by from public.cv2_migrations order by name asc"
    )
    return True, rows


def running_sim_count(client) -> int | None:
    if not _table_exists(client, "cv2_sims"):
        return None
    rows = client.query("select count(*)::int as n from public.cv2_sims where status = 'running'")
    return int(rows[0]["n"]) if rows else 0


def next_scheduled_sim_at(client) -> datetime | None:
    if not _table_exists(client, "cv2_sims"):
        return None
    rows = client.query(
        "select scheduled_at::text as scheduled_at from public.cv2_sims "
        "where status = 'scheduled' and scheduled_at is not null order by scheduled_at asc limit 1"
    )
    if not rows or not rows[0].get("scheduled_at"):
        return None
    raw = str(rows[0]["scheduled_at"]).replace(" ", "T")
    if raw.endswith("+00"):
        raw += ":00"
    elif re.search(r"[+-]\d{2}$", raw):
        raw += ":00"
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def minutes_until_next_sim(config, now: datetime | None = None) -> float:
    """Real UTC minutes until the next nightly sim (CV_RUN_HOUR in CV_TZ). Negative when overdue."""
    now_utc = (
        now.astimezone(timezone.utc) if now and now.tzinfo
        else (now.replace(tzinfo=timezone.utc) if now else datetime.now(timezone.utc))
    )
    local = local_now(config, now_utc)
    tz = local.tzinfo
    done_today = RunnerState(config.state_path).read().get("last_success_date") == local.date().isoformat()
    if done_today:
        next_day = local.date() + timedelta(days=1)
        target_local = datetime(next_day.year, next_day.month, next_day.day, config.run_hour, 0, tzinfo=tz)
    else:
        target_local = datetime(local.year, local.month, local.day, config.run_hour, 0, tzinfo=tz)
    return (target_local.astimezone(timezone.utc) - now_utc).total_seconds() / 60.0


def check_sim_window(client, config, force: bool = False, now: datetime | None = None,
                     require_sims_table: bool = True) -> str | None:
    """Return a refusal reason if cv2_sims is missing (when required), running, overdue, or within 30m."""
    running = running_sim_count(client)
    if running is None:
        if require_sims_table:
            return "refused: public.cv2_sims table not found (cannot verify no sim is running)"
    elif running > 0:
        return "refused: a sim is currently running (cv2_sims.status = 'running')"
    if force:
        return None
    now_utc = (
        now.astimezone(timezone.utc) if now and now.tzinfo
        else (now.replace(tzinfo=timezone.utc) if now else datetime.now(timezone.utc))
    )
    sched = next_scheduled_sim_at(client)
    if sched is not None:
        mins = (sched - now_utc).total_seconds() / 60.0
        if mins <= SIM_GUARD_MINUTES:
            return f"refused: next scheduled sim is in {mins:.1f} minutes (under {SIM_GUARD_MINUTES}m; pass --force to override)"
    clock_mins = minutes_until_next_sim(config, now_utc)
    if clock_mins <= SIM_GUARD_MINUTES:
        label = "overdue" if clock_mins <= 0 else f"in {clock_mins:.1f} minutes"
        return f"refused: nightly sim ({config.run_hour}:00 {config.timezone}) is {label} (under {SIM_GUARD_MINUTES}m; pass --force to override)"
    return None


@dataclass
class StatusReport:
    ledger_exists: bool
    applied: list[dict]
    pending: list[Path]
    mismatches: list[str]


def compute_status(client, mig_dir: Path) -> StatusReport:
    files = {p.name: p for p in list_migration_files(mig_dir)}
    exists, rows = applied_rows(client)
    applied_map = {r["name"]: r for r in rows}
    mismatches = []
    for r in rows:
        name = r["name"]
        path = files.get(name)
        if path is None:
            mismatches.append(f"{name}: applied in database but file is missing on disk")
        else:
            disk_hash = file_sha256(path)
            if disk_hash != r["sha256"]:
                mismatches.append(f"{name}: sha256 mismatch (db {r['sha256'][:12]} != disk {disk_hash[:12]})")
    pending = [p for name, p in sorted(files.items()) if name not in applied_map]
    if rows and pending:
        max_applied = max(r["name"] for r in rows)
        for p in pending:
            if p.name < max_applied:
                mismatches.append(f"{p.name}: out-of-order pending migration sorts before applied '{max_applied}'")
    return StatusReport(ledger_exists=exists, applied=rows, pending=pending, mismatches=mismatches)


def _applied_by() -> str:
    return os.environ.get("CV_APPLIED_BY") or getpass.getuser()


def _require_url() -> str:
    url = (os.environ.get("CV_DB_URL") or "").strip()
    if not url:
        raise MigrateError("CV_DB_URL is not set")
    return url


def cmd_status(config, as_json: bool = False, client=None, mig_dir: Path | None = None,
               now: datetime | None = None, out=None) -> int:
    out = out or sys.stdout
    mig_dir = mig_dir or migrations_dir(config)
    url = None
    try:
        if client is None:
            url = _require_url()
            client = open_client(url)
        rep = compute_status(client, mig_dir)
        running = running_sim_count(client)
        sched = next_scheduled_sim_at(client)
        mins = minutes_until_next_sim(config, now)
        guard = check_sim_window(client, config, force=False, now=now, require_sims_table=True)
    except MigrateError as exc:
        print(redact_secrets(str(exc), url), file=sys.stderr)
        return EXIT_FATAL
    if as_json:
        payload = {
            "ledger_exists": rep.ledger_exists,
            "applied": [{"name": r["name"], "sha256": r["sha256"], "applied_at": r["applied_at"], "applied_by": r["applied_by"]} for r in rep.applied],
            "pending": [p.name for p in rep.pending],
            "mismatches": rep.mismatches,
            "running_sims": running,
            "next_scheduled_at": sched.isoformat() if sched else None,
            "minutes_until_sim": round(mins, 2),
            "sim_guard_reason": guard,
        }
        print(json.dumps(payload, indent=1), file=out, flush=True)
        return EXIT_FATAL if rep.mismatches else EXIT_OK
    print(f"ledger: {'present' if rep.ledger_exists else 'not created yet'}", file=out)
    print(f"applied: {len(rep.applied)}", file=out)
    for r in rep.applied:
        print(f"  [applied] {r['name']}  ({r['sha256'][:12]})  {r['applied_at']}  by {r['applied_by']}", file=out)
    print(f"pending: {len(rep.pending)}", file=out)
    for p in rep.pending:
        print(f"  [pending] {p.name}", file=out)
    if rep.mismatches:
        print(f"mismatches: {len(rep.mismatches)}", file=out)
        for m in rep.mismatches:
            print(f"  [ERROR] {m}", file=out)
        return EXIT_FATAL
    return EXIT_OK


def cmd_apply(config, dry_run: bool = False, force: bool = False, client=None,
              mig_dir: Path | None = None, now: datetime | None = None,
              require_sims_table: bool = True, out=None) -> int:
    out = out or sys.stdout
    mig_dir = mig_dir or migrations_dir(config)
    url = None
    try:
        if client is None:
            url = _require_url()
            client = open_client(url)
        if dry_run:
            rep = compute_status(client, mig_dir)
            if rep.mismatches:
                for m in rep.mismatches:
                    print(f"ERROR: {m}", file=sys.stderr)
                return EXIT_FATAL
            refusal = check_sim_window(client, config, force=force, now=now, require_sims_table=require_sims_table)
            if refusal:
                print(refusal, file=sys.stderr)
                return EXIT_FATAL
            if not rep.pending:
                print("no pending migrations", file=out)
                return EXIT_OK
            for path in rep.pending:
                bad = validate_migration_sql(path.read_bytes().decode("utf-8"))
                if bad:
                    print(f"INVALID {path.name}: {bad}", file=sys.stderr)
                    return EXIT_FATAL
                print(f"would apply: {path.name}", file=out)
            return EXIT_OK

        with _maybe_lock(client):
            rep = compute_status(client, mig_dir)
            if rep.mismatches:
                for m in rep.mismatches:
                    print(f"ERROR: {m}", file=sys.stderr)
                return EXIT_FATAL
            refusal = check_sim_window(client, config, force=force, now=now, require_sims_table=require_sims_table)
            if refusal:
                print(refusal, file=sys.stderr)
                return EXIT_FATAL
            if not rep.pending:
                print("no pending migrations", file=out, flush=True)
                return EXIT_OK
            plan: list[tuple[Path, str, str]] = []
            for path in rep.pending:
                raw = path.read_bytes()
                sql = raw.decode("utf-8")
                bad = validate_migration_sql(sql)
                if bad:
                    print(f"INVALID {path.name}: {bad}", file=sys.stderr)
                    return EXIT_FATAL
                plan.append((path, bytes_sha256(raw), sql))
            who = _applied_by()
            need_ledger = not rep.ledger_exists
            for path, digest, sql in plan:
                refusal = check_sim_window(client, config, force=force, now=now, require_sims_table=require_sims_table)
                if refusal:
                    print(refusal, file=sys.stderr)
                    return EXIT_FATAL
                print(f"applying_json: {json.dumps({'name': path.name, 'sha256': digest})}", file=out, flush=True)
                rec = (
                    "insert into public.cv2_migrations (name, sha256, applied_at, applied_by) values "
                    f"({_sql_lit(path.name)}, {_sql_lit(digest)}, now(), {_sql_lit(who)});"
                )
                try:
                    client.run_in_tx(sql, rec, ensure_ledger=need_ledger)
                    need_ledger = False
                except MigrateError as exc:
                    print(f"FAILED {path.name}: {redact_secrets(str(exc), url)}", file=sys.stderr, flush=True)
                    return EXIT_FATAL
                print(f"applied_json: {json.dumps({'name': path.name, 'sha256': digest})}", file=out, flush=True)
        return EXIT_OK
    except MigrateError as exc:
        print(redact_secrets(str(exc), url), file=sys.stderr)
        return EXIT_FATAL


def cmd_baseline(config, through: str, force: bool = False, client=None,
                 mig_dir: Path | None = None, now: datetime | None = None,
                 allowed_names: tuple[str, ...] | None = None, out=None) -> int:
    out = out or sys.stdout
    mig_dir = mig_dir or migrations_dir(config)
    files = list_migration_files(mig_dir)
    if through not in [p.name for p in files]:
        print(f"migration not found: {through}", file=sys.stderr)
        return EXIT_FATAL
    allow = allowed_names if allowed_names is not None else (LEGACY_BASE_NAMES if through in LEGACY_BASE_NAMES else None)
    if allow is not None:
        unexpected = [p.name for p in files if p.name <= through and p.name not in allow]
        if unexpected:
            print(f"refused: unexpected backdated migration(s) before --through {through}: {', '.join(unexpected)}", file=sys.stderr)
            return EXIT_FATAL
    url = None
    try:
        if client is None:
            url = _require_url()
            client = open_client(url)
        with _maybe_lock(client):
            missing = [t for t in GAME_TABLES if not _table_exists(client, t)]
            if missing:
                print(f"refused: database is missing game table(s): {', '.join(missing)}", file=sys.stderr)
                return EXIT_FATAL
            refusal = check_sim_window(client, config, force=force, now=now, require_sims_table=True)
            if refusal:
                print(refusal, file=sys.stderr)
                return EXIT_FATAL
            exists, existing_rows = applied_rows(client)
            existing = {r["name"]: r["sha256"] for r in existing_rows}
            who = _applied_by()
            stmts, to_record = [], []
            for path in files:
                digest = file_sha256(path)
                if path.name in existing:
                    if existing[path.name] != digest:
                        print(f"ERROR: {path.name} already recorded with different sha256", file=sys.stderr)
                        return EXIT_FATAL
                else:
                    stmts.append(
                        "insert into public.cv2_migrations (name, sha256, applied_at, applied_by) values "
                        f"({_sql_lit(path.name)}, {_sql_lit(digest)}, now(), {_sql_lit(who)});"
                    )
                    to_record.append((path.name, digest))
                if path.name == through:
                    break
            if stmts or not exists:
                client.run_in_tx("\n".join(stmts) if stmts else "select 1;", "", ensure_ledger=not exists)
            for name, digest in to_record:
                print(f"baselined: {name} ({digest[:12]})", file=out)
            print(f"baseline complete through {through} ({len(to_record)} recorded)", file=out)
        return EXIT_OK
    except MigrateError as exc:
        print(redact_secrets(str(exc), url), file=sys.stderr)
        return EXIT_FATAL


def cmd_rehearse(config, mig_dir: Path | None = None, pglite_path: Path | None = None, out=None) -> int:
    """Build a throwaway in-process Postgres 16 DB, load base schema + migrations, verify, and discard.
    Never reads CV_DB_URL and never dials any remote host."""
    out = out or sys.stdout
    repo = Path(config.repo)
    db_dir = repo / "db"
    mig_dir = mig_dir or migrations_dir(config)
    pglite = pglite_path or Path(os.environ.get("CV_PGLITE_PATH", str(PGLITE_DEFAULT)))
    if not pglite.is_file():
        print(f"local PGlite runtime not found at {pglite}; cannot run local rehearse", file=sys.stderr)
        return EXIT_FATAL
    client = LocalPGliteClient(pglite)
    try:
        stub = db_dir / "tests" / "auth_stub.sql"
        if stub.is_file():
            client.execute(stub.read_text(encoding="utf-8"))
        for fname in ("schema.sql", "functions.sql", "functions_windows.sql", "policies.sql", "engine.sql"):
            fpath = db_dir / fname
            if fpath.is_file():
                sql = fpath.read_text(encoding="utf-8").replace("create extension if not exists pgcrypto;", "")
                client.execute(sql)
        all_migs = [p.name for p in list_migration_files(mig_dir)]
        legacy_present = [n for n in all_migs if n <= LEGACY_BASE_NAMES[-1]]
        unexpected = [n for n in legacy_present if n not in LEGACY_BASE_NAMES]
        if unexpected:
            print(f"rehearse refused: unexpected backdated migration(s) before baseline cutoff: {', '.join(unexpected)}", file=sys.stderr)
            return EXIT_FATAL
        if LEGACY_BASE_NAMES[-1] in legacy_present:
            code = cmd_baseline(config, through=LEGACY_BASE_NAMES[-1], force=True, client=client, mig_dir=mig_dir, out=out)
            if code != EXIT_OK:
                return code
        code = cmd_apply(config, dry_run=False, force=True, client=client, mig_dir=mig_dir,
                         require_sims_table=True, out=out)
        if code != EXIT_OK:
            return code
        rep = compute_status(client, mig_dir)
        if not rep.ledger_exists or rep.mismatches or rep.pending:
            print(f"rehearse ledger check failed: pending={len(rep.pending)} mismatches={rep.mismatches}", file=sys.stderr)
            return EXIT_FATAL
        for tbl in GAME_TABLES:
            if not _table_exists(client, tbl):
                print(f"rehearse failed: missing table {tbl}", file=sys.stderr)
                return EXIT_FATAL
        rls = client.query(
            "select relrowsecurity as ok from pg_class c join pg_namespace n on n.oid = c.relnamespace "
            "where n.nspname = 'public' and c.relname = 'cv2_migrations'"
        )
        if not rls or not rls[0].get("ok"):
            print("rehearse failed: cv2_migrations RLS not enabled", file=sys.stderr)
            return EXIT_FATAL
        print(f"rehearse passed on throwaway local Postgres ({len(rep.applied)} migration(s) verified)", file=out)
        return EXIT_OK
    except MigrateError as exc:
        print(f"rehearse failed: {exc}", file=sys.stderr)
        return EXIT_FATAL
    finally:
        client.close()


def cmd_down(config, last: bool = True, expected_name: str | None = None, expected_sha256: str | None = None,
             force: bool = False, client=None, mig_dir: Path | None = None, now: datetime | None = None,
             require_sims_table: bool = True, out=None) -> int:
    """Manual single-file rollback using sibling .down.sql."""
    out = out or sys.stdout
    mig_dir = mig_dir or migrations_dir(config)
    if not last:
        print("pass --last to roll back the most recent migration", file=sys.stderr)
        return EXIT_FATAL
    url = None
    try:
        if client is None:
            url = _require_url()
            client = open_client(url)
        with _maybe_lock(client):
            refusal = check_sim_window(client, config, force=force, now=now, require_sims_table=require_sims_table)
            if refusal:
                print(refusal, file=sys.stderr)
                return EXIT_FATAL
            exists, _ = applied_rows(client)
            if not exists:
                print("no applied migrations to roll back", file=out)
                return EXIT_OK
            rows = client.query(
                "select name, sha256 from public.cv2_migrations order by applied_at desc, name desc limit 1"
            )
            if not rows:
                print("no applied migrations to roll back", file=out)
                return EXIT_OK
            name, db_hash = rows[0]["name"], rows[0]["sha256"]
            if expected_name and name != expected_name:
                print(f"refused: latest applied migration is '{name}', not expected '{expected_name}'", file=sys.stderr)
                return EXIT_FATAL
            if expected_sha256 and db_hash != expected_sha256:
                print(f"refused: hash mismatch for '{name}' (db {db_hash[:12]} != expected {expected_sha256[:12]})", file=sys.stderr)
                return EXIT_FATAL
            down_path = down_file_for(mig_dir, name)
            if down_path is None:
                print(f"no down file for {name}; nothing changed (forward fix needed)", file=out)
                return EXIT_FATAL
            down_sql = down_path.read_bytes().decode("utf-8")
            bad = validate_migration_sql(down_sql)
            if bad:
                print(f"INVALID {down_path.name}: {bad}", file=sys.stderr)
                return EXIT_FATAL
            delete_sql = (
                "do $cv2_del$ declare n int; begin "
                f"delete from public.cv2_migrations where name = {_sql_lit(name)} and sha256 = {_sql_lit(db_hash)}; "
                "get diagnostics n = row_count; "
                "if n <> 1 then raise exception 'expected 1 ledger row deleted for %, got %', "
                f"{_sql_lit(name)}, n; end if; end $cv2_del$;"
            )
            client.run_in_tx(down_sql, delete_sql)
            print(f"rolled back: {name} using {down_path.name}", file=out)
        return EXIT_OK
    except MigrateError as exc:
        print(f"FAILED down: {redact_secrets(str(exc), url)}", file=sys.stderr)
        return EXIT_FATAL


def handle_migrate(args, config, client=None, out=None) -> int:
    action = args.migrate_command
    if action == "status":
        return cmd_status(config, as_json=getattr(args, "json", False), client=client, out=out)
    if action == "apply":
        return cmd_apply(config, dry_run=args.dry_run, force=args.force, client=client, out=out)
    if action == "baseline":
        return cmd_baseline(config, through=args.through, force=getattr(args, "force", False), client=client, out=out)
    if action == "rehearse":
        return cmd_rehearse(config, out=out)
    if action == "down":
        return cmd_down(
            config, last=args.last,
            expected_name=getattr(args, "name", None),
            expected_sha256=getattr(args, "sha256", None),
            force=getattr(args, "force", False),
            client=client, out=out,
        )
    print(f"unknown migrate command: {action}", file=sys.stderr)
    return EXIT_FATAL


def handle_setting(args, config, gateway=None, out=None) -> int:
    out = out or sys.stdout
    key = args.key
    if key not in ALLOWED_SETTINGS:
        print(f"setting '{key}' is not allowed; allowed: {', '.join(ALLOWED_SETTINGS)}", file=sys.stderr)
        return EXIT_FATAL
    if args.setting_command == "set":
        try:
            new_val = json.loads(args.value)
        except ValueError as exc:
            print(f"invalid JSON value: {exc}", file=sys.stderr)
            return EXIT_FATAL
        if type(new_val) is not bool:
            print(f"setting '{key}' requires a JSON boolean (true or false), got {type(new_val).__name__}", file=sys.stderr)
            return EXIT_FATAL
    if gateway is None:
        try:
            from ..adapters.hub import get_hub
            gateway = get_hub(config).gateway
        except Exception as exc:
            print(redact_secrets(str(exc)), file=sys.stderr)
            return EXIT_FATAL
    try:
        if args.setting_command == "get":
            current = gateway.settings().get(key)
            print(f"{key}: {json.dumps(current)}", file=out)
            return EXIT_OK
        if args.setting_command == "set":
            old_val = gateway.settings().get(key)
            gateway.set_setting(key, new_val)
            verified = gateway.settings().get(key)
            if verified is not new_val:
                print(f"setting '{key}' write did not persist (expected {json.dumps(new_val)}, got {json.dumps(verified)})", file=sys.stderr)
                return EXIT_FATAL
            print(f"{key}: {json.dumps(old_val)} -> {json.dumps(verified)}", file=out)
            return EXIT_OK
    except Exception as exc:
        print(f"setting {args.setting_command} failed: {redact_secrets(str(exc))}", file=sys.stderr)
        return EXIT_FATAL
    print(f"unknown setting command: {args.setting_command}", file=sys.stderr)
    return EXIT_FATAL
