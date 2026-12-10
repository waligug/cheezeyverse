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
`last_focus`. `declare_early` is set by the player through `cv2_declare_early(declare_flag)`, only for college players
while the next scheduled sim is the offseason sim. The engine reads it into `uni["declares"]` and clears it in the offseason.
