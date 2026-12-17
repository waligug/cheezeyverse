# Cheezeyverse v2 database

Supabase Postgres. Every object is prefixed `cv2_` so it can live next to v1.

Apply in the SQL editor, in this order. All files are safe to run again.

1. `schema.sql` tables and default settings
2. `functions.sql` auth trigger and RPCs
   `functions_windows.sql` the decision RPCs (week, cards, signings, draft call, transfers) and `cv2_me`, right after
   `functions_pacing.sql` pacing RPCs (`cv2_pin_trait`), right after `functions_windows.sql`
3. `policies.sql` RLS, grants
4. `seed_tree.sql`, made by `python3 db/seed_tree.py` (reads `game/tree.json`, and `game/training.json` if present)

Re-run step 4 whenever `game/tree.json` changes. Nodes that disappear are marked inactive, not deleted.

Live upgrades go through `migrations/`, oldest first. Each file is one paste in the SQL editor and safe to paste twice.
From the `v2` branch: `2026-12-17-summer.sql`, then `2026-12-18-windows.sql`. Pause the runner first.
Never paste an older migration after a newer one: older files carry older copies of the same functions.

Decision windows: every decision RPC share-locks the sim it is for, so the runner's claim (an update of that row) waits
for a decision in flight. Checks run after the lock against `clock_timestamp()`, and the clock again after the last lock.
Lock order everywhere: player row, then sim row, then the decision row. Respec takes the same lock when a sim is scheduled
and clamps that week's saved sliders; with no week open it goes ahead. `cv2_me` says `sim_running` and `now`. `cv2_set_week` takes `expected_sim` (the sim the page shows) and refuses a week for a sim
that already ran; a call without it (an old tab) is told to reload. The runner claims with `cv2_claim_sim` (the planned
id, season, kind, number, seq and time must still match, no other sim running, due by the database clock less
`p_early_seconds` unless `p_force`) and finishes with `cv2_finish_sim` (only its own running sim; a next sim with under
six hours left moves to `p_next_at`). Both are service role only and raise a bare code the runner reads. College and contract offers belong to one season (`season`, fixed once set); `cv2_me` returns only the
open season's offers, and a college offer without a sim is never shown or accepted.

Tests need local Postgres 16 and `pip install "psycopg[binary]"`:

    python3 db/tests/run.py              # uses game/tree.json if it exists
    python3 db/tests/run.py --fixture    # uses db/tests/tree_fixture.json
    CV_TEST_DSN=postgresql://postgres@localhost/postgres python3 db/tests/migrations_check.py
                                         # live v2 files + migrations twice must equal the current files

The engine uses the service role key and writes tables directly. The site uses the anon key and calls the `cv2_*` RPCs.

## Engine tables and functions

5. `engine.sql` (after the seed): the engine's own `cv2_engine_state` and `cv2_run_journal` key/value tables, unique
   indexes that make its writes safe to repeat, `cv2_ledger_once`, `cv2_news_once`, and the
   `sims_paused` / `run_now_requested` settings. Safe to run again. Apply it after `policies.sql` and re-apply it
   whenever `policies.sql` changes (that file revokes function grants on every run).

    python3 db/tests/run_engine.py       # applies everything above and runs the engine's gateway against it

Slider ranges: `cv2_players.slider_ranges` holds `{lo, hi}` per style, starting at -1/+1. A node with `slider_range` +1 opens
`hi` to +2 and -1 opens `lo` to -2. `cv2_slider_ranges(player_id)` computes them from owned nodes; `cv2_buy_node` and
`cv2_respec` both use it. Respec refunds and removes path, specialty and signature nodes (anything that is not a plain
core node) and keeps core nodes.

Player body columns: `height_target`, `growth` and `archetype2` come from `cv2_create_player`; `height_in` starts as the
height picked on the join page and the engine keeps it current as the player grows. The `archetype_ids` setting comes from
`game/archetypes.json` through `seed_tree.py`, so re-run step 4 when that file changes.

Engine-filled player columns: `ratings_prev` (ratings at the previous sim), `public_id` (the site id, `p_xxxxxxxx`) and
`last_focus`, `class_year`. `declare_early` is set by the player through `cv2_declare_early(declare_flag)`, only for
college players not known to be in year 1 (`cv2_me.can_declare`; an unknown year goes through, the engine's draft rule
decides) while the next scheduled sim is the offseason sim, and records that sim in `declare_sim_id` (moved to the
replacement if that sim fails). The engine reads the call only when that is the sim it claimed, and clears it after the
draft. A trigger keeps a call for a sim not yet claimed unless `cv2_declare_early` takes it back; to clear one by hand set
both `declare_early = false` and `declare_sim_id = null`. The database cannot tell a freshman whose year the engine has not
written yet; before the first draft window check that
`select id from cv2_players where level = 'college' and status in ('pending','active') and class_year is null` is empty.
