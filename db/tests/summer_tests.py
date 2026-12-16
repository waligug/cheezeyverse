"""Summer step checks against Postgres (moved from the summer agent's scratch script). Needs CV_TEST_DSN; uses its own
database, cv_summer. Run: python db/tests/summer_tests.py"""
import os
import sys
from pathlib import Path

import psycopg

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run  # noqa: E402

dsn = os.environ["CV_TEST_DSN"]
admin = psycopg.connect(dsn, autocommit=True)
admin.execute("drop database if exists cv_summer with (force)")
admin.execute("create database cv_summer")
admin.close()
conn = psycopg.connect(psycopg.conninfo.make_conninfo(dsn, dbname="cv_summer"), autocommit=True)
conn.execute((HERE / 'auth_stub.sql').read_text())
run.apply(conn, 'schema.sql', 'functions.sql', 'functions_windows.sql', 'policies.sql')
uid = '00000000-0000-0000-0000-0000000000aa'
q = conn.execute
q("insert into auth.users (id, email) values (%s, 's@x.com')", [uid])
q("insert into public.cv2_profiles (id, display_name) values (%s, 'S') on conflict do nothing", [uid])
pid = q("""insert into public.cv2_players (profile_id, first_name, last_name, jersey, position, height_in, weight, level, status, ratings, last_focus)
  values (%s, 'Sam', 'Summer', 3, 'PG', 74, 180, 'prep', 'active', '{"JumpShot": 50}', 'handles') returning id""", [uid]).fetchone()[0]
sid = q("insert into public.cv2_sims (season, kind, status, scheduled_at) values (2027, 'offseason', 'scheduled', now() + interval '1 hour') returning id").fetchone()[0]
print('build', q('select public.cv2_summer_build()').fetchone()[0]['version'], q('select public.cv2_summer_build()').fetchone()[0]['rules'])
B = q('select public.cv2_summer_build()').fetchone()[0]
KEY = f"{B['version']}.{B['rules']}.{B['math']}.{B['replay']}"
print('build key', KEY)
def step(n, version, build=KEY):
    run.as_user(conn, uid)
    try:
        return q('select public.cv2_summer_step(%s, %s, %s, %s, %s, %s, null, %s)', [n, 'family', sid, 2027, version, str(pid), build]).fetchone()[0]
    except psycopg.Error as e:
        return 'ERR ' + str(e).splitlines()[0]
    finally:
        run.as_admin(conn)
for v in (None, 999, 1):
    r = step(0, v)
    run.check(f'first pick with version {v} is refused', isinstance(r, str) and 'update' in r, r)
for b in (None, '2.2', '2.2.d8b861e8a57a7d69.5eb211eb2e7802a2'):
    r = step(0, 2, b)
    run.check(f'first pick from build {b} is refused with the reload message', isinstance(r, str) and 'Reload the page' in r, r)
r = step(0, 2)
run.check('first pick with the built version stores version, rules, math, replay and mapped focus', isinstance(r, dict) and r.get('version') == 2
          and r.get('rules') == 2 and r.get('math') == B['math'] and r.get('replay') == B['replay']
          and r.get('focus') == 'handles' and r.get('focus_ratings') == ['Handling', 'Quickness'], r)
r1 = step(1, 2, '2.2.d8b861e8a57a7d69.' + B['replay'])
run.check('a later pick from another build is refused too', isinstance(r1, str) and 'Reload the page' in r1, r1)
r9 = step(1, 999)
run.check('a later pick with the right key but version 999 is refused', isinstance(r9, str) and 'Reload the page' in r9, r9)
r2 = step(1, 2)
run.check('later picks keep what the first pick stored', isinstance(r2, dict) and r2.get('version') == 2 and len(r2['picks']) == 2, r2)
q("update public.cv2_players set summer_run = jsonb_set(summer_run, '{math}', '\"other\"') where id = %s", [pid])
r3 = step(2, 2)
run.check('a run stored under other math takes no new picks', isinstance(r3, str) and 'older version' in r3, r3)
q("update public.cv2_players set summer_run = jsonb_set(summer_run, '{math}', to_jsonb(%s::text)) where id = %s", [B['math'], pid])
mig = (run.DB / 'migrations' / '2026-12-17-summer.sql').read_text(encoding='utf-8')
for n in (1, 2):
    try:
        conn.execute(mig); run.check(f'the summer migration pastes cleanly, time {n}', True)
    except psycopg.Error as e:
        run.check(f'the summer migration pastes cleanly, time {n}', False, str(e).splitlines()[0])
r4 = step(2, 2)
run.check('after pasting twice the run takes its next pick', isinstance(r4, dict) and len(r4['picks']) == 3, r4)
run.as_user(conn, uid)
try:
    q('select public.cv2_summer_build()'); run.check('players cannot call the build function', False)
except psycopg.Error as e:
    run.check('players cannot call the build function', 'permission' in str(e).lower(), str(e))
run.as_admin(conn)
conn.close()
print(f"\n{run.RESULTS['ok']} passed, {run.RESULTS['fail']} failed")
sys.exit(1 if run.RESULTS['fail'] else 0)
