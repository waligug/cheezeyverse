-- Cheezeyverse v2: fans from games, the fan log, brand deals (2026-12-16).
-- Runs after 2026-12-15-multi.sql. Safe to run twice and safe while the site and engine are running.
-- Nothing changes for players until the owner sets fans_v2_enabled to true.

-- 1. Tables, columns and settings

alter table public.cv2_players add column if not exists fan_split jsonb not null default '{}'::jsonb;

create table if not exists public.cv2_fan_log (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  sim_id bigint not null references public.cv2_sims(id) on delete cascade,
  season int,
  level text check (level in ('prep','college','pro')),
  team text,
  total int not null default 0,
  split jsonb not null default '{}'::jsonb,
  sources jsonb not null default '{}'::jsonb,
  moments jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  unique (player_id, sim_id)
);
alter table public.cv2_fan_log add column if not exists team text;
create index if not exists cv2_fan_log_player_idx on public.cv2_fan_log (player_id, sim_id);

create table if not exists public.cv2_brand_deals (
  id bigint generated always as identity primary key,
  key text not null unique,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  brand_id text not null,
  name text not null,
  blurb text,
  level text not null check (level in ('prep','college','pro')),
  tier int not null default 1 check (tier between 1 and 5),
  pay int not null check (pay between 0 and 20),
  sims int not null check (sims between 1 and 40),
  sims_left int not null,
  exposure int not null default 0,
  goal jsonb not null default '{}'::jsonb,
  status text not null default 'offered' check (status in ('offered','active','done','dropped','expired','passed')),
  offered_sim_id bigint references public.cv2_sims(id) on delete set null,
  expires_seq int,
  paid int not null default 0,
  goals_hit int not null default 0,
  drop_fans int,
  picked_at timestamptz,
  ended_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists cv2_brand_deals_player_idx on public.cv2_brand_deals (player_id, status);

insert into public.cv2_settings (key, value) values
  ('fans_v2_enabled', 'false'),
  ('brand_rules', '{"slots":{"prep":1,"college":1,"pro":2},"drop":{"pct":0.02,"min":5}}')
on conflict (key) do nothing;

-- 2. Functions

create or replace function public.cv2_fans_open() returns boolean
language sql stable security definer set search_path = public as $fn$
  select coalesce((public.cv2_setting('fans_v2_enabled') #>> '{}')::boolean, false)
$fn$;

create or replace function public.cv2_drop_cost(fans int) returns int
language sql stable security definer set search_path = public as $fn$
  select least(greatest(coalesce(fans, 0), 0), greatest(
    coalesce((public.cv2_setting('brand_rules') -> 'drop' ->> 'min')::int, 5),
    round(greatest(coalesce(fans, 0), 0) * coalesce((public.cv2_setting('brand_rules') -> 'drop' ->> 'pct')::numeric, 0.02))::int))
$fn$;

create or replace function public.cv2_pick_deal(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  oid bigint := offer_id;
  slots int;
  live int;
  pl public.cv2_players;
  d public.cv2_brand_deals;
  nxt public.cv2_sims;
begin
  if not public.cv2_fans_open() then raise exception 'Brand deals are not open yet.'; end if;
  pl := public.cv2_my_player(for_player);
  select * into d from public.cv2_brand_deals b where b.id = oid and b.player_id = pl.id for update;
  if not found then raise exception 'That offer is not yours.'; end if;
  if d.status <> 'offered' then raise exception 'That offer is no longer open.'; end if;
  select * into nxt from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1;
  if nxt.id is null or (d.expires_seq is not null and coalesce(nxt.seq, 0) > d.expires_seq) then
    raise exception 'That offer has expired.'; end if;
  if nxt.scheduled_at is not null and nxt.scheduled_at <= now() then
    raise exception 'The sim is about to run. Try again once it finishes.'; end if;
  if exists (select 1 from public.cv2_sims where status = 'running') then
    raise exception 'A sim is running. Try again once it finishes.'; end if;
  if d.level <> pl.level then raise exception 'That offer was for your old level.'; end if;
  slots := coalesce((public.cv2_setting('brand_rules') -> 'slots' ->> pl.level)::int, 1);
  select count(*) into live from public.cv2_brand_deals b where b.player_id = pl.id and b.status = 'active';
  if live >= slots then
    raise exception 'You already have % deal%. Drop one first.', live, case when live = 1 then '' else 's' end; end if;
  update public.cv2_brand_deals set status = 'active', picked_at = now(), sims_left = sims where id = d.id returning * into d;
  if live + 1 >= slots then
    update public.cv2_brand_deals set status = 'passed', ended_at = now() where player_id = pl.id and status = 'offered';
  end if;
  return to_jsonb(d);
end;
$fn$;

create or replace function public.cv2_drop_deal(deal_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  did bigint := deal_id;
  pl public.cv2_players;
  d public.cv2_brand_deals;
  cost int; n int; l int; h int;
  sp jsonb;
begin
  pl := public.cv2_my_player(for_player);
  select * into d from public.cv2_brand_deals b where b.id = did and b.player_id = pl.id for update;
  if not found then raise exception 'That deal is not yours.'; end if;
  if d.status <> 'active' then raise exception 'That deal is not active.'; end if;
  if exists (select 1 from public.cv2_sims where status = 'running') then
    raise exception 'A sim is running. Try again once it finishes.'; end if;
  cost := public.cv2_drop_cost(pl.fans);
  sp := coalesce(pl.fan_split, '{}'::jsonb);
  if sp ? 'national' then
    n := least(coalesce((sp ->> 'national')::int, 0), cost);
    l := least(coalesce((sp ->> 'local')::int, 0), cost - n);
    h := least(coalesce((sp ->> 'home')::int, 0), cost - n - l);
    sp := jsonb_build_object('home', coalesce((sp ->> 'home')::int, 0) - h, 'local', coalesce((sp ->> 'local')::int, 0) - l,
      'national', coalesce((sp ->> 'national')::int, 0) - n);
  end if;
  update public.cv2_players set fans = fans - cost, fan_split = sp where id = pl.id;
  update public.cv2_brand_deals set status = 'dropped', ended_at = now(), drop_fans = cost where id = d.id;
  return jsonb_build_object('deal_id', d.id, 'fans_lost', cost, 'fans', pl.fans - cost);
end;
$fn$;

create or replace function public.cv2_fans_page(public_id text) returns jsonb
language plpgsql stable security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  pid text := public_id;
  pl public.cv2_players;
  mine boolean;
  out jsonb;
begin
  select * into pl from public.cv2_players p
    where p.public_id = pid and (p.status <> 'pending' or p.profile_id = auth.uid());
  if not found then return null; end if;
  mine := auth.uid() is not null and pl.profile_id = auth.uid();
  out := jsonb_build_object(
    'player', jsonb_build_object('public_id', pl.public_id, 'first_name', pl.first_name, 'last_name', pl.last_name,
      'level', pl.level, 'team', pl.team, 'status', pl.status, 'fans', pl.fans, 'fan_split', pl.fan_split,
      'hometown', pl.hometown, 'avatar', pl.avatar, 'jersey', pl.jersey, 'position', pl.position,
      'height_in', pl.height_in, 'build', pl.build),
    'log', coalesce((select jsonb_agg(jsonb_build_object('sim_id', f.sim_id, 'season', f.season, 'level', f.level, 'team', f.team,
        'kind', s.kind, 'number', s.number, 'total', f.total, 'split', f.split, 'sources', f.sources, 'moments', f.moments)
        order by f.sim_id) from public.cv2_fan_log f left join public.cv2_sims s on s.id = f.sim_id
        where f.player_id = pl.id), '[]'::jsonb),
    'sponsors', coalesce((select jsonb_agg(jsonb_build_object('brand_id', b.brand_id, 'name', b.name, 'tier', b.tier)
        order by b.tier desc, b.id) from public.cv2_brand_deals b where b.player_id = pl.id and b.status = 'active'), '[]'::jsonb),
    'enabled', public.cv2_fans_open(),
    'owner', mine);
  if mine then
    out := out || jsonb_build_object(
      'id', pl.id,
      'drop_cost', public.cv2_drop_cost(pl.fans),
      'slots', coalesce((public.cv2_setting('brand_rules') -> 'slots' ->> pl.level)::int, 1),
      'next_seq', (select s.seq from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1),
      'deals', coalesce((select jsonb_agg(to_jsonb(b) order by b.id desc) from public.cv2_brand_deals b
        where b.player_id = pl.id and b.status <> 'offered'), '[]'::jsonb),
      'offers', coalesce((select jsonb_agg(to_jsonb(b) order by b.tier desc, b.id) from public.cv2_brand_deals b
        where b.player_id = pl.id and b.status = 'offered'), '[]'::jsonb));
  end if;
  return out;
end;
$fn$;

create or replace function public.cv2_fan_leaderboard(lvl text default null) returns jsonb
language sql stable security definer set search_path = public as $fn$
  select coalesce(jsonb_agg(row_to_json(x)::jsonb order by x.fans desc, x.public_id), '[]'::jsonb) from (
    select p.public_id, p.first_name, p.last_name, p.level, p.team, p.fans, p.fan_split, p.avatar, p.jersey,
      coalesce((select f.total - coalesce(lag_total, f.total) from (
        select f2.total, lag(f2.total) over (order by f2.sim_id) as lag_total from public.cv2_fan_log f2
        where f2.player_id = p.id order by f2.sim_id desc limit 1) f), 0) as last_gain
    from public.cv2_players p
    where p.status = 'active' and p.public_id is not null and (lvl is null or p.level = lvl)
  ) x
$fn$;

-- 3. Row level security and grants (policies.sql revokes everything on each run, so it carries these too)

alter table public.cv2_fan_log enable row level security;
alter table public.cv2_brand_deals enable row level security;
revoke all on public.cv2_fan_log, public.cv2_brand_deals from anon, authenticated;
grant all on public.cv2_fan_log, public.cv2_brand_deals to service_role;
grant select (fan_split) on public.cv2_players to anon, authenticated;
grant select on public.cv2_fan_log to anon, authenticated;
grant select on public.cv2_brand_deals to authenticated;
drop policy if exists cv2_fan_log_read on public.cv2_fan_log;
create policy cv2_fan_log_read on public.cv2_fan_log for select to anon, authenticated using (true);
drop policy if exists cv2_brand_deals_own on public.cv2_brand_deals;
create policy cv2_brand_deals_own on public.cv2_brand_deals for select to authenticated
  using (player_id in (select public.cv2_my_player_ids()));

do $do$
declare f record;
begin
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_fans_open','cv2_drop_cost','cv2_pick_deal','cv2_drop_deal',
        'cv2_fans_page','cv2_fan_leaderboard') loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_pick_deal','cv2_drop_deal','cv2_fans_page','cv2_fan_leaderboard',
        'cv2_fans_open','cv2_drop_cost') loop
    execute format('grant execute on function %s to authenticated', f.sig);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_fans_page','cv2_fan_leaderboard','cv2_fans_open') loop
    execute format('grant execute on function %s to anon', f.sig);
  end loop;
end
$do$;
