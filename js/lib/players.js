import { rpc } from './supabase.js?v=996be4daca';

const KEY = 'cv_player_id';
let mine = null;

export function chosenPlayerId() {
  const fromUrl = new URLSearchParams(location.search).get('p');
  if (fromUrl) return fromUrl;
  try { return localStorage.getItem(KEY); } catch { return null; }
}

export function rememberPlayer(id) {
  try {
    if (id) localStorage.setItem(KEY, id);
    else localStorage.removeItem(KEY);
  } catch {}
}

export function loadMyPlayers(fresh = false) {
  if (!mine || fresh) {
    mine = Promise.all([
      rpc('cv2_my_players'),
      rpc('cv2_setting', { k: 'max_live_players' }).catch(() => 1),
    ]).then(([players, cap]) => ({ players: Array.isArray(players) ? players : [], cap: Number(cap) || 1 }));
    mine.catch(() => { mine = null; });
  }
  return mine;
}

export function playerHref(id) {
  return 'me.html?p=' + encodeURIComponent(id);
}

export function overall(ratings) {
  const vals = Object.entries(ratings || {})
    .filter(([k, v]) => typeof v === 'number' && !['3pUsage', 'Fouling'].includes(k))
    .map(([, v]) => v);
  return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
}

const PLAYER_ACTIONS = new Set(['cv2_buy_node', 'cv2_set_week', 'cv2_pick_college', 'cv2_pick_contract',
  'cv2_respec', 'cv2_declare_early', 'cv2_pick_side_path', 'cv2_my_move', 'cv2_request_move', 'cv2_withdraw_move',
  'cv2_pick_transfer', 'cv2_rank_trade']);

export async function loadMe() {
  const id = chosenPlayerId();
  if (id) {
    try {
      return await rpc('cv2_me', { for_player: id });
    } catch {
      rememberPlayer(null);
    }
  }
  return rpc('cv2_me');
}

export function callForPlayer(name, args, playerId) {
  return rpc(name, PLAYER_ACTIONS.has(name) && playerId ? { ...args, for_player: playerId } : args);
}
