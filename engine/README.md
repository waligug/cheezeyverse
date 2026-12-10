# engine

Python 3.12 sim runner. Standard library only for the codec and export packages.

## cv/codec

Reads and edits FBPB3 `league.dat` saves. `LeagueDat.open(path)`, `.players`, `.teams()`, `.set()`,
`.swap_teams()`, `.release()`, `.sign()`, `.rename()`, `.dress()`, `.save(backup_dir)`.

- `records.py` finds player records, `ids.py` recovers player ids, `teams.py` finds rosters, lineups and depth charts.
- Every id carries an `id_source`. Ids marked `inferred` were guessed from a gap and signing them is refused.
- Depth and lineup writes on a 20-team save are refused unless inside `rehearsed_writes()`. `swap_identity()` trades
  names, bio and ratings between two records without touching rosters, for that save.
- `save()` writes a temp file, re-parses it, checks every value, then replaces the original (with a timestamped backup).

## cv/export

Builds `web/data` JSON from FBPB3 HTML Output folders plus optional codec snapshots.

    python -m cv.export <html_folder> <league_key> <out_dir> <state_dir> [--teams-csv universe/teams.csv]

Player ids live in `<state_dir>/player_ids.json`. Full player pages go to friends, regular starters
(starts at least half of the team's games), all-league and award winners, and the top 50 by per-game efficiency.

## cv/runner, cv/season, cv/store, cv/adapters

`python engine/run.py daily` runs the journaled day: backup, roster guard, apply pending changes (destination leagues
first), sim, save, roster guard, HTML export, record, export, notify, publish. Friends are found in the saves and the
HTML by their FBPB3 id, never by name alone. `cv/season` holds the rules on a plain universe dict, `cv/store` the key/value stores and
the REST gateway to the `cv2_*` tables, and `cv/adapters` connects them to the saves and the site (defaults in
`cv/config.py`). `python engine/run.py watch` honours the admin switches in `cv2_settings`.

## cv/zengm (CV_ENGINE=zengm)

ZenGM's game sim in place of FBPB3. The universe holds every roster (friends and CPU), so moves between leagues
are just universe edits. Each league keeps its season in `<CV_DATA_DIR>/world/<save>/world.json` (schedule, results,
box scores, totals, playoffs, awards). A sim day sends that day's games to the private runner
(`node $CV_SIM_DIR/dist/run.mjs`, repo waligug/cheezeyverse-sim, never in this public repo) with a per-game seed,
so a retry replays the same games. `export_html()` writes `html/source.json` in the shape `cv.export` reads from
FBPB3's HTML, so the feed, exporter, site and bot are unchanged.

- `world.py` schedule + standings, `playoffs.py` bracket, `awards.py` weekly + season awards, `mapping.py` our
  ratings and sliders to ZenGM ratings and tendencies, `game.py` the driver, `source.py` the export shape.
- Rules per league in `world.RULES` (quarter length, round robins, playoff size, series lengths); override with
  `CV_ZENGM_RULES_PREP='{"round_robins": 3}'` and so on.
- Friends play under their seat id (`save.fid`); the driver keeps 4 open seats per team. CPU ids start at 100000.
- The first universe still copies rosters from the FBPB3 saves in `CV_DOCS_DIR` once.

## Tests

    python engine/tests/test_codec_synthetic.py
    python engine/tests/test_export_html.py
    python engine/tests/test_export_site.py
    python engine/tests/test_e2e_fake_game.py
    python engine/tests/test_e2e_codec_saves.py
    python engine/tests/test_adapter_savewriter.py
    python db/tests/run_engine.py
    CV_TEST_SAVE=path/to/league.dat python engine/tests/test_codec_parity.py
    CV_SIM_DIR=path/to/cheezeyverse-sim python engine/tests/test_zengm.py
