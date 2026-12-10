import { getJson } from './data.js?v=852d1f1cae';
import { getConfig, rpc, select } from './supabase.js?v=ecf5a7fe9a';

function fromRow(row) {
  return {
    id: row.id, season: row.season, day: row.number, status: row.status, kind: row.kind,
    games: row.summary?.games ?? null, started: row.started_at, finished: row.finished_at,
    note: row.summary?.note || row.summary?.error || '',
  };
}

export async function isLive() {
  return Boolean(await getConfig());
}

export async function fetchAdminStatus() {
  if (!(await isLive())) {
    const log = await getJson('sim-log.json');
    return { live: false, sims_paused: false, run_now_requested: null, sims: log.sims };
  }
  const status = await rpc('cv2_admin_status');
  return { live: true, ...status, sims: (status.recent_sims || []).map(fromRow) };
}

export async function fetchSimLog() {
  if (!(await isLive())) return getJson('sim-log.json');
  const rows = await select('cv2_sims', 'select=*&order=id.desc&limit=30');
  return { sims: rows.map(fromRow) };
}

export const pauseSims = () => rpc('cv2_admin_set', { key: 'sims_paused', value: true });
export const resumeSims = () => rpc('cv2_admin_set', { key: 'sims_paused', value: false });
export const runSimNow = () => rpc('cv2_admin_set', { key: 'run_now_requested', value: new Date().toISOString() });
