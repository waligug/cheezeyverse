# SERVERPC: running the daily sim

SERVERPC is the Windows box with FBPB3, the dummy-plug display (1920x1080) and a logged-in desktop.
Everything here runs as that logged-in user. Never as a service: the game is driven with real mouse
clicks and a service has no desktop.

## One-time setup

```
git clone <repo> C:\claude\cheezeyverse
cd C:\claude\cheezeyverse
python -m pip install pywinauto pywin32 pillow winrt-Windows.Media.Ocr winrt-Windows.Globalization winrt-Windows.Graphics.Imaging winrt-Windows.Foundation winrt-Windows.Foundation.Collections tzdata
tzutil /s "Central Standard Time"
```

The session keeper task from `docs/SERVER.md` must be installed so closing Remote Desktop hands the
session to the console. Do not minimize the Remote Desktop window while a sim runs.

## Settings

Put them in `C:\claude\cheezeyverse\.env` (gitignored). Real environment variables win over `.env`.

| Variable | Meaning | Default |
|---|---|---|
| `CV_SUPABASE_URL` | project URL | required |
| `CV_SUPABASE_SERVICE_KEY` | service role key (never the anon key) | required |
| `CV_SUPABASE_ANON_KEY` | public anon key, written into the published site's `config.js` | empty (placeholder config) |
| `CV_SEASON`, `CV_STORE`, `CV_SAVE_WRITER`, `CV_GUARD`, `CV_EXPORTER` | adapters as `module:attr`; `off` disables one | `cv.adapters.*` (set) |
| `CV_REHEARSED_DEPTH` | `1` allows depth chart, lineup, sign and release writes on the 20 team pro save once rehearsed. At 0 a friend is stamped onto a pro seat and marked active, and the game's coach sets the depth chart | 0 |
| `CV_PRESEASON_DAYS`, `CV_REGULAR_DAYS`, `CV_PLAYOFF_DAYS`, `CV_OFFSEASON_DAYS` | calendar length; must match the real FBPB3 schedule | see `cv/config.py` |
| `CV_DATA_DIR` | journal, lock, backups, events, the built site | `<repo>\var` |
| `CV_WEB_DATA_DIR` | where the engine writes site JSON (the bot reads the same name) | `<repo>\web\data` |
| `CV_DOCS_DIR` | FBPB3 documents folder holding `leaguedata` | `C:\Users\Public\Documents\GDS\Fast Break Pro Basketball 3` |
| `CV_GAME_DIR` | folder with `FBPB3.exe` | `C:\Program Files (x86)\GDS\Fast Break Pro Basketball 3` |
| `CV_LEAGUES` | `prep:CV_Prep,college:CV_College,pro:CV_Pro` | those three |
| `CV_DAYS_PER_SIM` | days per regular sim | 14 |
| `CV_PAGES_WORKTREE` | separate git worktree for gh-pages | `<data dir>\pages` |
| `CV_PUBLISH` | `0` skips the site build and push | 1 |
| `CV_HTML_EXPORT` | `0` skips the FBPB3 HTML export | 1 |
| `CV_KEEP_OPEN` | leave FBPB3 open after a run | 0 |
| `CV_WRITE_WITH_GAME_OPEN` | write saves while FBPB3 is open | 0 |
| `CV_FAST_PATHS` | experimental multi-day buttons | 0 |

To set one by hand for a single shell: `set CV_PUBLISH=0`. `setx` only affects programs started
after it, and Task Scheduler may need a log off and on to see it, so prefer `.env`.

GitHub access for the push: `gh auth login` then `gh auth setup-git`, as in `docs/SERVER.md`.

## Schedule it (19:00 Chicago, daily)

The task fires on the PC's clock, so the PC must be on Central time (`tzutil /g` should say
`Central Standard Time`). Then, in PowerShell:

```
powershell -ExecutionPolicy Bypass -File engine\scripts\register_task.ps1
```

or, the plain command:

```
schtasks /Create /TN "Cheezeyverse Daily Sim" /TR "C:\claude\cheezeyverse\engine\scripts\run_daily.cmd daily" /SC DAILY /ST 19:00 /RU "%USERDOMAIN%\%USERNAME%" /IT /F
```

`/IT` makes it run only while that user is logged in, which is what we want. Check it with
`schtasks /Query /TN "Cheezeyverse Daily Sim" /V /FO LIST`, run it now with
`schtasks /Run /TN "Cheezeyverse Daily Sim"`. Output goes to `var\logs\runner.log`.

## Running by hand

```
python engine\run.py status      what is going on (lock, journal, last run, pause)
python engine\run.py daily       what the task runs; does nothing if today already ran
python engine\run.py now         run a step now, even if today already ran
python engine\run.py preseason   sim the preseason in one go (refuses if the calendar says otherwise)
python engine\run.py backup      copy the three saves into var\backups
python engine\run.py pause       stop daily runs      (resume lifts it)
python engine\run.py watch       poll the admin page switches (sims_paused, run_now_requested); --once for one check
python engine\run.py publish     build the whole site and push it to gh-pages
python engine\run.py repair --discard-journal    only if status says the journal is corrupt
```

Exit codes: 0 fine, 1 failed (journal kept, next run resumes), 2 not configured or refused, 3 another
run holds the save lock.

If a run dies, run `daily` again. It reads `var\run_journal.json`, restores any league whose save was
cut off, and carries on. It never re-sims a league whose save is already recorded.

The first run builds the universe from the three saves and writes it to Supabase (`cv2_engine_state`). Apply `db\engine.sql` first (see `db\README.md`).

The Discord bot reads `var\events.jsonl` (one JSON event per line, see `cv/runner/notify.py`).

## What a run does to the saves

Leagues are prepared destination first (pro, college, prep), so a friend moving up is stamped into his new save
before his old seat is handed back. A vacate waits for that stamp; if the stamp fails, the friend stays in his old
save and a `sim_failed` event names him. One league failing to apply is rolled back from the pre-run backup and
reported; the other leagues still run.

The roster guard (`cv/adapters/guard.py`, the v2 `tools/protect_rosters.py`) runs on each save before changes are
applied and again after each sim. It puts back friends and reserve seats the game's AI cut, releases the AI signings
that took their places, floors the free-agent pool on 16-team saves so the AI stops wanting it, and rebuilds the
reserve seat list from the save. On the 20-team pro save without `CV_REHEARSED_DEPTH` it never signs or releases:
a cut friend trades places with a reserve seat (or the weakest AI player) on his team instead. Anything it cannot
fix is a `sim_failed` event naming the friend.

## Publishing

`run.py publish` (spawned after each run) builds the whole site with `tools\v2\build_site.py`: the `web` code,
the data from `CV_WEB_DATA_DIR`, and `game` and `content` copied to `data/`. `sample/` and test files never ship.
The build lands in `var\site` and replaces everything in the gh-pages worktree except `archive\` (the v1 site
lives at `archive/v1/` and is never deleted), `CNAME` and `.git`. The site's `config.js` gets `CV_SUPABASE_URL` and
`CV_SUPABASE_ANON_KEY` from `.env`.

## First time on SERVERPC: test on a copy, not the live saves

1. Close FBPB3. Copy `leaguedata\CV_Prep` to `leaguedata\CV_Test`. The copy carries the same
   `saveinfo.dat`, so it ties with the original in the Load list and the driver will refuse to load
   either. Open CV_Test in the game by hand and Save it once so it gets its own time.
2. `python engine\tests\test_driver_screens.py` and the other tests: all must print `ok`.
3. `python engine\run.py probe labels --save CV_Test` prints the Hot Seat button labels. Compare to
   the screen. Nothing is clicked except the Hot Seat tab.
4. Dry sim on the copy with a throwaway config: set `CV_LEAGUES=prep:CV_Test`, `CV_PUBLISH=0`, point
   `CV_DATA_DIR` and `CV_WEB_DATA_DIR` at a scratch folder, then `python engine\run.py now`.
5. Only then register the task.
