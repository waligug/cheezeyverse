create extension if not exists pgcrypto;

alter default privileges revoke execute on functions from public;
alter default privileges in schema public revoke execute on functions from anon, authenticated;

create table if not exists public.cv2_profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  discord_username text,
  display_name text,
  avatar_url text,
  created_at timestamptz not null default now()
);

create table if not exists public.cv2_sims (
  id bigint generated always as identity primary key,
  season int not null default 1,
  number int not null default 0,
  kind text not null default 'regular' check (kind in ('preseason','regular','playoff','offseason')),
  status text not null default 'scheduled' check (status in ('scheduled','running','done','failed')),
  scheduled_at timestamptz,
  started_at timestamptz,
  finished_at timestamptz,
  day_from date,
  day_to date,
  summary jsonb not null default '{}'::jsonb
);
create index if not exists cv2_sims_status_idx on public.cv2_sims (status, id);
do $do$
begin
  if (select count(*) from public.cv2_sims where status = 'scheduled') > 1 then
    raise notice 'Sims % are all scheduled. Keep one, mark the others failed, then run this again.',
      (select string_agg(id::text, ', ' order by id) from public.cv2_sims where status = 'scheduled');
  else
    create unique index if not exists cv2_sims_one_scheduled on public.cv2_sims ((status)) where status = 'scheduled';
  end if;
end
$do$;

create table if not exists public.cv2_settings (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists public.cv2_players (
  id uuid primary key default gen_random_uuid(),
  profile_id uuid not null references public.cv2_profiles(id) on delete cascade,
  first_name text not null,
  last_name text not null,
  jersey int not null check (jersey between 0 and 99),
  position text not null check (position in ('PG','SG','SF','PF','C')),
  height_in int not null,
  weight int not null,
  build text,
  avatar jsonb not null default '{}'::jsonb,
  answers jsonb not null default '{}'::jsonb,
  archetype text,
  level text not null default 'prep' check (level in ('prep','college','pro')),
  status text not null default 'pending' check (status in ('pending','active','retired')),
  team text,
  game_player_id text,
  ratings jsonb not null default '{}'::jsonb,
  sliders jsonb not null default '{}'::jsonb,
  slider_ranges jsonb not null default '{}'::jsonb,
  path text,
  specialty text,
  signature text,
  college_pick text,
  points int not null default 0 check (points >= 0),
  legacy_bonus int not null default 0,
  respec_until timestamptz,
  created_at timestamptz not null default now()
);
create unique index if not exists cv2_players_one_live_idx on public.cv2_players (profile_id) where status in ('pending','active');
create index if not exists cv2_players_team_idx on public.cv2_players (level, team);

create table if not exists public.cv2_tree_meta (
  kind text not null check (kind in ('path','specialty')),
  id text not null,
  path text,
  name text not null,
  blurb text,
  icon text,
  primary key (kind, id)
);

create table if not exists public.cv2_tree_nodes (
  id text primary key,
  kind text not null default 'node' check (kind in ('node','path','specialty','signature')),
  level text not null check (level in ('prep','college','pro')),
  path text,
  specialty text,
  name text not null,
  text text,
  cost int not null default 0 check (cost >= 0),
  requires text[] not null default '{}',
  excludes text[] not null default '{}',
  effects jsonb not null default '{}'::jsonb,
  active boolean not null default true,
  sort int not null default 0
);

alter table public.cv2_tree_nodes drop constraint if exists cv2_tree_nodes_kind_check;
alter table public.cv2_tree_nodes add constraint cv2_tree_nodes_kind_check check (kind in ('node','path','specialty','signature'));

create table if not exists public.cv2_player_nodes (
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  node_id text not null references public.cv2_tree_nodes(id),
  cost_paid int not null,
  bought_at timestamptz not null default now(),
  primary key (player_id, node_id)
);

alter table public.cv2_players add column if not exists ratings_prev jsonb not null default '{}'::jsonb;
alter table public.cv2_players add column if not exists public_id text;
alter table public.cv2_players add column if not exists last_focus text;
alter table public.cv2_players add column if not exists declare_early boolean not null default false;
alter table public.cv2_players add column if not exists declare_sim_id bigint references public.cv2_sims(id) on delete set null;
alter table public.cv2_players add column if not exists class_year int;  -- written by the engine; the draft call needs 2+
alter table public.cv2_players add column if not exists summer_run jsonb;
alter table public.cv2_players drop column if exists summer_plan;
alter table public.cv2_players add column if not exists height_target int;
alter table public.cv2_players add column if not exists growth text;
alter table public.cv2_players add column if not exists archetype2 text;
alter table public.cv2_players drop constraint if exists cv2_players_growth_check;
alter table public.cv2_players add constraint cv2_players_growth_check
  check (growth is null or growth in ('giants','normal','short','unknown'));
alter table public.cv2_players drop constraint if exists cv2_players_height_target_check;
alter table public.cv2_players add constraint cv2_players_height_target_check
  check (height_target is null or height_target between 62 and 90);
alter table public.cv2_players add column if not exists nationality text;
alter table public.cv2_players drop constraint if exists cv2_players_nationality_check;
alter table public.cv2_players add constraint cv2_players_nationality_check
  check (nationality is null or nationality ~ '^[A-Z]{2}$');
alter table public.cv2_players add column if not exists contract_pick jsonb;

create table if not exists public.cv2_contract_offers (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  season int not null,
  team text not null,
  salary bigint not null check (salary > 0),
  years int not null check (years between 1 and 5),
  sim_id bigint references public.cv2_sims(id),
  status text not null default 'offered' check (status in ('offered','picked','declined','expired')),
  picked_at timestamptz,
  created_at timestamptz not null default now(),
  unique (player_id, season, team)
);
create index if not exists cv2_contract_offers_player_idx on public.cv2_contract_offers (player_id, season);

create table if not exists public.cv2_challenge_offers (
  sim_id bigint not null references public.cv2_sims(id) on delete cascade,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  challenge_id text not null,
  tier text not null check (tier in ('easy','medium','hard')),
  text text not null,
  stat_check jsonb not null default '{}'::jsonb,
  primary key (sim_id, player_id, challenge_id)
);

create table if not exists public.cv2_player_week (
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  sim_id bigint not null references public.cv2_sims(id) on delete cascade,
  training_focus text,
  challenge_id text,
  sliders jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (player_id, sim_id)
);

create table if not exists public.cv2_challenge_results (
  sim_id bigint not null references public.cv2_sims(id) on delete cascade,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  challenge_id text not null,
  tier text,
  passed boolean not null,
  points int not null default 0,
  detail jsonb not null default '{}'::jsonb,
  primary key (sim_id, player_id, challenge_id)
);

create table if not exists public.cv2_choice_card_deals (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  card_id text not null,
  title text,
  body text,
  options jsonb not null,
  dealt_sim_id bigint references public.cv2_sims(id),
  deadline_sim_id bigint references public.cv2_sims(id),
  answer text,
  answered_at timestamptz,
  resolved boolean not null default false,
  resolved_at timestamptz,
  result jsonb
);
create index if not exists cv2_deals_player_idx on public.cv2_choice_card_deals (player_id, resolved);
alter table public.cv2_sims add column if not exists seq int;
alter table public.cv2_choice_card_deals add column if not exists deadline_seq int;

create table if not exists public.cv2_point_ledger (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  delta int not null,
  reason text not null,
  ref text,
  sim_id bigint references public.cv2_sims(id),
  balance_after int not null,
  created_at timestamptz not null default now()
);
create index if not exists cv2_ledger_player_idx on public.cv2_point_ledger (player_id, id desc);

create table if not exists public.cv2_college_offers (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  team text not null,
  sim_id bigint references public.cv2_sims(id),
  pitch text,
  details jsonb not null default '{}'::jsonb,
  status text not null default 'offered' check (status in ('offered','picked','declined','expired')),
  picked_at timestamptz,
  created_at timestamptz not null default now()
);
create index if not exists cv2_offers_player_idx on public.cv2_college_offers (player_id, status);
alter table public.cv2_college_offers add column if not exists season int;

create table if not exists public.cv2_draft_board (
  id bigint generated always as identity primary key,
  season int not null,
  level text not null check (level in ('prep','college')),
  rank int not null,
  player_id uuid references public.cv2_players(id) on delete set null,
  game_player_id text,
  name text,
  grade jsonb not null default '{}'::jsonb,
  unique (season, level, rank)
);

create table if not exists public.cv2_draft_picks (
  id bigint generated always as identity primary key,
  season int not null,
  level text not null check (level in ('prep','college')),
  round int not null,
  pick int not null,
  team text not null,
  player_id uuid references public.cv2_players(id) on delete set null,
  game_player_id text,
  name text,
  unique (season, level, round, pick)
);

create table if not exists public.cv2_news (
  id bigint generated always as identity primary key,
  sim_id bigint references public.cv2_sims(id) on delete set null,
  kind text not null default 'news',
  headline text not null,
  body text,
  player_id uuid references public.cv2_players(id) on delete set null,
  data jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists cv2_news_created_idx on public.cv2_news (created_at desc);

create table if not exists public.cv2_respecs (
  id bigint generated always as identity primary key,
  player_id uuid not null references public.cv2_players(id) on delete cascade,
  level text not null,
  cost int not null,
  refunded int not null,
  node_ids text[] not null,
  created_at timestamptz not null default now()
);

insert into public.cv2_settings (key, value) values
  ('rating_keys', '["InsideScoring","JumpShot","FtShot","3pShot","Handling","Passing","Quickness","PostDefense","PerimeterDefense","Stealing","Blocking","OReb","DReb","Jumping","Strength","Stamina"]'),
  ('tendency_keys', '["3pUsage","Fouling"]'),
  ('slider_styles', '["threes","attack_rim","post_up","pass_first","crash_boards","gamble_defense","physical"]'),
  ('prep_bounds', '{"min":20,"max":80,"total_max":900}'),
  ('height_range', '[62,88]'),
  ('height_target_range', '[66,88]'),
  ('growth_types', '["giants","normal","short","unknown"]'),
  ('weight_range', '[120,320]'),
  ('slider_base_range', '1'),
  ('slider_max_range', '2'),
  ('focus_ids', '[]'),
  ('respec_cost', '{"college":40,"pro":80}'),
  ('prestige', '{"per_points_spent":0.05,"max":6}')
on conflict (key) do nothing;
delete from public.cv2_settings where key = 'position_heights';

drop index if exists public.cv2_players_one_live_idx;
create index if not exists cv2_players_profile_idx on public.cv2_players (profile_id, status);
alter table public.cv2_players add column if not exists fans int not null default 0;
alter table public.cv2_players add column if not exists side_path text;
insert into public.cv2_settings (key, value) values
  ('max_live_players', '2'),
  ('side_path', '{"opens_at":"college","open_cost":25,"price_mult":1.5,"tiers":{"college":["prep"],"pro":["prep","college"]}}')
on conflict (key) do nothing;

alter table public.cv2_players add column if not exists mood int not null default 50;
alter table public.cv2_players add column if not exists hometown text;
alter table public.cv2_players add column if not exists start_boost jsonb;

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

-- Fans v2 (same as migrations/2026-12-16-fans.sql)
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

-- Pacing WP5 (same as migrations/2026-12-19-progress.sql)
alter table public.cv2_players
  add column if not exists pinned_trait text,
  add column if not exists owner_progress jsonb not null default '{}'::jsonb;

insert into public.cv2_settings (key, value) values
  ('progress_view_v1', 'false'::jsonb),
  ('trait_loadout_v1', 'false'::jsonb)
on conflict (key) do nothing;
