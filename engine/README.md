# engine

Python 3.12 sim runner. Standard library only for the codec and export packages.

## cv/codec

Reads and edits FBPB3 `league.dat` saves. `LeagueDat.open(path)`, `.players`, `.teams()`, `.set()`,
`.swap_teams()`, `.release()`, `.sign()`, `.rename()`, `.dress()`, `.save(backup_dir)`.

- `records.py` finds player records, `ids.py` recovers player ids, `teams.py` finds rosters, lineups and depth charts.
- Every id carries an `id_source`. Ids marked `inferred` were guessed from a gap and signing them is refused.
- Depth and lineup writes on a 20-team save are refused unless inside `rehearsed_writes()`.
- `save()` writes a temp file, re-parses it, checks every value, then replaces the original (with a timestamped backup).

## cv/export

Builds `web/data` JSON from FBPB3 HTML Output folders plus optional codec snapshots.

    python -m cv.export <html_folder> <league_key> <out_dir> <state_dir> [--teams-csv universe/teams.csv]

Player ids live in `<state_dir>/player_ids.json`. Full player pages go to friends, regular starters
(starts at least half of the team's games), all-league and award winners, and the top 50 by per-game efficiency.

## Tests

    python engine/tests/test_codec_synthetic.py
    python engine/tests/test_export_html.py
    python engine/tests/test_export_site.py
    CV_TEST_SAVE=path/to/league.dat python engine/tests/test_codec_parity.py
