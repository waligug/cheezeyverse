const cache = new Map();
const base = new URL('../../data/', import.meta.url);
const SESSION_PREFIX = 'cv2.json:';
const UNIVERSE_TTL = 15_000;
const DATA_TTL = 60_000;

function isReload() {
  try {
    return globalThis.performance?.getEntriesByType?.('navigation')?.[0]?.type === 'reload';
  } catch { return false; }
}

const bypassSession = isReload();
const REVALIDATE_KEY = 'cv2.revalidate';
// After a publication is spotted, skip the HTTP cache too. A reload that follows keeps doing that for its page load.
let revalidate = (() => {
  try {
    const on = Boolean(window.sessionStorage.getItem(REVALIDATE_KEY));
    window.sessionStorage.removeItem(REVALIDATE_KEY);
    return on;
  } catch { return false; }
})();

function sessionStore() {
  try {
    return typeof window !== 'undefined' ? window.sessionStorage : null;
  } catch { return null; }
}

function universeStamp(u) {
  if (!u || typeof u !== 'object') return '';
  return [u.sim_id, u.season, u.day, u.phase, u.next_sim_at, u.generated_at, u.updated_at]
    .filter((v) => v != null && v !== '')
    .join('|');
}

function sessionKey(path, stamp = '') {
  return SESSION_PREFIX + (sampleAllowed() ? 's:' : 'l:') + (stamp ? stamp + ':' : '') + path;
}

function readSession(path, ttl, stamp = '') {
  if (bypassSession) return null;
  const store = sessionStore();
  if (!store) return null;
  try {
    const raw = store.getItem(sessionKey(path, stamp));
    if (!raw) return null;
    const entry = JSON.parse(raw);
    if (!entry || typeof entry.t !== 'number' || Date.now() - entry.t > ttl) return null;
    return entry.v;
  } catch { return null; }
}

function writeSession(path, value, stamp = '') {
  const store = sessionStore();
  if (!store) return;
  try {
    store.setItem(sessionKey(path, stamp), JSON.stringify({ t: Date.now(), v: value }));
  } catch { /* quota or storage disabled */ }
}

const LAST_GOOD_KEY = 'cv2.lastGood';

function noteGood(path, data) {
  if ((path !== 'universe.json' && path !== 'home.json') || !data || typeof data !== 'object') return;
  try {
    const store = typeof window !== 'undefined' ? window.localStorage : null;
    if (!store) return;
    const prev = JSON.parse(store.getItem(LAST_GOOD_KEY) || '{}');
    const next = path === 'universe.json' ? { ...prev, season: data.season, day: data.day, seen: Date.now() } : { ...prev, ran_at: data.ran_at || prev.ran_at };
    store.setItem(LAST_GOOD_KEY, JSON.stringify(next));
  } catch { /* storage blocked */ }
}

export function lastGood() {
  try {
    const got = JSON.parse((typeof window !== 'undefined' && window.localStorage?.getItem(LAST_GOOD_KEY)) || 'null');
    return got && typeof got === 'object' && got.seen ? got : null;
  } catch { return null; }
}

export class NoDataError extends Error {
  constructor() {
    super('No season data yet');
    this.name = 'NoDataError';
  }
}

export const isNoData = (error) => error instanceof NoDataError;

async function tryFetch(path) {
  const res = await fetch(new URL(path, base), revalidate ? { cache: 'no-cache' } : undefined);
  if (!res.ok) throw Object.assign(new Error(path + ' ' + res.status), { status: res.status });
  return res.json();
}

function fetchJson(path, ttl = DATA_TTL, stamp = '', keep = () => true) {
  const cached = readSession(path, ttl, stamp);
  if (cached !== null) return Promise.resolve(cached).then((data) => { keep(data); return data; });
  const real = tryFetch(path);
  const req = sampleAllowed() ? real.catch(() => tryFetch('sample/' + path)) : real;
  return req.then((data) => { if (keep(data)) { writeSession(path, data, stamp); noteGood(path, data); } return data; });
}

const UNIVERSE = 'universe.json';
// drawn: the universe this page drew with. current: the newest one any read fetched. Universe reads are numbered so
// a slow old reply cannot overwrite a newer one, and every change of stamp drops the memory entries made under the old.
let drawn = null;
let current = null;
let asked = 0;
let applied = 0;

function dropChildren() {
  for (const key of [...cache.keys()]) if (key !== UNIVERSE) cache.delete(key);
}

function noteUniverse(u, n) {
  if (n < applied) return false;
  applied = n;
  const s = universeStamp(u);
  if (current !== null && s !== current) dropChildren();
  current = s;
  if (drawn === null) drawn = s;
  return true;
}

export function sampleAllowed(loc = globalThis.location) {
  if (!loc) return false;
  return ['localhost', '127.0.0.1'].includes(loc.hostname) || new URLSearchParams(loc.search).has('sample');
}

export function getJson(path) {
  const hit = cache.get(path);
  if (hit && Date.now() - hit.t <= (path === UNIVERSE ? UNIVERSE_TTL : DATA_TTL)) return hit.p;
  const n = path === UNIVERSE ? ++asked : 0;
  const pending = path === UNIVERSE
    ? fetchJson(path, UNIVERSE_TTL, '', (u) => noteUniverse(u, n)).catch((error) => { throw error.status === 404 ? new NoDataError() : error; })
    : getJson(UNIVERSE).then((u) => fetchJson(path, DATA_TTL, universeStamp(u)));
  cache.set(path, { p: pending, t: Date.now() });
  pending.catch((error) => { if (!isNoData(error) && cache.get(path)?.p === pending) cache.delete(path); });
  return pending;
}

/** Asks the server for universe.json again. True when a new sim was published since this page drew its data;
 * then every memory entry is dropped and later fetches skip the HTTP cache. The caller redraws, so the new universe
 * counts as drawn from then on. Never throws. */
export async function checkPublished() {
  const hit = cache.get(UNIVERSE);
  if (!hit) return false;
  await hit.p.catch(() => null);
  if (drawn === null) return false;
  const was = revalidate;
  revalidate = true;
  const n = ++asked;
  let now;
  try {
    now = await tryFetch(UNIVERSE).catch((error) => (sampleAllowed() ? tryFetch('sample/' + UNIVERSE) : Promise.reject(error)));
  } catch {
    revalidate = was;
    return false;
  }
  const changed = universeStamp(now) !== drawn;
  if (changed) {
    dropChildren();
    drawn = universeStamp(now);
    try { window.sessionStorage.setItem(REVALIDATE_KEY, '1'); } catch { /* storage blocked */ }
  } else revalidate = was;
  if (noteUniverse(now, n)) {
    cache.set(UNIVERSE, { p: Promise.resolve(now), t: Date.now() });
    writeSession(UNIVERSE, now);
    noteGood(UNIVERSE, now);
  }
  return changed;
}

export function hasUniverse() {
  return getJson(UNIVERSE).then(() => true, (error) => {
    if (isNoData(error)) return false;
    throw error;
  });
}

export const emptyUniverse = () => ({ season: null, day: 0, phase: 'preseason', next_sim_at: null, leagues: [] });

export async function loadUniverse({ orEmpty = false } = {}) {
  const universe = await getJson(UNIVERSE).catch((error) => {
    if (orEmpty && isNoData(error)) return emptyUniverse();
    throw error;
  });
  const teams = {};
  for (const league of universe.leagues) {
    for (const team of league.teams) teams[team.id] = { ...team, league: league.key };
  }
  return { universe, teams };
}

export function param(name, fallback = '') {
  return new URLSearchParams(location.search).get(name) || fallback;
}

export function setParams(values) {
  const params = new URLSearchParams(location.search);
  for (const [key, value] of Object.entries(values)) {
    if (value) params.set(key, value); else params.delete(key);
  }
  const query = params.toString();
  history.replaceState(null, '', location.pathname + (query ? '?' + query : ''));
}
