-- Cheezeyverse v2: transfer, portal and trade requests (2026-12-16). Run after 2026-12-15-multi.sql.
-- Safe to run on the live database and safe to run again. Everything stays off until moves_enabled is true:
--   update public.cv2_settings set value = 'true' where key = 'moves_enabled';

-- 1. Columns, tables and settings

alter table public.cv2_players add column if not exists move_eligible boolean not null default false;
alter table public.cv2_players add column if not exists move_watch jsonb not null default '{}'::jsonb;

create table if not exists public.cv2_move_requests (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  season int not null,
  level text not null check (level in ('prep','college','pro')),
  kind text not null check (kind in ('transfer','portal','trade')),
  status text not null default 'open' check (status in ('open','offered','moved','stayed','withdrawn')),
  prefs jsonb not null default '[]'::jsonb,
  pick text,
  cost jsonb not null default '{}'::jsonb,
  filed_sim_id bigint references public.cv2_sims(id) on delete set null,
  result jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (player_id, season)
);

create table if not exists public.cv2_transfer_offers (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  request_id bigint not null references public.cv2_move_requests(id) on delete cascade,
  season int not null,
  team text not null,
  kind text not null,
  sim_id bigint references public.cv2_sims(id) on delete set null,
  details jsonb not null default '{}'::jsonb,
  rank int,
  status text not null default 'offered' check (status in ('offered','picked','declined','expired')),
  picked_at timestamptz,
  created_at timestamptz not null default now(),
  unique (player_id, season, team)
);
create index if not exists cv2_transfer_offers_request_idx on public.cv2_transfer_offers (request_id);

insert into public.cv2_settings (key, value) values
  ('moves_enabled', 'false'),
  ('move_cost', '{"fans":30,"mood":3}')
on conflict (key) do nothing;

-- 2. Functions

create or replace function public.cv2_moves_open() returns boolean
language sql stable security definer set search_path = public as $fn$
  select coalesce((public.cv2_setting('moves_enabled') #>> '{}')::boolean, false)
$fn$;

create or replace function public.cv2_move_sim_check(nxt public.cv2_sims) returns void
language plpgsql stable as $fn$
begin
  if nxt.id is not null and nxt.scheduled_at is not null and nxt.scheduled_at <= now() then
    raise exception 'The sim is about to run. Try again once it finishes.'; end if;
  if exists (select 1 from public.cv2_sims where status = 'running') then
    raise exception 'A sim is running. Try again once it finishes.'; end if;
end;
$fn$;

create or replace function public.cv2_request_move(prefs jsonb default null, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  want jsonb := coalesce(prefs, '[]'::jsonb);
  price jsonb := coalesce(public.cv2_setting('move_cost'), '{"fans":30,"mood":3}'::jsonb);
  pl public.cv2_players;
  nxt public.cv2_sims;
  req public.cv2_move_requests;
  ask text; fans_off int; mood_off int;
begin
  if not public.cv2_moves_open() then raise exception 'Transfers are not open yet.'; end if;
  pl := public.cv2_my_player(for_player);
  if pl.status <> 'active' then raise exception 'You need a team before you can ask to leave one.'; end if;
  if jsonb_typeof(want) <> 'array' or jsonb_array_length(want) > 3
      or exists (select 1 from jsonb_array_elements(want) e where jsonb_typeof(e) <> 'string') then
    raise exception 'Preferences must be a list of up to 3 teams.'; end if;
  select * into nxt from public.cv2_sims where status = 'scheduled' order by id limit 1;
  if not found or nxt.kind not in ('regular','playoff') then
    raise exception 'You can ask during the season. Moves happen in the offseason.'; end if;
  perform public.cv2_move_sim_check(nxt);
  if exists (select 1 from public.cv2_move_requests r where r.player_id = pl.id and r.season = nxt.season) then
    raise exception 'You already asked this season. One ask per season.'; end if;
  if pl.level <> 'pro' and exists (select 1 from public.cv2_move_requests r
      where r.player_id = pl.id and r.level = pl.level and r.status = 'moved') then
    raise exception 'You already moved once at this level.'; end if;
  if pl.level = 'college' and pl.declare_early then
    raise exception 'You declared for the draft, so the portal is closed to you.'; end if;
  if not pl.move_eligible then
    raise exception 'You can ask once you are outside the top 8 in minutes and under 14 a game for 3 straight healthy sims.'; end if;
  ask := case pl.level when 'prep' then 'transfer' when 'college' then 'portal' else 'trade' end;
  fans_off := least(pl.fans, coalesce((price ->> 'fans')::int, 30));
  mood_off := least(pl.mood, coalesce((price ->> 'mood')::int, 3));
  update public.cv2_players set fans = fans - fans_off, mood = mood - mood_off, move_eligible = false where id = pl.id;
  insert into public.cv2_move_requests (player_id, season, level, kind, prefs, cost, filed_sim_id)
  values (pl.id, nxt.season, pl.level, ask, want, jsonb_build_object('fans', fans_off, 'mood', mood_off), nxt.id)
  returning * into req;
  return to_jsonb(req);
end;
$fn$;

create or replace function public.cv2_withdraw_move(for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  req public.cv2_move_requests;
begin
  pl := public.cv2_my_player(for_player);
  select * into req from public.cv2_move_requests r where r.player_id = pl.id and r.status in ('open','offered')
    order by r.id desc limit 1 for update;
  if not found then raise exception 'You have no open request to pull back.'; end if;
  perform public.cv2_move_sim_check((select s from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1));
  update public.cv2_move_requests set status = 'withdrawn', updated_at = now() where id = req.id;
  update public.cv2_transfer_offers set status = 'declined' where request_id = req.id and status in ('offered','picked');
  return jsonb_build_object('request_id', req.id, 'status', 'withdrawn', 'refund', 0);
end;
$fn$;

create or replace function public.cv2_pick_transfer(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_transfer_offers;
  req public.cv2_move_requests;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_transfer_offers t where t.id = oid and t.player_id = pl.id for update;
  if not found then raise exception 'That offer is not yours.'; end if;
  select * into req from public.cv2_move_requests r where r.id = o.request_id for update;
  if req.status <> 'offered' or o.status not in ('offered','picked') then raise exception 'That offer is no longer open.'; end if;
  if req.kind = 'trade' then raise exception 'Pro teams make the call. Rank them instead.'; end if;
  perform public.cv2_move_sim_check((select s from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1));
  update public.cv2_transfer_offers set status = 'offered', picked_at = null
    where request_id = req.id and status = 'picked' and id <> o.id;
  update public.cv2_transfer_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_move_requests set pick = o.team, updated_at = now() where id = req.id;
  return jsonb_build_object('offer_id', o.id, 'team', o.team);
end;
$fn$;

create or replace function public.cv2_rank_trade(offer_ids bigint[], for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  ids bigint[] := coalesce(offer_ids, '{}');
  pl public.cv2_players;
  req public.cv2_move_requests;
  teams jsonb;
begin
  pl := public.cv2_my_player(for_player);
  select * into req from public.cv2_move_requests r where r.player_id = pl.id and r.status = 'offered' and r.kind = 'trade'
    order by r.id desc limit 1 for update;
  if not found then raise exception 'You have no trade request with teams to rank.'; end if;
  if cardinality(ids) > 3 or cardinality(ids) <> (select count(distinct x) from unnest(ids) x) then
    raise exception 'Rank up to 3 different teams.'; end if;
  if exists (select 1 from unnest(ids) x where not exists
      (select 1 from public.cv2_transfer_offers t where t.id = x and t.request_id = req.id)) then
    raise exception 'That offer is not yours.'; end if;
  perform public.cv2_move_sim_check((select s from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1));
  update public.cv2_transfer_offers set rank = null where request_id = req.id;
  update public.cv2_transfer_offers t set rank = x.n from unnest(ids) with ordinality x(id, n) where t.id = x.id;
  select coalesce(jsonb_agg(t.team order by x.n), '[]'::jsonb) into teams
    from unnest(ids) with ordinality x(id, n) join public.cv2_transfer_offers t on t.id = x.id;
  update public.cv2_move_requests set prefs = teams, updated_at = now() where id = req.id;
  return jsonb_build_object('request_id', req.id, 'prefs', teams);
end;
$fn$;

create or replace function public.cv2_my_move(for_player uuid default null) returns jsonb
language plpgsql stable security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  req public.cv2_move_requests;
begin
  select * into pl from public.cv2_players where profile_id = uid and (id = for_player or for_player is null)
    order by (status in ('pending','active')) desc, created_at desc limit 1;
  if not found then raise exception 'That player is not yours.'; end if;
  select * into req from public.cv2_move_requests r where r.player_id = pl.id order by r.id desc limit 1;
  return jsonb_build_object(
    'player_id', pl.id,
    'enabled', public.cv2_moves_open(),
    'cost', coalesce(public.cv2_setting('move_cost'), '{"fans":30,"mood":3}'::jsonb),
    'eligible', pl.move_eligible,
    'watch', pl.move_watch,
    'request', case when req.id is null then null else to_jsonb(req) end,
    'offers', coalesce((select jsonb_agg(to_jsonb(o) order by o.rank nulls last, (o.details ->> 'score')::numeric desc nulls last, o.id)
        from public.cv2_transfer_offers o where o.request_id = req.id), '[]'::jsonb));
end;
$fn$;

-- 3. Grants and row security

grant select (move_eligible, move_watch) on public.cv2_players to anon, authenticated;

do $do$
declare t text; f record;
begin
  for t in select unnest(array['cv2_move_requests','cv2_transfer_offers']) loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant all on public.%I to service_role', t);
    execute format('grant select on public.%I to authenticated', t);
    execute format('drop policy if exists %I on public.%I', t || '_own', t);
    execute format('create policy %I on public.%I for select to authenticated using (player_id in (select public.cv2_my_player_ids()))', t || '_own', t);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_moves_open','cv2_move_sim_check','cv2_request_move','cv2_withdraw_move',
        'cv2_pick_transfer','cv2_rank_trade','cv2_my_move') loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_request_move','cv2_withdraw_move','cv2_pick_transfer','cv2_rank_trade','cv2_my_move') loop
    execute format('grant execute on function %s to authenticated', f.sig);
  end loop;
end
$do$;

grant usage, select on all sequences in schema public to service_role;
