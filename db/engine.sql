create table if not exists public.cv2_engine_state (
  key text primary key,
  data jsonb not null,
  updated_at timestamptz not null default now()
);

create table if not exists public.cv2_run_journal (
  key text primary key,
  data jsonb not null,
  updated_at timestamptz not null default now()
);

create unique index if not exists cv2_deals_once on public.cv2_choice_card_deals (player_id, card_id, dealt_sim_id);
create unique index if not exists cv2_offers_once on public.cv2_college_offers (player_id, team, sim_id);
create unique index if not exists cv2_news_once_idx on public.cv2_news ((data ->> 'key')) where data ? 'key';
create unique index if not exists cv2_ledger_once_idx on public.cv2_point_ledger (player_id, reason, ref) where ref like '%:%';

insert into public.cv2_settings (key, value) values ('sims_paused', 'false'), ('run_now_requested', 'false')
on conflict (key) do nothing;

create or replace function public.cv2_ledger_once(pid uuid, delta int, why text, reference text, for_sim bigint default null) returns int
language plpgsql security definer set search_path = public as $fn$
declare bal int; applied int;
begin
  if exists (select 1 from public.cv2_point_ledger where player_id = pid and reason = why and ref = reference) then
    return null;
  end if;
  update public.cv2_players set points = greatest(points + delta, 0) where id = pid returning points into bal;
  if bal is null then raise exception 'No such player.'; end if;
  insert into public.cv2_point_ledger (player_id, delta, reason, ref, sim_id, balance_after)
  values (pid, delta, why, reference, for_sim, bal);
  return bal;
end;
$fn$;

create or replace function public.cv2_news_once(news_key text, news_kind text, head text, pid uuid default null,
  extra jsonb default '{}'::jsonb, for_sim bigint default null) returns boolean
language plpgsql security definer set search_path = public as $fn$
declare n int;
begin
  insert into public.cv2_news (sim_id, kind, headline, player_id, data)
  values (for_sim, news_kind, head, pid, coalesce(extra, '{}'::jsonb) || jsonb_build_object('key', news_key))
  on conflict ((data ->> 'key')) where data ? 'key' do nothing;
  get diagnostics n = row_count;
  return n > 0;
end;
$fn$;

-- A slider_range node opens the step past the base on its own side (+1 opens +2, -1 opens -2). The db
-- keeps one number per style, the widest step open on either side, and recomputes it from owned nodes so
-- a negative node can never shrink it. The engine enforces the side.
create or replace function public.cv2_slider_ranges_from_nodes() returns trigger
language plpgsql set search_path = public as $fn$
declare
  base int := (public.cv2_setting('slider_base_range') #>> '{}')::int;
  cap int := (public.cv2_setting('slider_max_range') #>> '{}')::int;
  ranges jsonb := '{}'::jsonb; k text; sr jsonb;
begin
  for k in select jsonb_object_keys(new.slider_ranges) loop
    ranges := ranges || jsonb_build_object(k, base);
  end loop;
  for sr in select nd.effects -> 'slider_range' from public.cv2_player_nodes pn
      join public.cv2_tree_nodes nd on nd.id = pn.node_id
      where pn.player_id = new.id and nd.effects ? 'slider_range' loop
    for k in select jsonb_object_keys(sr) loop
      if ranges ? k then ranges := ranges || jsonb_build_object(k, least(cap, base + 1)); end if;
    end loop;
  end loop;
  new.slider_ranges := ranges;
  return new;
end;
$fn$;

drop trigger if exists cv2_slider_ranges_from_nodes on public.cv2_players;
create trigger cv2_slider_ranges_from_nodes before update of slider_ranges on public.cv2_players
  for each row execute function public.cv2_slider_ranges_from_nodes();

alter table public.cv2_engine_state enable row level security;
alter table public.cv2_run_journal enable row level security;
revoke all on public.cv2_engine_state, public.cv2_run_journal from anon, authenticated;
grant all on public.cv2_engine_state, public.cv2_run_journal to service_role;

do $do$
declare f record;
begin
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_ledger_once', 'cv2_news_once', 'cv2_slider_ranges_from_nodes') loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
  end loop;
end
$do$;
