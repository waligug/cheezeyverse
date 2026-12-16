-- Your Summer: the offseason is one sim, so a friend plays his summer one choice at a time in the day before it.
-- Each pick is saved in cv2_players.summer_run with a roll made here. The engine replays exactly those picks.
-- Replaces the old plan form (summer_plan, cv2_set_summer). One transaction; safe to run again.

begin;

alter table public.cv2_players add column if not exists summer_run jsonb;

drop function if exists public.cv2_set_summer(jsonb, uuid);

drop function if exists public.cv2_summer_step(int, text, uuid);

drop function if exists public.cv2_summer_step(int, text, bigint, int, int, uuid);

drop function if exists public.cv2_summer_step(int, text, bigint, int, int, uuid, int);

-- What this build of the engine settles: content version, replay rules revision, content numbers (math), what the replay
-- pays and the training focus map. content/summer_check.py keeps it equal to content/summer.json, both replays and
-- game/training.json. A run stores it at its first pick and the page sends it with every pick, so a pick from another
-- build is refused and nothing deployed later can reprice a run silently.
create or replace function public.cv2_summer_build() returns jsonb
language sql immutable set search_path = public as $fn$
  select '{"version": 2, "rules": 2, "math": "a12bedcd5c121e89", "replay": "14523bdb25317e10", "focus": {"shooting": ["3pShot", "JumpShot", "FtShot"], "finishing": ["InsideScoring", "Jumping"], "handles": ["Handling", "Quickness"], "passing": ["Passing", "Handling"], "perimeter_d": ["PerimeterDefense", "Stealing"], "post_d": ["PostDefense", "Blocking", "Strength"], "rebounding": ["OReb", "DReb"], "athleticism": ["Quickness", "Jumping", "Stamina"]}}'::jsonb
$fn$;

create or replace function public.cv2_summer_step(step int, choice text, expected_sim bigint, expected_season int,
    content_version int default null, for_player uuid default null, summer_age int default null, summer_build text default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  n int := step;
  pick text := choice;
  pl public.cv2_players;
  nxt public.cv2_sims;
  run jsonb;
  made int;
  build jsonb := public.cv2_summer_build();
  focus text;
begin
  pl := public.cv2_my_player(for_player);
  if pl.status <> 'active' then raise exception 'You need a team before you can play a summer.'; end if;
  if expected_sim is null or expected_season is null then raise exception 'Reload the page and try again.'; end if;
  -- the lock keeps the runner from claiming this sim until the pick is saved; a claimed sim fails the recheck
  select * into nxt from public.cv2_sims where id = expected_sim for update;
  if not found or nxt.status <> 'scheduled' or nxt.kind <> 'offseason'
      or exists (select 1 from public.cv2_sims s where s.status = 'scheduled' and s.id < nxt.id) then
    raise exception 'Your summer opens when the offseason sim is next.'; end if;
  if nxt.season <> expected_season then raise exception 'Reload the page and try again.'; end if;
  if exists (select 1 from public.cv2_sims s where s.status = 'running') then
    raise exception 'A sim is running. Try again once it finishes.'; end if;
  if nxt.scheduled_at is null then raise exception 'The offseason sim has no start time yet. Try again soon.'; end if;
  -- the clock now, not now(): that is when this transaction began, maybe before it waited for the lock
  if nxt.scheduled_at <= clock_timestamp() then raise exception 'The sim is about to run. Your summer is locked in.'; end if;
  run := pl.summer_run;
  if run is null or jsonb_typeof(run) <> 'object' or (run ->> 'season') is distinct from nxt.season::text
      or jsonb_typeof(run -> 'picks') is distinct from 'array' then
    run := jsonb_build_object('season', nxt.season, 'picks', '[]'::jsonb);
  elsif jsonb_typeof(run -> 'sim_id') = 'number' and (run ->> 'sim_id')::bigint <> nxt.id then
    -- the offseason sim his run started on was replaced. One that ran settled this summer already.
    if exists (select 1 from public.cv2_sims s where s.id = (run ->> 'sim_id')::bigint and s.status = 'done') then
      raise exception 'This summer was already played by the last offseason sim.'; end if;
    run := run || jsonb_build_object('sim_id', nxt.id, 'carried_from', coalesce(run -> 'carried_from', run -> 'sim_id'));
  end if;
  made := jsonb_array_length(run -> 'picks');
  if n is null or n < made then raise exception 'That choice is already made.'; end if;
  if made >= 10 then raise exception 'Your summer is already played.'; end if;
  if n > made then raise exception 'Make the choices in order.'; end if;
  if pick is null or length(pick) < 1 or length(pick) > 24 then raise exception 'Pick one of the choices.'; end if;
  -- every pick comes from the build this database settles, version included (a page left open across a deploy reloads first)
  if summer_build is distinct from concat_ws('.', build ->> 'version', build ->> 'rules', build ->> 'math', build ->> 'replay')
      or content_version is distinct from (build ->> 'version')::int then
    raise exception 'Your summer got an update. Reload the page and try again.'; end if;
  -- a run started under another build keeps what it has: a new pick would be priced by a different game
  if made > 0 and ((run -> 'version') is distinct from (build -> 'version') or (run -> 'rules') is distinct from (build -> 'rules')
      or (run -> 'math') is distinct from (build -> 'math') or (run -> 'replay') is distinct from (build -> 'replay')) then
    raise exception 'Your summer started on an older version of the game, so it takes no new picks. The sim settles the ones you saved.'; end if;
  if made = 0 then  -- freeze what the replay needs that could change later in the window
    focus := coalesce((select w.training_focus from public.cv2_player_week w where w.player_id = pl.id and w.sim_id = nxt.id), pl.last_focus);
    run := run || jsonb_build_object('sim_id', nxt.id, 'level', pl.level, 'ratings', pl.ratings, 'version', content_version,
      'rules', build -> 'rules', 'math', build -> 'math', 'replay', build -> 'replay', 'age', case when summer_age between 10 and 60 then summer_age end,
      'focus', focus, 'focus_ratings', build -> 'focus' -> focus);
  end if;
  run := jsonb_set(run, '{picks}', (run -> 'picks') || jsonb_build_array(jsonb_build_object('c', pick, 'r', floor(random() * 1000000)::int)));
  update public.cv2_players set summer_run = run where id = pl.id;
  return run;
end;
$fn$;

alter table public.cv2_players drop column if exists summer_plan;

revoke all on function public.cv2_summer_build() from public, anon, authenticated;
grant execute on function public.cv2_summer_build() to service_role;

do $do$
declare f record;
begin
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname = 'cv2_summer_step' loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
    execute format('grant execute on function %s to authenticated', f.sig);
  end loop;
end
$do$;

commit;
