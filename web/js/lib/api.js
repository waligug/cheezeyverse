import { getJson } from './data.js';

export async function fetchSimLog() {
  return getJson('sim-log.json');
}

// TODO: wire these to the Supabase admin functions once db/ lands.
export async function pauseSims() {
  return { ok: false, todo: true };
}

export async function resumeSims() {
  return { ok: false, todo: true };
}

export async function runSimNow() {
  return { ok: false, todo: true };
}
