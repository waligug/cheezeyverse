create or replace function public.cv2_my_player_ids() returns setof uuid
language sql stable security definer set search_path = public as $fn$
  select id from public.cv2_players where profile_id = auth.uid()
$fn$;

do $do$
declare t text;
begin
  for t in select tablename from pg_tables where schemaname = 'public' and tablename like 'cv2\_%' loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
  end loop;
end
$do$;

grant usage on schema public to anon, authenticated, service_role;
grant all on all tables in schema public to service_role;
grant all on all sequences in schema public to service_role;

grant select (id, display_name, avatar_url) on public.cv2_profiles to anon, authenticated;
grant select (id, profile_id, first_name, last_name, jersey, position, height_in, height_target, growth, weight, build,
  avatar, archetype, archetype2, level, status, team, game_player_id, path, specialty, signature, college_pick, contract_pick, public_id, fans, side_path, mood, hometown, start_boost, move_eligible, move_watch, created_at)
  on public.cv2_players to anon, authenticated;
grant select on public.cv2_tree_meta, public.cv2_tree_nodes, public.cv2_player_nodes, public.cv2_sims, public.cv2_settings,
  public.cv2_draft_board, public.cv2_draft_picks, public.cv2_news, public.cv2_challenge_results
  to anon, authenticated;
grant select on public.cv2_player_week, public.cv2_challenge_offers, public.cv2_choice_card_deals,
  public.cv2_point_ledger, public.cv2_college_offers, public.cv2_contract_offers, public.cv2_respecs, public.cv2_move_requests, public.cv2_transfer_offers to authenticated;

do $do$
declare t text;
begin
  for t in select unnest(array['cv2_profiles','cv2_tree_meta','cv2_tree_nodes','cv2_sims','cv2_settings',
      'cv2_draft_board','cv2_draft_picks','cv2_news','cv2_challenge_results']) loop
    execute format('drop policy if exists %I on public.%I', t || '_read', t);
    execute format('create policy %I on public.%I for select to anon, authenticated using (true)', t || '_read', t);
  end loop;
  for t in select unnest(array['cv2_player_week','cv2_challenge_offers','cv2_choice_card_deals',
      'cv2_point_ledger','cv2_college_offers','cv2_contract_offers','cv2_respecs','cv2_move_requests','cv2_transfer_offers']) loop
    execute format('drop policy if exists %I on public.%I', t || '_own', t);
    execute format('create policy %I on public.%I for select to authenticated using (player_id in (select public.cv2_my_player_ids()))', t || '_own', t);
  end loop;
end
$do$;

drop policy if exists cv2_players_read on public.cv2_players;
create policy cv2_players_read on public.cv2_players for select to anon, authenticated
  using (status <> 'pending' or profile_id = auth.uid());

drop policy if exists cv2_player_nodes_read on public.cv2_player_nodes;
create policy cv2_player_nodes_read on public.cv2_player_nodes for select to anon, authenticated
  using (exists (select 1 from public.cv2_players p where p.id = player_id and (p.status <> 'pending' or p.profile_id = auth.uid())));

do $do$
declare f record;
begin
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname like 'cv2\_%' loop
    execute format('revoke all on function %s from public, anon, authenticated', f.sig);
    execute format('grant execute on function %s to service_role', f.sig);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_create_player','cv2_buy_node','cv2_set_week','cv2_answer_card',
        'cv2_pick_college','cv2_pick_contract','cv2_respec','cv2_declare_early','cv2_me','cv2_my_players','cv2_pick_side_path','cv2_ensure_profile','cv2_my_player_ids','cv2_setting','cv2_next_sim_id',
        'cv2_uid','cv2_int','cv2_level_rank','cv2_admin_status','cv2_admin_set',
        'cv2_request_move','cv2_withdraw_move','cv2_pick_transfer','cv2_rank_trade','cv2_my_move','cv2_summer_step','cv2_pin_trait') loop
    execute format('grant execute on function %s to authenticated', f.sig);
  end loop;
  for f in select p.oid::regprocedure as sig from pg_proc p join pg_namespace n on n.oid = p.pronamespace
      where n.nspname = 'public' and p.proname in ('cv2_my_player_ids','cv2_setting','cv2_level_rank','cv2_next_sim_id') loop
    execute format('grant execute on function %s to anon', f.sig);
  end loop;
end
$do$;

-- Fans v2 (same as migrations/2026-12-16-fans.sql)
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
