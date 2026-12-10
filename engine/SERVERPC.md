# SERVERPC: running the daily sim

SERVERPC is the Windows box with FBPB3, the dummy-plug display (1920x1080) and a logged-in desktop.
Everything here runs as that logged-in user. Never as a service: the game is driven with real mouse
clicks and a service has no desktop.

## One-time setup

```
git clone <repo> C:\claude\cheezeyverse
cd C:\claude\cheezeyverse
python -m pip install pywinauto pywin32 pillow psutil winrt-Windows.Media.Ocr winrt-Windows.Globalization winrt-Windows.Graphics.Imaging winrt-Windows.Foundation winrt-Windows.Foundation.Collections tzdata
```

The PC may stay on Mountain time. The engine never reads the Windows zone: it decides "is it time" and "did
today's run happen" from `America/Chicago` through `zoneinfo`, which needs the `tzdata` package on Windows
(installed above).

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
| `CV_PRESEASON_DAYS_<LEAGUE>`, `CV_REGULAR_DAYS_<LEAGUE>` (`PREP`, `COLLEGE`, `PRO`) | per-league fallback lengths, used when the league's own schedule cannot be read. `CV_PRESEASON_DAYS` and `CV_REGULAR_DAYS` set all three | preseason 14, regular 172 for every league (measured on all three) |
| `CV_PLAYOFF_DAYS`, `CV_OFFSEASON_DAYS` | planned length of the playoff and offseason sims (the driver sims until END SEASON, whatever this says). Set `CV_PLAYOFF_DAYS=58` (measured) | 14, 14 |
| `CV_TZ`, `CV_RUN_HOUR` | run clock zone and hour | `America/Chicago`, 19 |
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

## Schedule it (19:00 Chicago = 18:00 Mountain, daily)

19:00 Central is 18:00 Mountain all year (both zones change on the same dates). Two ways to fire the run; use
one, not both.

Preferred, `run.py watch` owns the schedule. Run it as the logged-in user at logon (it polls the admin page
every minute and also starts the daily run the first minute the Chicago clock reads 19:00 or later, once per
Chicago day, skipping a day that already succeeded and respecting `PAUSED`). The Windows time zone does not matter:

```
schtasks /Create /TN "Cheezeyverse Watch" /TR "C:\claude\cheezeyverse\engine\scripts\run_daily.cmd watch" /SC ONLOGON /RU "%USERDOMAIN%\%USERNAME%" /IT /F
```

A failed daily run is not retried by `watch` the same day; fix it and run `run.py daily` (it resumes the journal).

Or Task Scheduler alone, firing on the PC clock, which is Mountain:

```
schtasks /Create /TN "Cheezeyverse Daily Sim" /TR "C:\claude\cheezeyverse\engine\scripts\run_daily.cmd daily" /SC DAILY /ST 18:00 /RU "%USERDOMAIN%\%USERNAME%" /IT /F
```

or `powershell -ExecutionPolicy Bypass -File engine\scripts\register_task.ps1` (18:00 local, warns when the PC
is not on Mountain time). `daily` itself only skips a day that already ran, by the Chicago date.

`/IT` makes it run only while that user is logged in, which is what we want. Check it with
`schtasks /Query /TN "Cheezeyverse Daily Sim" /V /FO LIST`, run it now with
`schtasks /Run /TN "Cheezeyverse Daily Sim"`. Output goes to `var\logs\runner.log`.

## Season calendar

Measured on copies of all three saves (2060): the calendar is the same for prep, college and pro.

| Phase | Days | How the engine sims it | Time |
|---|---|---|---|
| Preseason | day 1 to 15 (14 days) | SIM PRESEASON, one click | ~10 s |
| Regular season | day 15 to 187 (172 days) | SIM DAY, up to 14 a sim, the last sim clipped to day 187 | ~1.3 s a day |
| Playoffs | day 187 to 245 (58 SIM DAY clicks) | SIM DAY until END SEASON shows | ~75 s |
| Offseason | from day 245 | the league's step list (below) | prep and college ~69 s, pro ~131 s |

Playoffs are 8 teams, 3 rounds. Prep plays single games then a best-of-3 final (champion on day 193 or 195),
college plays single games only (champion on day 191), pro plays best-of-5 then best-of-7 twice (champion on
day 211 to 215). The offseason buttons appear on day 245 in every league; days with no game still cost a SIM DAY
click. SIM TO PLAYOFFS lands exactly on day 187 (prep 38 s, college 60 s, pro 75 s) but the runner does not use it.
The driver stops the playoffs on END SEASON being read, not on the count (ceiling 70 clicks).

Each league has its own phase and day. The runner reads the day a save sits on (`league.dat`) and the end of the
regular season from the league's `html\schedule.htm` (first playoff day, or the day after the last regular game
when playoff games are not listed yet). When the schedule cannot be read the measured calendar above fills in,
then the per-league settings. A regular sim is up to 14 days and the last one is clipped to the days left, so a
league never sims into its playoffs by accident. The season goes to the offseason when all three leagues have a
champion. SIM MONTH is never used: it crosses the season end.

Offseason steps, each clicked only after its button reads its label (a different label stops the run, nothing
clicked):

- prep, college: END SEASON, OFFSEASON, HIRE STAFF, TRAINING CAMPS
- pro: END SEASON, OFFSEASON, HIRE STAFF, FREE AGENCY, TRAINING CAMPS (FREE AGENCY sits on TRAINING CAMPS' pixel)

## When a sim is finished

SIM PRESEASON, SIM MONTH and SIM TO PLAYOFFS: about 1.3 s after the click the button at (910,651) changes to STOP
SIMMING (OCR reads `STOPSIMWNG`, matched on the prefix `STOPSIM`), the date box (775,247)-(935,268) changes every
0.5 to 1 s, and FBPB3 uses about one CPU core. No popup ever appears. The driver calls the sim finished only when
all three hold:

1. the button at (910,651) no longer starts with STOPSIM,
2. the date box has not changed for 2.5 s,
3. FBPB3 has used under 0.15 core for 2 s.

The sim must show it started (STOP SIMMING or a date change) within 10 s, and must finish inside its ceiling
(preseason 180 s, SIM MONTH 300 s, SIM TO PLAYOFFS 600 s). Either failure raises loudly and clicks nothing more.

SIM DAY: the date changes once, about 1.3 s after the click (worst seen 1.94 s). Done when the date changed, the
box settled, and FBPB3 used under 0.15 core for 0.5 s (ceiling 15 s, else it fails loudly). Offseason steps also
wait for 1 s of idle CPU after the stage text changes.

Every click first reads the button at (910,651) and is refused while it says STOP SIMMING: a click there stops the
sim. All polling uses cheap BitBlt grabs. PrintWindow forces FBPB3 to repaint and keeps it near 0.3 core, so a
poller using it would never see the game idle; it is only used for one-off confirmations. CPU is read with psutil
(`pip install psutil`, above).

A failed sim is retried once from the prepared copy (the game is killed first), then a `sim_failed` event goes to
#ops. A league whose save is already recorded is never simmed again.

The PC clock is Mountain; the engine schedules in Chicago and does not care.

## Running by hand

```
python engine\run.py status      what is going on (lock, journal, last run, pause)
python engine\run.py daily       what the task runs; does nothing if today already ran
python engine\run.py now         run a step now, even if today already ran
python engine\run.py preseason   sim the preseason in one go (refuses if the calendar says otherwise)
python engine\run.py backup      copy the three saves into var\backups
python engine\run.py rehearse --sims N   N test runs on save COPIES (see the test plan below)
python engine\run.py pause       stop daily runs      (resume lifts it)
python engine\run.py watch       every minute: admin page switches (sims_paused, run_now_requested) and the 19:00 Chicago daily run; --once for one check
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

## Next server round: full daily-run test on the copies

The copies `CV_Test` (prep), `CV_TestCollege` and `CV_TestPro` all sit on day 245 of 2060, offseason buttons
showing. Each must have been saved once in the game so it has its own `saveinfo.dat` time. Keep a zipped copy of
the three folders before starting so the test can be repeated.

`run.py rehearse` is the real daily run (backup, sim, save, HTML export, journal, retry) with the season replaced
by one that reads each league's next step from the day its save sits on. It writes nothing to Supabase, applies
no player changes, does not publish, and refuses live save names and the live `var` folder.

1. Close FBPB3. `python -m pip install psutil`. Pull the branch.
2. `python engine\tests\test_driver_simwatch.py` and the rest of `engine\tests`: all print `ok`.
3. In a fresh `cmd`:
   ```
   set CV_LEAGUES=prep:CV_Test,college:CV_TestCollege,pro:CV_TestPro
   set CV_DATA_DIR=C:\claude\rehearsal
   set CV_WEB_DATA_DIR=C:\claude\rehearsal\web-data
   set CV_PUBLISH=0
   ```
4. `python engine\run.py rehearse --sims 1`: the offseason. Expect prep and college END SEASON, OFFSEASON,
   HIRE STAFF, TRAINING CAMPS and pro with FREE AGENCY as well; about 69 s and 131 s. Each league's day after
   is printed (`day_after`). Look at the Hot Seat: SIM PRESEASON showing.
5. `python engine\run.py rehearse --sims 1`: the preseason. Log line `preseason simmed in ...s`; about 10 s
   plus the finish rule (about 4.5 s). Every league on day 15.
6. `python engine\run.py rehearse --sims 3`: three 14-day regular sims, days 15, 29, 43, 57. Time each league;
   about 14 x 1.3 s plus the idle checks.
7. To reach the playoffs quickly, sim the copies to day 187 by hand in the game, save each, then
   `python engine\run.py rehearse --sims 1` (the playoffs, 58 clicks, until END SEASON) and once more (the
   offseason). Or carry on from day 57 with `--sims 10` (nine 14-day sims, then one clipped to 4 days ends on
   day 187), then `--sims 2` for the playoffs and the offseason.
8. During any multi-day sim, click nothing yourself. Watch Task Manager: FBPB3 near one core while simming, near 0
   after; if it never drops under 0.15 core when idle the finish rule needs a new threshold, so note the idle value.

Record, per step and league: seconds (from the log or `C:\claude\rehearsal\rehearsal.json`), day before and
after, whether any step failed or was retried (the console output and `C:\claude\rehearsal\events.jsonl`), and
FBPB3's idle CPU.

To verify on the server:

- idle FBPB3 CPU with the Hot Seat open and only BitBlt polling stays under 0.15 core,
- the button at (910,651) reads `STOPSIM...` while SIM PRESEASON runs (the probe prints `saw_stop_simming`):
  `python engine\run.py probe click --save CV_Test --target sim_preseason_or_hire_staff` on a copy in preseason,
- pro shows FREE AGENCY after HIRE STAFF, and college and prep go straight to TRAINING CAMPS,
- the day each save is on after TRAINING CAMPS (1 of 2061, or still 245); the rehearsal handles both,
- the click guard: a manual `probe click` of `sim_to_playoffs_or_training_camps` on a regular-season copy reports
  `finished: true`, and nothing was clicked while STOP SIMMING showed.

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
