#!/usr/bin/env python3
"""Migration runner tests against Postgres (local disposable Postgres via psycopg when
CV_TEST_DSN is set, or Postgres 16 WASM via PGlite)."""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "engine"))

from cv import config as cfgmod  # noqa: E402
from cv.runner import migrate  # noqa: E402

RESULTS = {"ok": 0, "fail": 0}


def check(name: str, cond: bool, extra: str = "") -> None:
    RESULTS["ok" if cond else "fail"] += 1
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))


def _capture(fn, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args, **kwargs)
    return code, out.getvalue(), err.getvalue()


def make_client():
    dsn = os.environ.get("CV_TEST_DSN")
    if dsn:
        parsed = migrate._parse_url(dsn, strict=True)
        host = (parsed.get("host") or "localhost").lower()
        if host not in ("localhost", "127.0.0.1", "::1") and not host.startswith("/"):
            sys.exit(f"refused: CV_TEST_DSN host '{host}' is not local")
        if any(k in parsed for k in ("hostaddr", "service", "passfile")):
            sys.exit("refused: CV_TEST_DSN has libpq redirect overrides")
        import psycopg
        admin = psycopg.connect(dsn, autocommit=True)
        admin.execute("drop database if exists cv_mig_test_main with (force)")
        admin.execute("create database cv_mig_test_main")
        admin.close()
        main_url = psycopg.conninfo.make_conninfo(dsn, dbname="cv_mig_test_main")
        return "local-postgres", migrate.PsycopgClient(main_url), lambda: None

    pglite = Path(os.environ.get("CV_PGLITE_PATH", str(migrate.PGLITE_DEFAULT)))
    if not pglite.is_file():
        sys.exit(f"set CV_TEST_DSN (local Postgres with psycopg) or install PGlite at {pglite}")
    c_main = migrate.LocalPGliteClient(pglite)
    return "pglite-postgres16", c_main, c_main.close


def main() -> None:
    backend, main_db, cleanup = make_client()
    print(f"migrate_tests backend: {backend}")
    tmp = Path(tempfile.mkdtemp(prefix="cv_mig_"))
    mig_dir = tmp / "db" / "migrations"
    mig_dir.mkdir(parents=True)
    cfg = cfgmod.load(env={"CV_DATA_DIR": str(tmp / "var"), "CV_RUN_HOUR": "19", "CV_TZ": "America/Chicago"}, dotenv=None)
    safe_now = datetime(2026, 12, 17, 16, 0, 0, tzinfo=timezone.utc)  # 10:00 Chicago

    try:
        m1 = mig_dir / "2026-12-01-init.sql"
        m1.write_text("create table public.cv2_mig_t1 (id int primary key, note text);\n", encoding="utf-8")
        m2 = mig_dir / "2026-12-02-add-col.sql"
        m2.write_text(
            "create table public.cv2_mig_t2 (id int primary key);\n"
            "create or replace function public.cv2_mig_fn() returns int language plpgsql as $$\n"
            "begin\n  return 1;\nend;\n$$;\n",
            encoding="utf-8",
        )
        m2_down = mig_dir / "2026-12-02-add-col.down.sql"
        m2_down.write_text("drop function if exists public.cv2_mig_fn();\ndrop table if exists public.cv2_mig_t2;\n", encoding="utf-8")

        # 1. Cut C & High #10: baseline and apply refuse on empty DB without game tables (and create no ledger!)
        code, _, err = _capture(migrate.cmd_baseline, cfg, through=m1.name, client=main_db, mig_dir=mig_dir, now=safe_now)
        ledger_exists = main_db.query("select to_regclass('public.cv2_migrations') is not null as ok")[0]["ok"]
        check("baseline refuses DB missing cv2_sims/cv2_players/cv2_settings and creates no ledger",
              code != 0 and "missing game table" in err and not ledger_exists, err)

        code, _, err = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        ledger_exists = main_db.query("select to_regclass('public.cv2_migrations') is not null as ok")[0]["ok"]
        check("apply refuses DB missing cv2_sims and creates no ledger",
              code != 0 and "cv2_sims" in err and not ledger_exists, err)

        # Create the three game tables required for live DBs
        main_db.execute("create table public.cv2_sims (id serial primary key, status text not null, scheduled_at timestamptz)")
        main_db.execute("create table public.cv2_players (id serial primary key)")
        main_db.execute("create table public.cv2_settings (key text primary key, value jsonb)")

        # 2. SELECT-only status and dry-run
        code, out, err = _capture(migrate.cmd_status, cfg, as_json=True, client=main_db, mig_dir=mig_dir, now=safe_now)
        j = json.loads(out)
        ledger_exists = main_db.query("select to_regclass('public.cv2_migrations') is not null as ok")[0]["ok"]
        check("status --json is SELECT-only on fresh DB and lists pending",
              code == 0 and not ledger_exists and j["ledger_exists"] is False and len(j["pending"]) == 2, out + err)

        code, out, err = _capture(migrate.cmd_apply, cfg, dry_run=True, client=main_db, mig_dir=mig_dir, now=safe_now)
        ledger_exists = main_db.query("select to_regclass('public.cv2_migrations') is not null as ok")[0]["ok"]
        check("apply --dry-run is SELECT-only and does not create ledger",
              code == 0 and not ledger_exists and f"would apply: {m1.name}" in out, out + err)

        # 3. Baseline through m1 now succeeds, enables RLS, and does not run m1
        code, out, err = _capture(migrate.cmd_baseline, cfg, through=m1.name, client=main_db, mig_dir=mig_dir, now=safe_now)
        t1_exists = main_db.query("select to_regclass('public.cv2_mig_t1') is not null as ok")[0]["ok"]
        rls_on = main_db.query(
            "select relrowsecurity as ok from pg_class c join pg_namespace n on n.oid=c.relnamespace "
            "where n.nspname='public' and c.relname='cv2_migrations'"
        )[0]["ok"]
        _, rows = migrate.applied_rows(main_db)
        check("baseline records m1 with real sha256 without running SQL and enables RLS",
              code == 0 and not t1_exists and rls_on and len(rows) == 1 and rows[0]["sha256"] == migrate.file_sha256(m1),
              f"code={code} exists={t1_exists} rls={rls_on} rows={rows}")

        # 4. Apply m2 emits applying_json then applied_json with exact sha256
        code, out, err = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        t2_exists = main_db.query("select to_regclass('public.cv2_mig_t2') is not null as ok")[0]["ok"]
        m2_hash = migrate.file_sha256(m2)
        check("apply runs m2 and streams applying_json before applied_json with sha256",
              code == 0 and out.find("applying_json:") != -1 and out.find("applying_json:") < out.find("applied_json:")
              and m2_hash in out and t2_exists, out + err)

        # 5. Out-of-order earlier-dated migration refused
        m0 = mig_dir / "2026-11-30-early.sql"
        m0.write_text("select 1;\n", encoding="utf-8")
        code_s, out_s, _ = _capture(migrate.cmd_status, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        code_a, _, err_a = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        check("out-of-order earlier migration fails status and apply",
              code_s != 0 and "out-of-order" in out_s and code_a != 0 and "out-of-order" in err_a, out_s + err_a)
        m0.unlink()

        # 6. Manual single-file down verifies name + sha256
        code_bad, _, err_bad = _capture(migrate.cmd_down, cfg, last=True, expected_name="wrong.sql",
                                        client=main_db, mig_dir=mig_dir, now=safe_now)
        check("down refuses mismatched expected_name", code_bad != 0 and "not expected" in err_bad, err_bad)

        code_badh, _, err_badh = _capture(migrate.cmd_down, cfg, last=True, expected_name=m2.name,
                                          expected_sha256="0" * 64, client=main_db, mig_dir=mig_dir, now=safe_now)
        check("down refuses mismatched expected_sha256", code_badh != 0 and "hash mismatch" in err_badh, err_badh)

        code, out, err = _capture(migrate.cmd_down, cfg, last=True, expected_name=m2.name,
                                  expected_sha256=m2_hash, client=main_db, mig_dir=mig_dir, now=safe_now)
        t2_exists = main_db.query("select to_regclass('public.cv2_mig_t2') is not null as ok")[0]["ok"]
        check("down --last with exact name+sha256 runs .down.sql and removes row",
              code == 0 and not t2_exists and len(migrate.applied_rows(main_db)[1]) == 1, out + err)

        code, out, err = _capture(migrate.cmd_down, cfg, last=True, client=main_db, mig_dir=mig_dir, now=safe_now)
        check("down --last without down file refuses and leaves row intact",
              code != 0 and "no down file" in out and len(migrate.applied_rows(main_db)[1]) == 1, out + err)

        assert _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)[0] == 0

        # 7. Astra Round 4 #1: ambiguous separators (U+2028, bare CR, FF) rejected WITHOUT rewriting comments into SQL
        for label, bad_sql in [
            ("U+2028 in comment (must not activate SQL)", "-- safe comment\u2028create table public.cv2_esc (id int);\n"),
            ("bare CR hiding COMMIT", "create table public.cv2_esc (id int); -- comment\rCOMMIT;\n"),
            ("form-feed before COMMIT", "create table public.cv2_esc (id int);\fCOMMIT;\n"),
            ("ABORT;", "create table public.cv2_esc (id int);\nABORT;\n"),
            ("COMMIT with trailing comment", "create table public.cv2_esc (id int);\nCOMMIT; -- end\n"),
            ("DO block COMMIT", "DO $$ begin commit; end $$;\n"),
            ("inline psql meta-command", "select 1; \\! echo pwned\n"),
            ("unterminated string", "select 'oops;\n"),
            ("VACUUM", "VACUUM public.cv2_migrations;\n"),
        ]:
            mf = mig_dir / "2026-12-03-txbad.sql"
            mf.write_text(bad_sql, encoding="utf-8")
            code, _, err = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
            esc_exists = main_db.query("select to_regclass('public.cv2_esc') is not null as ok")[0]["ok"]
            check(f"rejects {label} before any SQL executes", code != 0 and "INVALID" in err and not esc_exists, err)
            mf.unlink()

        # Even if validator were bypassed, TX_VERIFY_SQL refuses to record ledger row after ABORT;
        tx_failed = False
        try:
            main_db.run_in_tx(
                "create table public.cv2_lost (i int); ABORT;",
                "insert into public.cv2_migrations (name, sha256, applied_at, applied_by) values ('lost.sql', 'abc', now(), 't');",
            )
        except migrate.MigrateError:
            tx_failed = True
        lost_row = main_db.query("select count(*)::int as n from public.cv2_migrations where name = 'lost.sql'")[0]["n"]
        check("TX_VERIFY_SQL prevents recording a hash when SQL ended the transaction (ABORT;)",
              tx_failed and lost_row == 0, f"tx_failed={tx_failed} lost_row={lost_row}")

        # 8. Failing migration rolls back cleanly
        m3 = mig_dir / "2026-12-03-broken.sql"
        m3.write_text("create table public.cv2_mig_t3 (id int);\ninsert into public.cv2_mig_t3 values (1 / 0);\n", encoding="utf-8")
        m4 = mig_dir / "2026-12-04-after.sql"
        m4.write_text("create table public.cv2_mig_t4 (id int);\n", encoding="utf-8")
        code, _, err = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        t3_exists = main_db.query("select to_regclass('public.cv2_mig_t3') is not null as ok")[0]["ok"]
        t4_exists = main_db.query("select to_regclass('public.cv2_mig_t4') is not null as ok")[0]["ok"]
        check("failing migration rolls back table + row and stops before later files",
              code != 0 and m3.name in err and not t3_exists and not t4_exists, err)
        m3.unlink()
        m4.unlink()

        # 9. Hash mismatch detected
        orig_m2 = m2.read_text(encoding="utf-8")
        m2.write_text(orig_m2 + "\n-- tampered\n", encoding="utf-8")
        code_s, out_s, _ = _capture(migrate.cmd_status, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        code_a, _, err_a = _capture(migrate.cmd_apply, cfg, client=main_db, mig_dir=mig_dir, now=safe_now)
        check("hash mismatch fails status and refuses apply",
              code_s != 0 and "mismatch" in out_s and code_a != 0 and "mismatch" in err_a, out_s + err_a)
        m2.write_text(orig_m2, encoding="utf-8")

        # 10. Running sim, overdue 20:01 Chicago, and Spring-Forward DST
        m5 = mig_dir / "2026-12-05-guarded.sql"
        m5.write_text("create table public.cv2_mig_t5 (id int);\n", encoding="utf-8")
        main_db.execute("insert into public.cv2_sims (status, scheduled_at) values ('running', now() + interval '5 hours')")
        code, _, err = _capture(migrate.cmd_apply, cfg, force=True, client=main_db, mig_dir=mig_dir, now=safe_now)
        check("apply refuses when cv2_sims is running (even with --force)", code != 0 and "running" in err, err)

        overdue_now = datetime(2026, 12, 18, 2, 1, 0, tzinfo=timezone.utc)
        main_db.execute("update public.cv2_sims set status = 'scheduled', scheduled_at = %s",
                        [(overdue_now + timedelta(hours=8)).isoformat()])
        mins_overdue = migrate.minutes_until_next_sim(cfg, overdue_now)
        code, _, err = _capture(migrate.cmd_apply, cfg, force=False, client=main_db, mig_dir=mig_dir, now=overdue_now)
        check("overdue 20:01 Chicago sim returns negative minutes and blocks apply",
              mins_overdue < 0 and code != 0 and "overdue" in err, f"mins={mins_overdue} err={err}")

        dst_cfg = cfgmod.load(env={"CV_DATA_DIR": str(tmp / "var"), "CV_RUN_HOUR": "3", "CV_TZ": "America/Chicago"}, dotenv=None)
        dst_now = datetime(2026, 3, 8, 7, 45, 0, tzinfo=timezone.utc)
        mins_dst = migrate.minutes_until_next_sim(dst_cfg, dst_now)
        check("Spring-Forward DST 01:45 -> 03:00 Chicago is 15.0 minutes (not 75)",
              abs(mins_dst - 15.0) < 0.01, f"got {mins_dst}")

        code, out, err = _capture(migrate.cmd_apply, cfg, force=True, client=main_db, mig_dir=mig_dir, now=overdue_now)
        check("apply succeeds when --force overrides clock guard", code == 0 and m5.name in out, out + err)

        # 11. Round 4 #6: baseline ALSO refuses unexpected backdated 6th file before 2026-12-18-windows.sql
        bad_base_dir = tmp / "bad_base"
        bad_base_dir.mkdir()
        for nm in migrate.LEGACY_BASE_NAMES:
            (bad_base_dir / nm).write_text("select 1;\n", encoding="utf-8")
        (bad_base_dir / "2026-12-17-backdated.sql").write_text("select 1;\n", encoding="utf-8")
        code_bb, _, err_bb = _capture(migrate.cmd_baseline, cfg, through="2026-12-18-windows.sql",
                                      force=True, client=main_db, mig_dir=bad_base_dir, now=safe_now)
        check("baseline refuses unexpected backdated 6th file before --through",
              code_bb != 0 and "unexpected backdated" in err_bb, err_bb)

        # Cut B & Item #8: local-only rehearse refuses backdated 6th file, succeeds on real schema+migrations
        bad_mig_dir = tmp / "bad_migs"
        bad_mig_dir.mkdir()
        (bad_mig_dir / "2026-12-17-backdated.sql").write_text("select 1;\n", encoding="utf-8")
        repo_cfg = cfgmod.load(env={"CV_DATA_DIR": str(tmp / "var2")}, dotenv=None)
        code_b, _, err_b = _capture(migrate.cmd_rehearse, repo_cfg, mig_dir=bad_mig_dir)
        check("rehearse refuses unexpected backdated migration before baseline cutoff",
              code_b != 0 and "unexpected backdated" in err_b, err_b)

        old_url = os.environ.pop("CV_DB_URL", None)
        try:
            code, out, err = _capture(migrate.cmd_rehearse, repo_cfg)
            check("local-only rehearse succeeds on throwaway Postgres with real schema + migrations and no CV_DB_URL",
                  code == 0 and "rehearse passed" in out, out + err)
        finally:
            if old_url is not None:
                os.environ["CV_DB_URL"] = old_url
    finally:
        cleanup()
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n{RESULTS['ok']} passed, {RESULTS['fail']} failed")
    sys.exit(1 if RESULTS["fail"] else 0)


if __name__ == "__main__":
    main()
