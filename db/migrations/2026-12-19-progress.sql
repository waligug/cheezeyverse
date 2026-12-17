-- Cheezeyverse v2: WP5 owner progress snapshot, training/trust readout flag, and trait pin RPC (2026-12-19).
-- Applied inside a transaction by the migrate tool (no begin/commit here). Safe to apply twice.
set local lock_timeout = '3s';

insert into public.cv2_settings(key, value) values ('trait_loadout_v1', 'false'::jsonb)
on conflict (key) do nothing;

alter table public.cv2_players
  add column if not exists pinned_trait text,
  add column if not exists owner_progress jsonb not null default '{}'::jsonb;

alter table public.cv2_players enable row level security;

revoke select (pinned_trait, owner_progress), insert (pinned_trait, owner_progress), update (pinned_trait, owner_progress)
  on public.cv2_players from public, anon, authenticated;
grant select (pinned_trait, owner_progress), update (pinned_trait, owner_progress)
  on public.cv2_players to service_role;

do $check$
declare r text; c text;
begin
  foreach r in array array['anon','authenticated'] loop
    foreach c in array string_to_array('pinned_trait, owner_progress', ', ') loop
      if has_column_privilege(r, 'public.cv2_players', c, 'SELECT,INSERT,UPDATE') then
        raise exception 'Unexpected grants for % on %', r, c;
      end if;
    end loop;
  end loop;
end;
$check$;

insert into public.cv2_settings(key, value) values ('progress_view_v1', 'false'::jsonb)
on conflict (key) do nothing;

create or replace function public.cv2_pin_trait(trait_id text, expected_sim bigint, for_player uuid)
returns jsonb language plpgsql security definer set search_path = public as $q$
declare p public.cv2_players; s public.cv2_sims; ids jsonb;
begin
  if for_player is null or expected_sim is null then raise exception 'Reload your player.'; end if;
  p := public.cv2_my_player(for_player);
  s := public.cv2_lock_sim(expected_sim);
  if p.status <> 'active' or public.cv2_setting('trait_loadout_v1') is distinct from 'true'::jsonb
  then raise exception 'Trait selection is closed.'; end if;
  ids := p.owner_progress #> '{traits,earned}';
  if trait_id is not null and (jsonb_typeof(ids) = 'array' and ids ? trait_id
    and trait_id in ('sniper','bucket','glass','putback','general','pickpocket',
                     'swatter','magnet','ironman','double','stopper','money')) is not true
  then raise exception 'Earn Bronze before pinning this trait.'; end if;
  update public.cv2_players set pinned_trait = trait_id where id = p.id;
  perform public.cv2_check_clock(s);
  return jsonb_build_object('pinned_trait', trait_id, 'sim_id', s.id);
end;
$q$;

revoke all on function public.cv2_pin_trait(text, bigint, uuid) from public, anon, authenticated;
grant execute on function public.cv2_pin_trait(text, bigint, uuid) to service_role, authenticated;

notify pgrst, 'reload schema';
