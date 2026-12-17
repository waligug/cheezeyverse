-- WP5 SQL assertions: private column grants, default flags, and cv2_pin_trait rules.
-- Run after schema + functions + functions_windows + functions_pacing + policies (or after 2026-12-19-progress.sql).
do $test$
declare
  v_prog jsonb;
  v_load jsonb;
begin
  select value into v_prog from public.cv2_settings where key = 'progress_view_v1';
  select value into v_load from public.cv2_settings where key = 'trait_loadout_v1';
  if v_prog is distinct from 'false'::jsonb then
    raise exception 'progress_view_v1 must default to false, got %', v_prog;
  end if;
  if v_load is distinct from 'false'::jsonb then
    raise exception 'trait_loadout_v1 must default to false, got %', v_load;
  end if;
  if has_column_privilege('anon', 'public.cv2_players', 'pinned_trait', 'SELECT,INSERT,UPDATE') then
    raise exception 'anon must not have access to pinned_trait';
  end if;
  if has_column_privilege('anon', 'public.cv2_players', 'owner_progress', 'SELECT,INSERT,UPDATE') then
    raise exception 'anon must not have access to owner_progress';
  end if;
  if has_column_privilege('authenticated', 'public.cv2_players', 'pinned_trait', 'SELECT,INSERT,UPDATE') then
    raise exception 'authenticated must not have direct access to pinned_trait';
  end if;
  if has_column_privilege('authenticated', 'public.cv2_players', 'owner_progress', 'SELECT,INSERT,UPDATE') then
    raise exception 'authenticated must not have direct access to owner_progress';
  end if;
  if has_function_privilege('anon', 'public.cv2_pin_trait(text,bigint,uuid)', 'EXECUTE') then
    raise exception 'anon must not execute cv2_pin_trait';
  end if;
  if not has_function_privilege('authenticated', 'public.cv2_pin_trait(text,bigint,uuid)', 'EXECUTE') then
    raise exception 'authenticated must be able to execute cv2_pin_trait';
  end if;
  if not has_function_privilege('service_role', 'public.cv2_pin_trait(text,bigint,uuid)', 'EXECUTE') then
    raise exception 'service_role must be able to execute cv2_pin_trait';
  end if;
end;
$test$;
