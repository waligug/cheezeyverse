-- Pacing RPCs (loaded after functions_windows.sql and before policies.sql).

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
