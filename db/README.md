# Cheezeyverse v2 database

Supabase Postgres. Every object is prefixed `cv2_` so it can live next to v1.

Apply in the SQL editor, in this order. All files are safe to run again.

1. `schema.sql` tables and default settings
2. `functions.sql` auth trigger and RPCs
3. `policies.sql` RLS, grants
4. `seed_tree.sql`, made by `python3 db/seed_tree.py` (reads `game/tree.json`, and `game/training.json` if present)

Re-run step 4 whenever `game/tree.json` changes. Nodes that disappear are marked inactive, not deleted.

Tests need local Postgres 16 and `pip install "psycopg[binary]"`:

    python3 db/tests/run.py              # uses game/tree.json if it exists
    python3 db/tests/run.py --fixture    # uses db/tests/tree_fixture.json

The engine uses the service role key and writes tables directly. The site uses the anon key and calls the `cv2_*` RPCs.

## Engine tables and functions

5. `engine.sql` (after the seed): the engine's own `cv2_engine_state` and `cv2_run_journal` key/value tables, unique
   indexes that make its writes safe to repeat, `cv2_ledger_once`, `cv2_news_once`, the slider range trigger and the
   `sims_paused` / `run_now_requested` settings. Safe to run again. Apply it after `policies.sql` and re-apply it
   whenever `policies.sql` changes (that file revokes function grants on every run).

    python3 db/tests/run_engine.py       # applies everything above and runs the engine's gateway against it

Slider ranges: a `slider_range` node opens the second step on its own side only (+1 opens +2, -1 opens -2).
`cv2_players.slider_ranges` holds the widest open step per style (1 or 2) for validation; the trigger in `engine.sql`
recomputes it from owned nodes so a negative node cannot shrink it. The engine tracks each side and clamps the
slider it applies, so a player who only owns a +1 node gets -1 at most whatever the site let him pick.
