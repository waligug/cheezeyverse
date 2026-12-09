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
