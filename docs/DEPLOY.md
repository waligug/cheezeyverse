# Cheezeyverse v2: Deploy & Migrations

One-command releases and SQL migrations on the live Windows server (`C:\claude\cv2`, branch `v2`, state in `C:\claude\cv2-live`).

## One-time owner setup

1. Add `CV_DB_URL` to `C:\claude\cv2\.env` (Supabase Project Settings -> Database -> Connection string with password). Never commit or print `.env`.
2. Ensure `C:\claude\cv2\.venv` has `psycopg[binary]` installed (`pip install "psycopg[binary]"`), or `psql` is on `PATH`.
3. Once, on a tooling-only release with no sim running, baseline the five already-live migrations (refuses if `cv2_sims`/`cv2_players`/`cv2_settings` are missing):

```powershell
C:\claude\cv2\.venv\Scripts\python.exe C:\claude\cv2\engine\run.py migrate baseline --through 2026-12-18-windows.sql
```

*(New migration files must not contain transaction control (`BEGIN`/`COMMIT`/`ROLLBACK`/`ABORT`/`END`/`SAVEPOINT`), `VACUUM`, `CONCURRENTLY`, or psql `\...` commands. The runner wraps each file + its `cv2_migrations` row in one transaction and verifies the transaction is still active before recording the hash.)*

## Release in three commands

1. **Rehearse locally** (builds a throwaway in-process Postgres 16 DB, applies schema + all migrations, checks RLS/tables, and deletes it — never reads `CV_DB_URL` or dials any remote host):

```powershell
python engine\run.py migrate rehearse
```

2. **Preflight on the server** (checks clean `v2`, runner status, no `daily`/`now`/`preseason` process, DB `running_sims=0`, >30m before nightly sim, prints `CANDIDATE_COMMIT: <40-hex>` and change class):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\claude\cv2\tools\deploy\deploy.ps1 -Check
```

3. **Deploy** the exact pinned SHA from `-Check` (add `-WebOnly` to restrict to `web/` and `content/` with 0 pending SQL; verifies both `universe.json` and a changed public asset SHA-256 for up to 3 minutes; streams migration progress line by line; lifts pause ONLY if the script still owns the pause token):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\claude\cv2\tools\deploy\deploy.ps1 -Commit <40-char-sha> [-WebOnly]
```

## Common commands

```powershell
python engine\run.py migrate status [--json]
python engine\run.py migrate apply --dry-run
python engine\run.py migrate apply [--force]
python engine\run.py migrate down --last [--name <file> --sha256 <hash>]   # manual single-file only
python engine\run.py setting get fans_v2_enabled
python engine\run.py setting set sims_paused true     # strict JSON booleans, verified on readback
```

Allowed `setting` keys: `fans_v2_enabled`, `moves_enabled`, `sims_paused`.

## Pause gate & exit codes

- Clear a maintenance pause after inspecting any failure: `python engine\run.py resume`
- **Warning:** manual `run.py now` and `run.py preseason` ignore `PAUSED`; never run them during a deploy or rollback (`deploy.ps1` refuses to start while either is running).
- Exit codes: `0` = success; `1` = deploy/rollback/preflight failure (stopped tasks retried in `finally`, true `pause_active` printed); `2` = refused/invalid args/SQL/setting/missing `CV_DB_URL`; `3` = busy (`SaveLock` or publisher lock held; `deploy.ps1` retries publish exit 3); `4`/`5`/`6` = `run.py daily` only (unpublished / not due / old journal).

## Rollback (code and site only)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File C:\claude\cv2\tools\deploy\deploy.ps1 -Rollback
```

- Holds `SaveLock`, runs **zero SQL** (reads the deploy record on disk), reverts **code and site only** to the previous unreverted `ok` or post-merge `failed` deploy's `from` commit, verifies tasks and public site, never restores game state, and never re-runs a sim.
- **Rollback runs zero SQL.** If the release applied or started any migration, `-Rollback` stops before changing anything and prints that a forward fix is needed.
