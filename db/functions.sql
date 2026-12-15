alter table public.cv2_profiles add column if not exists is_admin boolean not null default false;

drop function if exists public.cv2_buy_node(text);
drop function if exists public.cv2_set_week(text, text, jsonb);
drop function if exists public.cv2_pick_college(bigint);
drop function if exists public.cv2_pick_contract(bigint);
drop function if exists public.cv2_respec();
drop function if exists public.cv2_declare_early(boolean);
drop function if exists public.cv2_me();

create or replace function public.cv2_discord_name(meta jsonb, fallback text) returns text
language sql immutable as $fn$
  select coalesce(nullif(btrim(meta ->> 'user_name'), ''), nullif(btrim(meta ->> 'preferred_username'), ''),
    nullif(btrim(meta ->> 'name'), ''), nullif(btrim(meta ->> 'full_name'), ''), fallback)
$fn$;

create or replace function public.cv2_display_name(meta jsonb, fallback text) returns text
language sql immutable as $fn$
  select coalesce(nullif(btrim(meta -> 'custom_claims' ->> 'global_name'), ''), nullif(btrim(meta ->> 'global_name'), ''),
    nullif(btrim(meta ->> 'full_name'), ''), nullif(btrim(meta ->> 'name'), ''), nullif(btrim(meta ->> 'user_name'), ''),
    nullif(btrim(meta ->> 'preferred_username'), ''), fallback)
$fn$;

create or replace function public.cv2_handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $fn$
declare meta jsonb := coalesce(new.raw_user_meta_data, '{}'::jsonb);
begin
  insert into public.cv2_profiles (id, discord_username, display_name, avatar_url)
  values (new.id, public.cv2_discord_name(meta, new.email),
    public.cv2_display_name(meta, split_part(coalesce(new.email, 'player@cheezey'), '@', 1)),
    coalesce(nullif(meta ->> 'avatar_url', ''), nullif(meta ->> 'picture', '')))
  on conflict (id) do nothing;
  return new;
end;
$fn$;

do $do$
begin
  drop trigger if exists cv2_on_auth_user_created on auth.users;
  create trigger cv2_on_auth_user_created after insert on auth.users
    for each row execute function public.cv2_handle_new_user();
exception when others then
  raise notice 'Could not install the auth.users trigger (%). The site calls cv2_ensure_profile() after sign-in instead.', sqlerrm;
end
$do$;

create or replace function public.cv2_uid() returns uuid
language plpgsql stable as $fn$
declare u uuid := auth.uid();
begin
  if u is null then raise exception 'Sign in with Discord first.'; end if;
  return u;
end;
$fn$;

create or replace function public.cv2_setting(k text) returns jsonb
language sql stable security definer set search_path = public as $fn$
  select value from public.cv2_settings where key = k
$fn$;

create or replace function public.cv2_level_rank(lvl text) returns int
language sql immutable as $fn$
  select case lvl when 'prep' then 1 when 'college' then 2 when 'pro' then 3 else 0 end
$fn$;

create or replace function public.cv2_next_sim_id() returns bigint
language sql stable security definer set search_path = public as $fn$
  select id from public.cv2_sims where status = 'scheduled' order by id limit 1
$fn$;

create or replace function public.cv2_int(j jsonb, label text, lo numeric, hi numeric) returns int
language plpgsql immutable as $fn$
declare n numeric;
begin
  if j is null or jsonb_typeof(j) <> 'number' then raise exception '% must be a whole number.', label; end if;
  n := (j #>> '{}')::numeric;
  if n <> floor(n) then raise exception '% must be a whole number.', label; end if;
  if n < lo or n > hi then raise exception '% must be between % and %.', label, lo, hi; end if;
  return n::int;
end;
$fn$;

create or replace function public.cv2_slider_ranges(pid uuid) returns jsonb
language sql stable security definer set search_path = public as $fn$
  with cfg as (
    select (public.cv2_setting('slider_base_range') #>> '{}')::int as base, (public.cv2_setting('slider_max_range') #>> '{}')::int as cap
  ), eff as (
    select e.key as style, e.value::numeric as step
    from public.cv2_player_nodes pn
    join public.cv2_tree_nodes nd on nd.id = pn.node_id
    cross join lateral jsonb_each_text(coalesce(nd.effects -> 'slider_range', '{}'::jsonb)) e
    where pn.player_id = pid
  )
  select coalesce(jsonb_object_agg(st.style, jsonb_build_object(
    'lo', case when exists (select 1 from eff where eff.style = st.style and eff.step < 0) then -cfg.cap else -cfg.base end,
    'hi', case when exists (select 1 from eff where eff.style = st.style and eff.step > 0) then cfg.cap else cfg.base end)), '{}'::jsonb)
  from cfg, jsonb_array_elements_text(public.cv2_setting('slider_styles')) as st(style)
$fn$;

create or replace function public.cv2_ensure_profile() returns public.cv2_profiles
language plpgsql security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  meta jsonb := coalesce(auth.jwt() -> 'user_metadata', '{}'::jsonb);
  pr public.cv2_profiles;
begin
  insert into public.cv2_profiles (id, discord_username, display_name, avatar_url)
  values (uid, public.cv2_discord_name(meta, meta ->> 'email'),
    public.cv2_display_name(meta, split_part(coalesce(meta ->> 'email', 'player@cheezey'), '@', 1)),
    coalesce(nullif(meta ->> 'avatar_url', ''), nullif(meta ->> 'picture', '')))
  on conflict (id) do nothing;
  select * into pr from public.cv2_profiles where id = uid;
  return pr;
end;
$fn$;

create or replace function public.cv2_ledger_add(pid uuid, delta int, why text, reference text default null, for_sim bigint default null) returns int
language plpgsql security definer set search_path = public as $fn$
declare bal int;
begin
  update public.cv2_players set points = points + delta where id = pid returning points into bal;
  if bal is null then raise exception 'No such player.'; end if;
  insert into public.cv2_point_ledger (player_id, delta, reason, ref, sim_id, balance_after)
  values (pid, delta, why, reference, for_sim, bal);
  return bal;
end;
$fn$;

create or replace function public.cv2_my_player(for_player uuid default null) returns public.cv2_players
language plpgsql security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  live int;
begin
  if for_player is not null then
    select * into pl from public.cv2_players
      where id = for_player and profile_id = uid and status in ('pending','active') for update;
    if not found then raise exception 'That player is not yours.'; end if;
    return pl;
  end if;
  select count(*) into live from public.cv2_players where profile_id = uid and status in ('pending','active');
  if live = 0 then raise exception 'You do not have a player yet.'; end if;
  if live > 1 then raise exception 'Pick which player first.'; end if;
  select * into pl from public.cv2_players where profile_id = uid and status in ('pending','active') for update;
  return pl;
end;
$fn$;

create or replace function public.cv2_my_players() returns jsonb
language sql stable security definer set search_path = public as $fn$
  select coalesce(jsonb_agg(jsonb_build_object(
      'id', x.id, 'public_id', x.public_id, 'first_name', x.first_name, 'last_name', x.last_name,
      'jersey', x.jersey, 'position', x.position, 'height_in', x.height_in, 'build', x.build,
      'level', x.level, 'team', x.team, 'status', x.status, 'archetype', x.archetype, 'avatar', x.avatar,
      'points', x.points, 'fans', x.fans, 'mood', x.mood, 'start_boost', x.start_boost, 'ratings', x.ratings, 'path', x.path, 'side_path', x.side_path,
      'open_cards', (select count(*) from public.cv2_choice_card_deals d
        where d.player_id = x.id and not d.resolved and d.answer is null),
      'created_at', x.created_at) order by x.created_at), '[]'::jsonb)
  from public.cv2_players x
  where x.profile_id = auth.uid() and x.status in ('pending','active')
$fn$;

create or replace function public.cv2_create_player(payload jsonb) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  p jsonb := coalesce(payload, '{}'::jsonb);
  fname text := btrim(coalesce(p ->> 'first_name', ''));
  lname text := btrim(coalesce(p ->> 'last_name', ''));
  pos text := upper(coalesce(p ->> 'position', ''));
  jersey int; h int; w int; tgt int;
  live int; cap int;
  hr jsonb := public.cv2_setting('height_range');
  tr jsonb := public.cv2_setting('height_target_range');
  wr jsonb := public.cv2_setting('weight_range');
  grow text := coalesce(nullif(btrim(p ->> 'growth'), ''), 'unknown');
  nat text := upper(nullif(btrim(p ->> 'nationality'), ''));
  home text := upper(nullif(btrim(p ->> 'hometown'), ''));
  arch text := nullif(btrim(p ->> 'archetype'), '');
  arch2 text := nullif(btrim(p ->> 'archetype2'), '');
  arch_ids jsonb := public.cv2_setting('archetype_ids');
  bounds jsonb := public.cv2_setting('prep_bounds');
  r jsonb := p -> 'ratings';
  out_r jsonb := '{}'::jsonb;
  sl jsonb := coalesce(p -> 'sliders', '{}'::jsonb);
  out_s jsonb := '{}'::jsonb;
  out_rng jsonb := '{}'::jsonb;
  base int := (public.cv2_setting('slider_base_range') #>> '{}')::int;
  k text; v numeric; total int := 0; val int;
  newp public.cv2_players;
begin
  if fname !~ '^[A-Za-z][A-Za-z .''-]{0,19}$' then raise exception 'First name must be 1 to 20 letters.'; end if;
  if lname !~ '^[A-Za-z][A-Za-z .''-]{0,19}$' then raise exception 'Last name must be 1 to 20 letters.'; end if;
  jersey := public.cv2_int(p -> 'jersey', 'Jersey number', 0, 99);
  if pos not in ('PG', 'SG', 'SF', 'PF', 'C') then raise exception 'Position must be PG, SG, SF, PF or C.'; end if;
  h := public.cv2_int(p -> 'height_in', 'Height', (hr ->> 0)::int, (hr ->> 1)::int);
  tgt := public.cv2_int(p -> 'height_target', 'Dream height', (tr ->> 0)::int, (tr ->> 1)::int);
  if tgt < h then raise exception 'Dream height cannot be shorter than your height now.'; end if;
  if not public.cv2_setting('growth_types') ? grow then raise exception 'Growth must be giants, normal, short or unknown.'; end if;
  if nat is not null and nat !~ '^[A-Z]{2}$' then raise exception 'Nationality must be a two letter country code.'; end if;
  if home is not null and home !~ '^[A-Z]{2}$' then raise exception 'Hometown must be a two letter state code.'; end if;
  w := public.cv2_int(p -> 'weight', 'Weight', (wr ->> 0)::int, (wr ->> 1)::int);
  if length(coalesce(p ->> 'build', '')) > 30 then raise exception 'Build name is too long.'; end if;
  if length(coalesce(arch, '')) > 40 then raise exception 'Archetype name is too long.'; end if;
  if arch2 is not null then
    if arch2 !~ '^[a-z0-9_]{1,40}$' or (jsonb_typeof(arch_ids) = 'array' and jsonb_array_length(arch_ids) > 0 and not arch_ids ? arch2) then
      raise exception 'Second archetype is not one we know.'; end if;
    if arch2 = arch then raise exception 'Second archetype must be different from the first.'; end if;
  end if;
  if jsonb_typeof(coalesce(p -> 'avatar', '{}'::jsonb)) <> 'object' or length(coalesce(p -> 'avatar', '{}'::jsonb)::text) > 3000 then
    raise exception 'Avatar data is not valid.'; end if;
  if exists (select 1 from jsonb_each(coalesce(p -> 'avatar', '{}'::jsonb)) e
             where length(e.key) > 30 or jsonb_typeof(e.value) not in ('string', 'number', 'boolean', 'null')
                or (jsonb_typeof(e.value) = 'string' and length(e.value #>> '{}') > 40)) then
    raise exception 'Avatar data is not valid.'; end if;
  if length(coalesce(p -> 'answers', '{}'::jsonb)::text) > 6000 then raise exception 'Interview answers are too long.'; end if;
  if r is null or jsonb_typeof(r) <> 'object' then raise exception 'Ratings are missing.'; end if;
  if sl is null or jsonb_typeof(sl) <> 'object' then raise exception 'Sliders must be an object.'; end if;

  for k in select jsonb_array_elements_text(public.cv2_setting('rating_keys')) loop
    val := public.cv2_int(r -> k, k, (bounds ->> 'min')::int, (bounds ->> 'max')::int);
    out_r := out_r || jsonb_build_object(k, val);
    total := total + val;
  end loop;
  if total > (bounds ->> 'total_max')::int then
    raise exception 'Your ratings add up to % but the most allowed is %.', total, bounds ->> 'total_max'; end if;
  for k in select jsonb_array_elements_text(public.cv2_setting('tendency_keys')) loop
    if r ? k then out_r := out_r || jsonb_build_object(k, public.cv2_int(r -> k, k, 1, 100)); end if;
  end loop;
  for k in select jsonb_object_keys(r) loop
    if not out_r ? k then raise exception 'Unknown rating: %.', k; end if;
  end loop;

  for k in select jsonb_array_elements_text(public.cv2_setting('slider_styles')) loop
    v := 0;
    if sl ? k then
      if jsonb_typeof(sl -> k) <> 'number' then raise exception 'Slider % must be a number.', k; end if;
      v := (sl ->> k)::numeric;
      if abs(v) > base then raise exception 'Slider % must be between -% and %.', k, base, base; end if;
    end if;
    out_s := out_s || jsonb_build_object(k, v);
    out_rng := out_rng || jsonb_build_object(k, jsonb_build_object('lo', -base, 'hi', base));
  end loop;
  for k in select jsonb_object_keys(sl) loop
    if not out_s ? k then raise exception 'Unknown slider: %.', k; end if;
  end loop;

  perform public.cv2_ensure_profile();
  perform 1 from public.cv2_profiles where id = uid for update;
  live := (select count(*) from public.cv2_players where profile_id = uid and status in ('pending','active'));
  cap := coalesce((public.cv2_setting('max_live_players') #>> '{}')::int, 1);
  if live >= cap then
    raise exception 'You already have % %. That is the max for now.', live, case when live = 1 then 'player' else 'players' end;
  end if;

  insert into public.cv2_players (profile_id, first_name, last_name, jersey, position, height_in, height_target, growth,
    weight, build, avatar, answers, archetype, archetype2, ratings, sliders, slider_ranges, nationality, hometown)
  values (uid, fname, lname, jersey, pos, h, tgt, grow, w, nullif(btrim(p ->> 'build'), ''),
    coalesce(p -> 'avatar', '{}'::jsonb), coalesce(p -> 'answers', '{}'::jsonb), arch, arch2,
    out_r, out_s, out_rng, nat, home)
  returning * into newp;
  return to_jsonb(newp);
end;
$fn$;

create or replace function public.cv2_buy_node(node_id text, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  nid text := node_id;
  pl public.cv2_players;
  nd public.cv2_tree_nodes;
  mt public.cv2_tree_meta;
  new_path text; new_spec text; new_sig text;
  rngs jsonb; bal int;
  side jsonb := coalesce(public.cv2_setting('side_path'), '{}'::jsonb);
  on_side boolean := false;
  price int;
begin
  pl := public.cv2_my_player(for_player);
  select * into nd from public.cv2_tree_nodes where id = nid and active;
  if not found then raise exception 'That skill does not exist.'; end if;
  if exists (select 1 from public.cv2_player_nodes where player_id = pl.id and cv2_player_nodes.node_id = nd.id) then
    raise exception 'You already own %.', nd.name; end if;
  if public.cv2_level_rank(nd.level) > public.cv2_level_rank(pl.level) then
    raise exception '% unlocks at the % level.', nd.name, nd.level; end if;

  price := nd.cost;
  if pl.side_path is not null and nd.path = pl.side_path and pl.path is distinct from nd.path then
    if nd.kind <> 'node' or nd.specialty is not null then
      raise exception '% stays with full % players. Side paths get the plain skills.', nd.name, nd.path; end if;
    if not coalesce((side -> 'tiers' -> pl.level) ? nd.level, false) then
      raise exception '% opens on your side path at the next level.', nd.name; end if;
    on_side := true;
    price := ceil(nd.cost * coalesce((side ->> 'price_mult')::numeric, 1.5))::int;
  end if;

  new_path := pl.path; new_spec := pl.specialty; new_sig := pl.signature;
  if nd.kind = 'signature' then
    if pl.signature is not null then raise exception 'You already picked a signature move.'; end if;
    if nd.path is not null and nd.path not in ('any', 'core') and pl.path is distinct from nd.path then
      raise exception '% is only for the % path.', nd.name, nd.path; end if;
    new_sig := nd.id;
  else
    if exists (select 1 from unnest(nd.requires) r where not exists
        (select 1 from public.cv2_player_nodes pn where pn.player_id = pl.id and pn.node_id = r)
        and not (on_side and exists (select 1 from public.cv2_tree_nodes q where q.id = r and q.kind = 'path' and q.path = nd.path))) then
      raise exception 'You need to unlock the earlier skills first.'; end if;
    if exists (select 1 from public.cv2_player_nodes pn join public.cv2_tree_nodes o on o.id = pn.node_id
        where pn.player_id = pl.id and (o.id = any (nd.excludes) or nd.id = any (o.excludes))) then
      raise exception '% cannot be taken with a skill you already have.', nd.name; end if;
    if nd.path is not null and nd.path <> 'core' and not on_side then
      if pl.path is not null and pl.path <> nd.path then
        raise exception 'You are on the % path. % belongs to the % path.', pl.path, nd.name, nd.path; end if;
      new_path := nd.path;
    end if;
    if nd.specialty is not null then
      select * into mt from public.cv2_tree_meta where kind = 'specialty' and id = nd.specialty;
      if mt.path is not null and new_path is distinct from mt.path then
        raise exception '% needs the % path.', nd.name, mt.path; end if;
      if pl.specialty is not null and pl.specialty <> nd.specialty then
        raise exception 'You already chose a different specialty.'; end if;
      new_spec := nd.specialty;
    end if;
  end if;

  if price > pl.points then
    raise exception 'You need % points for % and you have %.', price, nd.name, pl.points; end if;

  insert into public.cv2_player_nodes (player_id, node_id, cost_paid) values (pl.id, nd.id, price);
  rngs := public.cv2_slider_ranges(pl.id);
  bal := public.cv2_ledger_add(pl.id, -price, 'node', nd.id, null);
  update public.cv2_players set path = new_path, specialty = new_spec, signature = new_sig, slider_ranges = rngs
    where id = pl.id;
  return jsonb_build_object('node_id', nd.id, 'points', bal, 'path', new_path, 'specialty', new_spec,
    'signature', new_sig, 'slider_ranges', rngs, 'cost_paid', price, 'side', on_side);
end;
$fn$;

create or replace function public.cv2_pick_side_path(path_id text, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  want text := nullif(btrim(path_id), '');
  side jsonb := coalesce(public.cv2_setting('side_path'), '{}'::jsonb);
  pl public.cv2_players;
  cost int; bal int;
begin
  pl := public.cv2_my_player(for_player);
  if pl.path is null then raise exception 'Pick your main path first.'; end if;
  if pl.side_path is not null then raise exception 'You already have a side path.'; end if;
  if public.cv2_level_rank(pl.level) < public.cv2_level_rank(coalesce(side ->> 'opens_at', 'college')) then
    raise exception 'Side paths open in %.', coalesce(side ->> 'opens_at', 'college'); end if;
  if want is null or not exists (select 1 from public.cv2_tree_meta where kind = 'path' and id = want) then
    raise exception 'That path does not exist.'; end if;
  if want = pl.path then raise exception 'That is already your main path.'; end if;
  cost := coalesce((side ->> 'open_cost')::int, 0);
  if cost > pl.points then
    raise exception 'A side path costs % points and you have %.', cost, pl.points; end if;
  bal := public.cv2_ledger_add(pl.id, -cost, 'side_path', want, null);
  update public.cv2_players set side_path = want where id = pl.id;
  return jsonb_build_object('side_path', want, 'points', bal, 'cost', cost);
end;
$fn$;

create or replace function public.cv2_set_week(focus text default null, challenge_id text default null, sliders jsonb default null, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  f text := nullif(btrim(focus), '');
  ch text := nullif(btrim(challenge_id), '');
  sl jsonb := sliders;
  pl public.cv2_players;
  sim public.cv2_sims;
  focuses jsonb := public.cv2_setting('focus_ids');
  merged jsonb; k text; v numeric; rng jsonb;
begin
  pl := public.cv2_my_player(for_player);
  select * into sim from public.cv2_sims where status = 'scheduled' order by id limit 1;
  if not found then raise exception 'No sim is scheduled right now.'; end if;
  if sim.scheduled_at is not null and sim.scheduled_at <= now() then
    raise exception 'The sim is about to run. Try again once it finishes.'; end if;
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
  nxt bigint := public.cv2_next_sim_id();
  nxt_seq int := (select s.seq from public.cv2_sims s where s.id = public.cv2_next_sim_id());
begin
  select d2.* into d from public.cv2_choice_card_deals d2
    join public.cv2_players p on p.id = d2.player_id
    where d2.id = did and p.profile_id = uid for update of d2;
  if not found then raise exception 'That card is not yours.'; end if;
  if d.resolved or d.answer is not null then raise exception 'You already answered that card.'; end if;
  if d.deadline_seq is not null and (nxt is null or nxt_seq > d.deadline_seq) then
    raise exception 'That card has expired.'; end if;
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
  uid uuid := public.cv2_uid();
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_college_offers;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_college_offers where id = oid and player_id = pl.id for update;
  if not found then raise exception 'That offer is not yours.'; end if;
  if o.status <> 'offered' then raise exception 'That offer is no longer open.'; end if;
  if pl.college_pick is not null then raise exception 'You already picked %.', pl.college_pick; end if;
  update public.cv2_college_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_college_offers set status = 'declined' where player_id = pl.id and status = 'offered' and id <> o.id;
  update public.cv2_players set college_pick = o.team where id = pl.id;
  return jsonb_build_object('offer_id', o.id, 'team', o.team);
end;
$fn$;

create or replace function public.cv2_pick_contract(offer_id bigint, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  oid bigint := offer_id;
  pl public.cv2_players;
  o public.cv2_contract_offers;
begin
  pl := public.cv2_my_player(for_player);
  select * into o from public.cv2_contract_offers where id = oid and player_id = pl.id for update;
  if not found then raise exception 'That offer is not yours.'; end if;
  if o.status not in ('offered','picked') then raise exception 'That offer is no longer open.'; end if;
  update public.cv2_contract_offers set status = 'picked', picked_at = now() where id = o.id;
  update public.cv2_contract_offers set status = 'offered', picked_at = null
    where player_id = pl.id and season = o.season and status = 'picked' and id <> o.id;
  update public.cv2_players set contract_pick = jsonb_build_object('season', o.season, 'team', o.team) where id = pl.id;
  return jsonb_build_object('offer_id', o.id, 'team', o.team, 'salary', o.salary, 'years', o.years);
end;
$fn$;

create or replace function public.cv2_respec(for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  cost int; refund int; ids text[]; k text; v numeric; rng jsonb;
  rngs jsonb; sl jsonb := '{}'::jsonb; bal int;
begin
  pl := public.cv2_my_player(for_player);
  if pl.respec_until is null or pl.respec_until <= now() then
    raise exception 'Respec is only open for a short time after you move up a level.'; end if;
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
  for k, v in select key, value::numeric from jsonb_each_text(pl.sliders) loop
    rng := rngs -> k;
    sl := sl || jsonb_build_object(k, case when rng is null then v
      else greatest((rng ->> 'lo')::numeric, least((rng ->> 'hi')::numeric, v)) end);
  end loop;
  update public.cv2_players set path = null, specialty = null, signature = null, side_path = null,
    slider_ranges = rngs, sliders = sl, respec_until = null where id = pl.id;
  update public.cv2_player_week set sliders = sl where player_id = pl.id and sim_id = public.cv2_next_sim_id();
  insert into public.cv2_respecs (player_id, level, cost, refunded, node_ids) values (pl.id, pl.level, cost, refund, ids);
  return jsonb_build_object('points', bal, 'cost', cost, 'refunded', refund);
end;
$fn$;

create or replace function public.cv2_declare_window_open() returns boolean
language sql stable security definer set search_path = public as $fn$
  select coalesce((select kind = 'offseason' from public.cv2_sims where status = 'scheduled' order by id limit 1), false)
$fn$;

create or replace function public.cv2_declare_early(declare_flag boolean, for_player uuid default null) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_variable
declare
  uid uuid := public.cv2_uid();
  flag boolean := declare_flag;
  pl public.cv2_players;
begin
  if flag is null then raise exception 'Say yes or no.'; end if;
  pl := public.cv2_my_player(for_player);
  if pl.level <> 'college' then raise exception 'Only college players can enter the draft early.'; end if;
  if not public.cv2_declare_window_open() then
    raise exception 'The draft window is not open right now.'; end if;
  update public.cv2_players set declare_early = flag where id = pl.id;
  return jsonb_build_object('declare_early', flag);
end;
$fn$;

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

create or replace function public.cv2_me(for_player uuid default null) returns jsonb
language plpgsql stable security definer set search_path = public as $fn$
declare
  uid uuid := public.cv2_uid();
  pl public.cv2_players;
  nxt public.cv2_sims;
  prev public.cv2_sims;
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
    'player', to_jsonb(pl),
    'players', public.cv2_my_players(),
    'max_players', coalesce((public.cv2_setting('max_live_players') #>> '{}')::int, 1),
    'last_sim', to_jsonb(prev),
    'recent_cards', coalesce((select jsonb_agg(to_jsonb(d) order by d.resolved_at desc) from
        (select * from public.cv2_choice_card_deals where player_id = pl.id and resolved
          order by resolved_at desc nulls last limit 3) d), '[]'::jsonb),
    'next_sim', to_jsonb(nxt),
    'declare_open', public.cv2_declare_window_open() and pl.level = 'college' and pl.status in ('pending','active'),
    'nodes', coalesce((select jsonb_agg(node_id) from public.cv2_player_nodes where player_id = pl.id), '[]'::jsonb),
    'week', (select to_jsonb(w) from public.cv2_player_week w where w.player_id = pl.id and w.sim_id = nxt.id),
    'challenge_offers', coalesce((select jsonb_agg(to_jsonb(o)) from public.cv2_challenge_offers o
        where o.player_id = pl.id and o.sim_id = nxt.id), '[]'::jsonb),
    'open_cards', coalesce((select jsonb_agg(to_jsonb(d) order by d.id) from public.cv2_choice_card_deals d
        where d.player_id = pl.id and not d.resolved), '[]'::jsonb),
    'college_offers', coalesce((select jsonb_agg(to_jsonb(c) order by c.id) from public.cv2_college_offers c
        where c.player_id = pl.id and c.status in ('offered','picked')), '[]'::jsonb),
    'contract_offers', coalesce((select jsonb_agg(to_jsonb(c) order by c.salary desc) from public.cv2_contract_offers c
        where c.player_id = pl.id and c.status in ('offered','picked')), '[]'::jsonb),
    'ledger', coalesce((select jsonb_agg(to_jsonb(l)) from (select * from public.cv2_point_ledger
        where player_id = pl.id order by id desc limit 20) l), '[]'::jsonb)
  );
end;
$fn$;

create or replace function public.cv2_require_admin() returns uuid
language plpgsql stable security definer set search_path = public as $fn$
declare uid uuid := public.cv2_uid();
begin
  if not exists (select 1 from public.cv2_profiles where id = uid and is_admin) then
    raise exception 'Only admins can do that.'; end if;
  return uid;
end;
$fn$;

create or replace function public.cv2_admin_status() returns jsonb
language plpgsql stable security definer set search_path = public as $fn$
begin
  perform public.cv2_require_admin();
  return jsonb_build_object(
    'sims_paused', coalesce((public.cv2_setting('sims_paused') #>> '{}')::boolean, false),
    'run_now_requested', public.cv2_setting('run_now_requested') #>> '{}',
    'next_sim', (select to_jsonb(s) from public.cv2_sims s where s.status = 'scheduled' order by s.id limit 1),
    'recent_sims', coalesce((select jsonb_agg(to_jsonb(s) order by s.id desc) from
        (select * from public.cv2_sims order by id desc limit 30) s), '[]'::jsonb));
end;
$fn$;

create or replace function public.cv2_admin_set(key text, value jsonb) returns jsonb
language plpgsql security definer set search_path = public as $fn$
#variable_conflict use_column
declare
  k text := cv2_admin_set.key;
  v jsonb := cv2_admin_set.value;
begin
  perform public.cv2_require_admin();
  if k = 'sims_paused' then
    if v is null or jsonb_typeof(v) <> 'boolean' then raise exception 'sims_paused must be true or false.'; end if;
  elsif k = 'run_now_requested' then
    if v is null or jsonb_typeof(v) = 'null' then
      v := 'null'::jsonb;
    elsif jsonb_typeof(v) <> 'string' then
      raise exception 'run_now_requested must be a time.';
    else
      begin
        v := to_jsonb((v #>> '{}')::timestamptz);
      exception when others then
        raise exception 'run_now_requested must be a time.';
      end;
    end if;
  else
    raise exception 'You cannot change %.', coalesce(k, 'that');
  end if;
  insert into public.cv2_settings (key, value, updated_at) values (k, v, now())
  on conflict (key) do update set value = excluded.value, updated_at = now();
  return public.cv2_admin_status();
end;
$fn$;

-- Fans v2 (same as migrations/2026-12-16-fans.sql)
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
