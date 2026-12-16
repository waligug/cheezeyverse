-- Cheezeyverse v2: decision windows close at the runner's claim (2026-12-18). Review 3 findings 2, 6, 9; review 4 findings 4,
--   6, 9 and 12; review 5 findings 9, 10 (database side) and 13; review 6 findings 1, 2 and 9 and the old week call;
--   review 7 items 4 and 5.
-- Paste after 2026-12-17-summer.sql, with the runner paused. One transaction; safe to paste twice. The new runner calls
--   cv2_claim_sim and cv2_finish_sim, so paste this before starting it.
-- What it does:
--   Every decision (week, card, college and contract pick, early draft call, transfer ask, withdraw, pick and rank, brand
--     deal pick and drop, respec) share-locks the sim it is for, so the runner's claim waits for a decision in flight, and
--     checks status, order and the deadline after the lock against clock_timestamp(), and the deadline again after the
--     last write that can wait on a row. Lock order: player row, then sim row, then decision row.
--   cv2_set_week gets expected_sim. The new site sends the sim it shows and a week for a sim that already ran is
--     refused. An old site sends none and is told to reload.
--   cv2_claim_sim (service role only) claims a sim only if it still has the id, season, kind, number, seq and time the
--     runner planned for, is scheduled, no other sim is running, and the database clock is within p_early_seconds of its
--     time (unless p_force). It raises not_scheduled, changed, not_due or other_running, and records the run in summary.
--     A sim with no seq (from before seq) gets the highest seq plus one when claimed.
--   cv2_finish_sim (service role only) finishes only a running sim owned by that run (not_owner, not_running). If the
--     scheduled sim would then open for under six hours, it moves to p_next_at in the same transaction (bad_next when
--     that is also under six hours out). With p_next_id (the next sim the runner checkpointed) the scheduled sim must be
--     that one, else bad_next and the sim stays running, and if it has no time it gets p_next_at. Without p_next_id a
--     scheduled sim with no time is left alone and is due whenever claimed. The older five-argument finish is dropped.
--   No decision while any sim is running, and none when no sim is scheduled. Respec still works when no week is open,
--     and keeps the saved week's own sliders, clamped to the new ranges.
--   College offers get a season (the season of the sim that made it, fixed once set). Offers without a sim stay in the
--     table but are never shown or accepted. Offers still open from finished seasons are marked expired.
--   cv2_me returns only the open season's college and contract offers, the server clock as "now", "sim_running", and
--     "can_declare".
--   The early draft call is refused for a known first-year college player (cv2_players.class_year, written by the
--     engine after each sim; unknown until then, and an unknown year goes through because the engine's draft rule
--     decides). It records the offseason sim it was made for in declare_sim_id and counts only for that sim, or for the
--     offseason sim that replaces it if it fails. Calls made before this file count for the open offseason window if
--     there is one and are cleared otherwise. Only cv2_declare_early can take back a call for a sim not yet claimed.
--     An admin clears a call by hand with both fields:
--       update public.cv2_players set declare_early = false, declare_sim_id = null where id = '<player id>';
--     Setting only declare_early = false while that sim is still scheduled is put back by the trigger.
--   cv2_fans_page lists only offers at the player's current level and says slots_full, next_sim, sim_running and now.
--   Only one sim can be scheduled at a time (unique index). If two already are, the index is skipped and the last
--     line says which ones; fix that and paste again.
-- Same functions as db/functions_windows.sql, plus cv2_clamp_sliders, cv2_respec, cv2_pick_deal, cv2_drop_deal and
-- cv2_fans_page from db/functions.sql.

begin;

alter table public.cv2_college_offers add column if not exists season int;
alter table public.cv2_players add column if not exists declare_sim_id bigint references public.cv2_sims(id) on delete set null;
alter table public.cv2_players add column if not exists class_year int;

update public.cv2_college_offers o set season = s.season
  from public.cv2_sims s where s.id = o.sim_id and o.season is null;

-- Draft calls from before this file have no sim: one made in the open offseason window is for that sim, any other is old.
update public.cv2_players p set declare_sim_id = s.id
  from (select x.id from public.cv2_sims x where x.status = 'scheduled' and x.kind = 'offseason'
      and not exists (select 1 from public.cv2_sims r where r.status = 'running') order by x.id limit 1) s
  where p.declare_early and p.declare_sim_id is null;
update public.cv2_players set declare_early = false where declare_early and declare_sim_id is null;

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

drop function if exists public.cv2_set_week(text, text, jsonb, uuid);
drop function if exists public.cv2_move_sim_check(public.cv2_sims);

create or replace function public.cv2_lock_sim(want bigint default null) returns public.cv2_sims
language plpgsql security definer set search_path = public as $fn$
declare s public.cv2_sims;
begin
  select * into s from public.cv2_sims x
    where x.id = coalesce(want, (select y.id from public.cv2_sims y where y.status = 'scheduled' order by y.id limit 1))
    for share;
  if s.status = 'running' or exists (select 1 from public.cv2_sims x where x.status = 'running') then
    raise exception 'A sim is running. Try again once it finishes.'; end if;
  if s.id is null and want is null then raise exception 'No sim is scheduled right now. Try again once the next one is set.'; end if;
  if s.id is null or s.status <> 'scheduled'
      or exists (select 1 from public.cv2_sims x where x.status = 'scheduled' and x.id < s.id) then
    raise exception 'That sim already ran. Reload the page to see the next one.'; end if;
  perform public.cv2_check_clock(s);
  return s;
end;
$fn$;

-- The deadline is the wall clock after the last lock: called again after waiting on a decision row.
create or replace function public.cv2_check_clock(s public.cv2_sims) returns void
language plpgsql security definer set search_path = public as $fn$
begin
  if s.scheduled_at is not null and s.scheduled_at <= clock_timestamp() then
    raise exception 'The sim is about to run. Try again once it finishes.'; end if;
end;
$fn$;

-- The runner's claim (service role only). It claims the row it planned for, unchanged, once due, by database time.
-- Taking the row lock waits for decisions in flight (they share-lock this row). A null seq or time matches null; a sim
-- with no time is due whenever the runner asks. A row with no seq (from before seq) gets the next one when claimed.
create or replace function public.cv2_claim_sim(p_id bigint, p_season int, p_kind text, p_number int, p_seq int,
    p_scheduled_at timestamptz, p_run text, p_early_seconds int default 300, p_force boolean default false)
returns public.cv2_sims
language plpgsql security definer set search_path = public as $fn$
declare s public.cv2_sims;
begin
  select * into s from public.cv2_sims x where x.id = p_id for update;
  if not found or s.status <> 'scheduled' then raise exception 'not_scheduled'; end if;
  if s.season is distinct from p_season or s.kind is distinct from p_kind or s.number is distinct from p_number
      or s.seq is distinct from p_seq or s.scheduled_at is distinct from p_scheduled_at then
    raise exception 'changed'; end if;
  if exists (select 1 from public.cv2_sims x where x.status = 'running') then raise exception 'other_running'; end if;
  if not coalesce(p_force, false)
      and clock_timestamp() < s.scheduled_at - make_interval(secs => coalesce(p_early_seconds, 300)) then
    raise exception 'not_due'; end if;
  update public.cv2_sims set status = 'running', started_at = clock_timestamp(),
    summary = summary || jsonb_build_object('run', p_run),
    seq = coalesce(seq, (select coalesce(max(x.seq), 0) + 1 from public.cv2_sims x where x.id <> p_id))
    where id = p_id returning * into s;
  return s;
end;
$fn$;

-- The runner's finish (service role only). If the next sim would open for under six hours, it moves to p_next_at in
-- the same transaction, so a late finish never hands players a window they cannot use. With p_next_id, the scheduled
-- sim must be that one (else bad_next and the sim stays running), and a next sim with no time gets p_next_at.
drop function if exists public.cv2_finish_sim(bigint, text, text, jsonb, timestamptz);
create or replace function public.cv2_finish_sim(p_id bigint, p_run text, p_status text, p_summary jsonb, p_next_at timestamptz,
    p_next_id bigint default null)
returns jsonb
language plpgsql security definer set search_path = public as $fn$
declare
  s public.cv2_sims;
  nxt public.cv2_sims;
  moved boolean := false;
begin
  select * into s from public.cv2_sims x where x.id = p_id for update;
  if not found or s.status <> 'running' then raise exception 'not_running'; end if;
  if s.summary ->> 'run' is distinct from p_run then raise exception 'not_owner'; end if;
  if p_status is null or p_status not in ('done','failed') then raise exception 'bad_status'; end if;
  update public.cv2_sims set status = p_status, finished_at = clock_timestamp(),
    summary = coalesce(p_summary, '{}'::jsonb) || jsonb_build_object('run', p_run) where id = p_id;
  select * into nxt from public.cv2_sims x where x.status = 'scheduled' order by x.id limit 1 for update;
  if p_next_id is not null and (nxt.id is distinct from p_next_id
      or exists (select 1 from public.cv2_sims x where x.status = 'scheduled' and x.id <> p_next_id)) then
    raise exception 'bad_next'; end if;
  if (p_next_id is not null and nxt.scheduled_at is null) or nxt.scheduled_at - clock_timestamp() < interval '6 hours' then
    if p_next_at is null or p_next_at - clock_timestamp() < interval '6 hours' then raise exception 'bad_next'; end if;
    update public.cv2_sims set scheduled_at = p_next_at where id = nxt.id returning * into nxt;
    moved := true;
  end if;
  return jsonb_build_object('finished', true, 'next_id', nxt.id, 'next_at', nxt.scheduled_at, 'moved', moved);
end;
$fn$;
revoke all on function public.cv2_claim_sim(bigint, int, text, int, int, timestamptz, text, int, boolean) from public, anon, authenticated;
revoke all on function public.cv2_finish_sim(bigint, text, text, jsonb, timestamptz, bigint) from public, anon, authenticated;
grant execute on function public.cv2_claim_sim(bigint, int, text, int, int, timestamptz, text, int, boolean) to service_role;
grant execute on function public.cv2_finish_sim(bigint, text, text, jsonb, timestamptz, bigint) to service_role;

-- Only cv2_declare_early takes back a draft call for a sim not yet claimed (it clears declare_sim_id when it does),
-- so a late or repeated engine write cannot undo a fresh call.
create or replace function public.cv2_declare_kept() returns trigger
language plpgsql set search_path = public as $fn$
begin
  if old.declare_early and not new.declare_early and new.declare_sim_id is not distinct from old.declare_sim_id
      and exists (select 1 from public.cv2_sims s where s.id = old.declare_sim_id and s.status = 'scheduled') then
    new.declare_early := true;
  end if;
  return new;
end;
$fn$;

drop trigger if exists cv2_declare_kept on public.cv2_players;
create trigger cv2_declare_kept before update of declare_early on public.cv2_players
  for each row execute function public.cv2_declare_kept();
-- An admin clears a call by setting both: declare_early = false, declare_sim_id = null.

-- An offseason sim that replaces a failed one of the same season takes its draft calls along.
create or replace function public.cv2_declare_follow() returns trigger
language plpgsql set search_path = public as $fn$
begin
  if new.kind = 'offseason' and new.status = 'scheduled' then
    update public.cv2_players p set declare_sim_id = new.id
      from public.cv2_sims s where s.id = p.declare_sim_id and p.declare_early
        and s.kind = 'offseason' and s.status = 'failed' and s.season = new.season;
  end if;
  return null;
end;
$fn$;

drop trigger if exists cv2_declare_follow on public.cv2_sims;
create trigger cv2_declare_follow after insert or update of status, kind on public.cv2_sims
  for each row execute function public.cv2_declare_follow();

-- The season whose offers are open: the season of the first sim not yet finished, else the one after the last offseason.
create or replace function public.cv2_offer_season() returns int
language sql stable security definer set search_path = public as $fn$
  select coalesce(
    (select s.season from public.cv2_sims s where s.status in ('scheduled','running') order by s.id limit 1),
    (select s.season + (s.kind = 'offseason')::int from public.cv2_sims s where s.status = 'done' order by s.id desc limit 1))
$fn$;

-- A signing from season yr is settled by the offseason sim of yr: picks close when that sim is due or claimed.
create or replace function public.cv2_offer_check(yr int) returns void
language plpgsql stable security definer set search_path = public as $fn$
begin
  if yr is null then raise exception 'That offer is no longer open.'; end if;
  if exists (select 1 from public.cv2_sims s where s.kind = 'offseason' and s.status = 'running' and s.season >= yr) then
    raise exception 'The offseason sim is running. Your pick is locked.'; end if;
  if exists (select 1 from public.cv2_sims s where s.status <> 'failed'
      and (s.season > yr or (s.kind = 'offseason' and s.season = yr and s.status = 'done'))) then
    raise exception 'That offer is no longer open.'; end if;
  if exists (select 1 from public.cv2_sims s where s.kind = 'offseason' and s.season = yr and s.status = 'scheduled'
      and s.scheduled_at <= clock_timestamp()) then
    raise exception 'The offseason sim is about to run. Your pick is locked.'; end if;
end;
$fn$;

-- An offer's season is set once: a college offer takes the season of the sim that made it. No sim, no season.
create or replace function public.cv2_offer_season_fixed() returns trigger
language plpgsql set search_path = public as $fn$
begin
  if tg_op = 'UPDATE' then
    new.season := coalesce(old.season, new.season);
  elsif tg_table_name = 'cv2_college_offers' then
    new.season := coalesce((select s.season from public.cv2_sims s where s.id = new.sim_id), new.season);
  end if;
  return new;
end;
$fn$;

drop trigger if exists cv2_offer_season on public.cv2_college_offers;
create trigger cv2_offer_season before insert or update on public.cv2_college_offers
  for each row execute function public.cv2_offer_season_fixed();
drop trigger if exists cv2_offer_season on public.cv2_contract_offers;
create trigger cv2_offer_season before update on public.cv2_contract_offers
  for each row execute function public.cv2_offer_season_fixed();

create or replace function public.cv2_set_week(focus text default null, challenge_id text default null, sliders jsonb default null,
    for_player uuid default null, expected_sim bigint default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  f text := nullif(btrim(focus), '');
  ch text := nullif(btrim(challenge_id), '');
  sl jsonb := sliders;
  pl public.cv2_players;
  sim public.cv2_sims;
  focuses jsonb := public.cv2_setting('focus_ids');
  merged jsonb; k text; v numeric; rng jsonb;
begin
  pl := public.cv2_my_player(for_player);
  -- expected_sim is the sim the page shows; an old page sends none and is told to reload
  sim := public.cv2_lock_sim(expected_sim);
  if expected_sim is null then raise exception 'This page is out of date. Reload it and save your week again.'; end if;
  if f is not null and jsonb_array_length(focuses) > 0 and not focuses ? f then
    raise exception 'That training focus does not exist.'; end if;
  if ch is not null and not exists (select 1 from public.cv2_challenge_offers o
      where o.sim_id = sim.id and o.player_id = pl.id and o.challenge_id = ch) then
    raise exception 'That challenge was not offered to you this sim.'; end if;

  merged := pl.sliders;
  if sl is not null then
    if jsonb_typeof(sl) <> 'object' then raise exception 'Sliders must be an object.'; end if;
    for k in select jsonb_object_keys(sl) loop
      if not pl.slider_ranges ? k then raise exception 'Unknown slider: %.', k; end if;
      if jsonb_typeof(sl -> k) <> 'number' then raise exception 'Slider % must be a number.', k; end if;
      v := (sl ->> k)::numeric;
      rng := pl.slider_ranges -> k;
      if v < (rng ->> 'lo')::numeric or v > (rng ->> 'hi')::numeric then
        raise exception 'Slider % can only go from % to %.', k, rng ->> 'lo', rng ->> 'hi'; end if;
      merged := merged || jsonb_build_object(k, v);
    end loop;
  end if;

  insert into public.cv2_player_week (player_id, sim_id, training_focus, challenge_id, sliders, updated_at)
  values (pl.id, sim.id, f, ch, merged, now())
  on conflict (player_id, sim_id) do update
    set training_focus = excluded.training_focus, challenge_id = excluded.challenge_id,
        sliders = excluded.sliders, updated_at = now();
  perform public.cv2_check_clock(sim);
  return jsonb_build_object('sim_id', sim.id, 'training_focus', f, 'challenge_id', ch, 'sliders', merged);
end;
$fn$;

create or replace function public.cv2_answer_card(deal_id bigint, option_id text) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  did bigint := deal_id;
  oid text := option_id;
  d public.cv2_choice_card_deals;
  nxt public.cv2_sims;
begin
  select d2.* into d from public.cv2_choice_card_deals d2
    join public.cv2_players p on p.id = d2.player_id where d2.id = did and p.profile_id = uid;
  if not found then raise exception 'That card is not yours.'; end if;
  if d.resolved or d.answer is not null then raise exception 'You already answered that card.'; end if;
  -- deadline_seq is the sim that settles the card: once it is claimed the card is closed
  if d.deadline_seq is not null and exists (select 1 from public.cv2_sims s
      where s.status in ('running','done') and s.seq >= d.deadline_seq) then
    raise exception 'That card has expired.'; end if;
  nxt := public.cv2_lock_sim();
  select * into d from public.cv2_choice_card_deals d2 where d2.id = did for update;
  perform public.cv2_check_clock(nxt);
  if d.resolved or d.answer is not null then raise exception 'You already answered that card.'; end if;
  if d.deadline_seq is not null and nxt.seq > d.deadline_seq then raise exception 'That card has expired.'; end if;
  if not jsonb_path_exists(d.options, '$[*] ? (@.id == $id)', jsonb_build_object('id', oid)) then
    raise exception 'That is not one of the options on this card.'; end if;
  update public.cv2_choice_card_deals set answer = oid, answered_at = now() where id = did;
  return jsonb_build_object('deal_id', did, 'answer', oid);
end;
$fn$;

create or replace function public.cv2_pick_college(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_college_offers;
  nxt public.cv2_sims;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_college_offers c where c.id = oid and c.player_id = pl.id;
  if not found then raise exception 'That offer is not yours.'; end if;
  perform public.cv2_offer_check(o.season);
  nxt := public.cv2_lock_sim();
  select * into o from public.cv2_college_offers c where c.id = oid for update;
  perform public.cv2_check_clock(nxt);
  if o.status <> 'offered' or o.season is distinct from nxt.season then raise exception 'That offer is no longer open.'; end if;
  if pl.college_pick is not null then raise exception 'You already picked %.', pl.college_pick; end if;
  update public.cv2_college_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_college_offers set status = 'declined' where player_id = pl.id and status = 'offered' and id <> o.id;
  update public.cv2_players set college_pick = o.team where id = pl.id;
  perform public.cv2_check_clock(nxt);
  return jsonb_build_object('offer_id', o.id, 'team', o.team);
end;
$fn$;

create or replace function public.cv2_pick_contract(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_contract_offers;
  nxt public.cv2_sims;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_contract_offers c where c.id = oid and c.player_id = pl.id;
  if not found then raise exception 'That offer is not yours.'; end if;
  perform public.cv2_offer_check(o.season);
  nxt := public.cv2_lock_sim();
  select * into o from public.cv2_contract_offers c where c.id = oid for update;
  perform public.cv2_check_clock(nxt);
  if o.status not in ('offered','picked') or o.season is distinct from nxt.season then
    raise exception 'That offer is no longer open.'; end if;
  update public.cv2_contract_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_contract_offers set status = 'offered', picked_at = null
    where player_id = pl.id and season = o.season and status = 'picked' and id <> o.id;
  update public.cv2_players set contract_pick = jsonb_build_object('season', o.season, 'team', o.team) where id = pl.id;
  perform public.cv2_check_clock(nxt);
  return jsonb_build_object('offer_id', o.id, 'team', o.team, 'salary', o.salary, 'years', o.years);
end;
$fn$;

create or replace function public.cv2_declare_window_open() returns boolean
language sql stable security definer set search_path = public as $fn$
  select coalesce((select s.kind = 'offseason' and (s.scheduled_at is null or s.scheduled_at > clock_timestamp())
      from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1), false)
    and not exists (select 1 from public.cv2_sims s where s.status = 'running')
$fn$;

create or replace function public.cv2_declare_early(declare_flag boolean, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  flag boolean := declare_flag;
  pl public.cv2_players;
  nxt public.cv2_sims;
begin
  if flag is null then raise exception 'Say yes or no.'; end if;
  pl := public.cv2_my_player(for_player);
  if pl.level <> 'college' then raise exception 'Only college players can enter the draft early.'; end if;
  if coalesce((select s.kind from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1), '') <> 'offseason' then
    raise exception 'The draft window is not open right now.'; end if;
  nxt := public.cv2_lock_sim();
  if nxt.kind <> 'offseason' then raise exception 'The draft window is not open right now.'; end if;
  if flag and pl.class_year < 2 then  -- an unknown year goes through: the engine's draft rule decides
    raise exception 'You can enter the draft from your second college year. Freshmen stay put.'; end if;
  update public.cv2_players set declare_early = flag, declare_sim_id = case when flag then nxt.id end where id = pl.id;
  return jsonb_build_object('declare_early', flag, 'sim_id', nxt.id);
end;
$fn$;

create or replace function public.cv2_moves_open() returns boolean
language sql stable security definer set search_path = public as $fn$
  select coalesce((public.cv2_setting('moves_enabled') #>> '{}')::boolean, false)
$fn$;

create or replace function public.cv2_request_move(prefs jsonb default null, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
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
  nxt := public.cv2_lock_sim();
  if nxt.kind not in ('regular','playoff') then
    raise exception 'You can ask during the season. Moves happen in the offseason.'; end if;
  if exists (select 1 from public.cv2_move_requests r where r.player_id = pl.id and r.season = nxt.season) then
    raise exception 'You already asked this season. One ask per season.'; end if;
  if pl.level <> 'pro' and exists (select 1 from public.cv2_move_requests r
      where r.player_id = pl.id and r.level = pl.level and r.status = 'moved') then
    raise exception 'You already moved once at this level.'; end if;
  if pl.level = 'college' and pl.declare_early and pl.declare_sim_id = nxt.id then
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
  perform public.cv2_check_clock(nxt);
  return to_jsonb(req);
end;
$fn$;

create or replace function public.cv2_withdraw_move(for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
declare
  pl public.cv2_players;
  req public.cv2_move_requests;
  nxt public.cv2_sims;
begin
  pl := public.cv2_my_player(for_player);
  if not exists (select 1 from public.cv2_move_requests r where r.player_id = pl.id and r.status in ('open','offered')) then
    raise exception 'You have no open request to pull back.'; end if;
  nxt := public.cv2_lock_sim();
  select * into req from public.cv2_move_requests r where r.player_id = pl.id and r.status in ('open','offered')
    order by r.id desc limit 1 for update;
  if not found then raise exception 'You have no open request to pull back.'; end if;
  perform public.cv2_check_clock(nxt);
  update public.cv2_move_requests set status = 'withdrawn', updated_at = now() where id = req.id;
  update public.cv2_transfer_offers set status = 'declined' where request_id = req.id and status in ('offered','picked');
  perform public.cv2_check_clock(nxt);
  return jsonb_build_object('request_id', req.id, 'status', 'withdrawn', 'refund', 0);
end;
$fn$;

create or replace function public.cv2_pick_transfer(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_transfer_offers;
  req public.cv2_move_requests;
  nxt public.cv2_sims;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_transfer_offers t where t.id = oid and t.player_id = pl.id;
  if not found then raise exception 'That offer is not yours.'; end if;
  nxt := public.cv2_lock_sim();
  select * into req from public.cv2_move_requests r where r.id = o.request_id for update;
  select * into o from public.cv2_transfer_offers t where t.id = oid for update;
  perform public.cv2_check_clock(nxt);
  if req.status <> 'offered' or o.status not in ('offered','picked') or req.season <> nxt.season then
    raise exception 'That offer is no longer open.'; end if;
  if req.kind = 'trade' then raise exception 'Pro teams make the call. Rank them instead.'; end if;
  update public.cv2_transfer_offers set status = 'offered', picked_at = null
    where request_id = req.id and status = 'picked' and id <> o.id;
  update public.cv2_transfer_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_move_requests set pick = o.team, updated_at = now() where id = req.id;
  perform public.cv2_check_clock(nxt);
  return jsonb_build_object('offer_id', o.id, 'team', o.team);
end;
$fn$;

create or replace function public.cv2_rank_trade(offer_ids bigint[], for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  ids bigint[] := coalesce(offer_ids, '{}');
  pl public.cv2_players;
  req public.cv2_move_requests;
  nxt public.cv2_sims;
  teams jsonb;
begin
  pl := public.cv2_my_player(for_player);
  if not exists (select 1 from public.cv2_move_requests r where r.player_id = pl.id and r.status = 'offered' and r.kind = 'trade') then
    raise exception 'You have no trade request with teams to rank.'; end if;
  nxt := public.cv2_lock_sim();
  select * into req from public.cv2_move_requests r where r.player_id = pl.id and r.status = 'offered' and r.kind = 'trade'
    order by r.id desc limit 1 for update;
  if not found or req.season <> nxt.season then raise exception 'You have no trade request with teams to rank.'; end if;
  perform public.cv2_check_clock(nxt);
  if cardinality(ids) > 3 or cardinality(ids) <> (select count(distinct x) from unnest(ids) x) then
    raise exception 'Rank up to 3 different teams.'; end if;
  if exists (select 1 from unnest(ids) x where not exists
      (select 1 from public.cv2_transfer_offers t where t.id = x and t.request_id = req.id)) then
    raise exception 'That offer is not yours.'; end if;
  update public.cv2_transfer_offers set rank = null where request_id = req.id;
  update public.cv2_transfer_offers t set rank = x.n from unnest(ids) with ordinality x(id, n) where t.id = x.id;
  select coalesce(jsonb_agg(t.team order by x.n), '[]'::jsonb) into teams
    from unnest(ids) with ordinality x(id, n) join public.cv2_transfer_offers t on t.id = x.id;
  update public.cv2_move_requests set prefs = teams, updated_at = now() where id = req.id;
  perform public.cv2_check_clock(nxt);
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

create or replace function public.cv2_me(for_player uuid default null) returns jsonb
language plpgsql stable security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  nxt public.cv2_sims;
  prev public.cv2_sims;
  yr int := public.cv2_offer_season();
begin
  if for_player is not null then
    select * into pl from public.cv2_players where id = for_player and profile_id = uid;
    if not found then raise exception 'That player is not yours.'; end if;
  else
    select * into pl from public.cv2_players where profile_id = uid
      order by (status in ('pending','active')) desc, created_at desc limit 1;
  end if;
  select * into nxt from public.cv2_sims where status = 'scheduled' order by id limit 1;
  select * into prev from public.cv2_sims where status = 'done' order by id desc limit 1;
  return jsonb_build_object(
    'profile', (select to_jsonb(p) from public.cv2_profiles p where p.id = uid),
    -- a draft call counts only for the sim it was made for
    'player', case when pl.id is null then to_jsonb(pl)
      else to_jsonb(pl) || jsonb_build_object('declare_early', coalesce(pl.declare_early and pl.declare_sim_id = nxt.id, false)) end,
    'players', public.cv2_my_players(),
    'max_players', coalesce((public.cv2_setting('max_live_players') #>> '{}')::int, 1),
    'last_sim', to_jsonb(prev),
    'recent_cards', coalesce((select jsonb_agg(to_jsonb(d) order by d.resolved_at desc) from
        (select * from public.cv2_choice_card_deals where player_id = pl.id and resolved
          order by resolved_at desc nulls last limit 3) d), '[]'::jsonb),
    'next_sim', to_jsonb(nxt),
    'now', clock_timestamp(),
    'sim_running', exists (select 1 from public.cv2_sims s where s.status = 'running'),
    'declare_open', public.cv2_declare_window_open() and pl.level = 'college' and pl.status in ('pending','active'),
    'can_declare', public.cv2_declare_window_open() and pl.level = 'college' and pl.status in ('pending','active')
      and coalesce(pl.class_year, 2) >= 2,
    'nodes', coalesce((select jsonb_agg(node_id) from public.cv2_player_nodes where player_id = pl.id), '[]'::jsonb),
    'week', (select to_jsonb(w) from public.cv2_player_week w where w.player_id = pl.id and w.sim_id = nxt.id),
    'challenge_offers', coalesce((select jsonb_agg(to_jsonb(o)) from public.cv2_challenge_offers o
        where o.player_id = pl.id and o.sim_id = nxt.id), '[]'::jsonb),
    'open_cards', coalesce((select jsonb_agg(to_jsonb(d) order by d.id) from public.cv2_choice_card_deals d
        where d.player_id = pl.id and not d.resolved), '[]'::jsonb),
    'college_offers', coalesce((select jsonb_agg(to_jsonb(c) order by c.id) from public.cv2_college_offers c
        where c.player_id = pl.id and c.status in ('offered','picked') and c.season = yr), '[]'::jsonb),
    'contract_offers', coalesce((select jsonb_agg(to_jsonb(c) order by c.salary desc) from public.cv2_contract_offers c
        where c.player_id = pl.id and c.status in ('offered','picked') and c.season = yr), '[]'::jsonb),
    'ledger', coalesce((select jsonb_agg(to_jsonb(l)) from (select * from public.cv2_point_ledger
        where player_id = pl.id order by id desc limit 20) l), '[]'::jsonb)
  );
end;
$fn$;

-- respec and brand deals (db/functions.sql): same lock; the sponsors page gets the sim state cv2_me has
-- Each slider kept, moved inside its range when it has one.
create or replace function public.cv2_clamp_sliders(sl jsonb, rngs jsonb) returns jsonb
language sql immutable security definer set search_path = public as $fn$
  select coalesce(jsonb_object_agg(e.key, case when rngs -> e.key is null then e.value::numeric
      else greatest((rngs -> e.key ->> 'lo')::numeric, least((rngs -> e.key ->> 'hi')::numeric, e.value::numeric)) end), '{}'::jsonb)
  from jsonb_each_text(coalesce(sl, '{}'::jsonb)) e
$fn$;

create or replace function public.cv2_respec(for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  nxt public.cv2_sims;
  cost int; refund int; ids text[];
  rngs jsonb; bal int;
begin
  pl := public.cv2_my_player(for_player);
  if pl.respec_until is null or pl.respec_until <= now() then
    raise exception 'Respec is only open for a short time after you move up a level.'; end if;
  -- the next week's sliders change too, so this waits its turn like any choice; with no week open it just goes
  if exists (select 1 from public.cv2_sims s where s.status in ('scheduled','running')) then
    nxt := public.cv2_lock_sim();  -- functions_windows.sql
  end if;
  cost := (public.cv2_setting('respec_cost') ->> pl.level)::int;
  if cost is null then raise exception 'There is no respec at the % level.', pl.level; end if;
  select coalesce(sum(pn.cost_paid), 0), coalesce(array_agg(pn.node_id), '{}') into refund, ids
    from public.cv2_player_nodes pn join public.cv2_tree_nodes nd on nd.id = pn.node_id
    where pn.player_id = pl.id and (nd.path is distinct from 'core' or nd.kind <> 'node');
  if pl.points + refund < cost then
    raise exception 'A respec costs % points. You would have % after the refund.', cost, pl.points + refund; end if;

  delete from public.cv2_player_nodes pn using public.cv2_tree_nodes nd
    where pn.player_id = pl.id and nd.id = pn.node_id and (nd.path is distinct from 'core' or nd.kind <> 'node');
  if refund > 0 then perform public.cv2_ledger_add(pl.id, refund, 'respec_refund', null, null); end if;
  bal := public.cv2_ledger_add(pl.id, -cost, 'respec_cost', pl.level, null);
  rngs := public.cv2_slider_ranges(pl.id);
  update public.cv2_players set path = null, specialty = null, signature = null, side_path = null,
    slider_ranges = rngs, sliders = public.cv2_clamp_sliders(pl.sliders, rngs), respec_until = null where id = pl.id;
  if nxt.id is not null then
    update public.cv2_player_week w set sliders = public.cv2_clamp_sliders(w.sliders, rngs)
      where w.player_id = pl.id and w.sim_id = nxt.id;
    perform public.cv2_check_clock(nxt);
  end if;
  insert into public.cv2_respecs (player_id, level, cost, refunded, node_ids) values (pl.id, pl.level, cost, refund, ids);
  return jsonb_build_object('points', bal, 'cost', cost, 'refunded', refund);
end;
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
  nxt := public.cv2_lock_sim();  -- functions_windows.sql: the claim waits for this pick
  select * into d from public.cv2_brand_deals b where b.id = oid and b.player_id = pl.id for update;
  if not found then raise exception 'That offer is not yours.'; end if;
  perform public.cv2_check_clock(nxt);
  if d.status <> 'offered' then raise exception 'That offer is no longer open.'; end if;
  if d.expires_seq is not null and coalesce(nxt.seq, 0) > d.expires_seq then raise exception 'That offer has expired.'; end if;
  if d.level <> pl.level then raise exception 'That offer was for your old level.'; end if;
  slots := coalesce((public.cv2_setting('brand_rules') -> 'slots' ->> pl.level)::int, 1);
  select count(*) into live from public.cv2_brand_deals b where b.player_id = pl.id and b.status = 'active';
  if live >= slots then
    raise exception 'You already have % deal%. Drop one first.', live, case when live = 1 then '' else 's' end; end if;
  update public.cv2_brand_deals set status = 'active', picked_at = now(), sims_left = sims where id = d.id returning * into d;
  if live + 1 >= slots then
    update public.cv2_brand_deals set status = 'passed', ended_at = now() where player_id = pl.id and status = 'offered';
  end if;
  perform public.cv2_check_clock(nxt);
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
  nxt public.cv2_sims;
  cost int; n int; l int; h int;
  sp jsonb;
begin
  pl := public.cv2_my_player(for_player);
  nxt := public.cv2_lock_sim();  -- fans and fan_split are also written by the engine after the claim
  select * into d from public.cv2_brand_deals b where b.id = did and b.player_id = pl.id for update;
  if not found then raise exception 'That deal is not yours.'; end if;
  perform public.cv2_check_clock(nxt);
  if d.status <> 'active' then raise exception 'That deal is not active.'; end if;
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
      'slots_full', (select count(*) from public.cv2_brand_deals b where b.player_id = pl.id and b.status = 'active')
        >= coalesce((public.cv2_setting('brand_rules') -> 'slots' ->> pl.level)::int, 1),
      'next_seq', (select s.seq from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1),
      'next_sim', (select to_jsonb(s) from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1),  -- as in cv2_me
      'sim_running', exists (select 1 from public.cv2_sims s where s.status = 'running'),
      'now', clock_timestamp(),
      'deals', coalesce((select jsonb_agg(to_jsonb(b) order by b.id desc) from public.cv2_brand_deals b
        where b.player_id = pl.id and b.status <> 'offered'), '[]'::jsonb),
      'offers', coalesce((select jsonb_agg(to_jsonb(b) order by b.tier desc, b.id) from public.cv2_brand_deals b
        where b.player_id = pl.id and b.status = 'offered' and b.level = pl.level), '[]'::jsonb));  -- only what can be signed
  end if;
  return out;
end;
$fn$;

update public.cv2_college_offers set status = 'expired'
  where status = 'offered' and season < public.cv2_offer_season();
update public.cv2_contract_offers set status = 'expired'
  where status = 'offered' and season < public.cv2_offer_season();

do $do$
declare f record;
begin
  for f in select p.oid::regprocedure as sig, p.proname from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in (
        'cv2_lock_sim','cv2_check_clock','cv2_declare_kept','cv2_declare_follow','cv2_offer_season','cv2_offer_check',
        'cv2_offer_season_fixed','cv2_set_week','cv2_answer_card','cv2_pick_college','cv2_pick_contract',
        'cv2_declare_window_open','cv2_declare_early','cv2_moves_open','cv2_request_move','cv2_withdraw_move',
        'cv2_pick_transfer','cv2_rank_trade','cv2_my_move','cv2_me','cv2_clamp_sliders','cv2_respec','cv2_pick_deal',
        'cv2_drop_deal','cv2_claim_sim','cv2_finish_sim') loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
    if f.proname in (
        'cv2_set_week','cv2_answer_card','cv2_pick_college','cv2_pick_contract','cv2_declare_early',
        'cv2_request_move','cv2_withdraw_move','cv2_pick_transfer','cv2_rank_trade','cv2_my_move','cv2_me',
        'cv2_respec','cv2_pick_deal','cv2_drop_deal') then
      execute format('grant execute on function %s to authenticated', f.sig);
    end if;
  end loop;
end
$do$;

notify pgrst, 'reload schema';

commit;

select case when exists (select 1 from pg_indexes where indexname = 'cv2_sims_one_scheduled')
  then 'Windows migration applied.'
  else 'Applied, except one thing: sims ' || (select string_agg(id::text, ', ' order by id) from public.cv2_sims
    where status = 'scheduled') || ' are all scheduled. Keep one, mark the others failed, then paste this file again.'
  end as result;
