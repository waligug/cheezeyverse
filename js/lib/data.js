const cache = new Map();
const base = new URL('../../data/', import.meta.url);

export class NoDataError extends Error {
  constructor() {
    super('No season data yet');
    this.name = 'NoDataError';
  }
}

export const isNoData = (error) => error instanceof NoDataError;

async function tryFetch(path) {
  const res = await fetch(new URL(path, base));
  if (!res.ok) throw Object.assign(new Error(path + ' ' + res.status), { status: res.status });
  return res.json();
}

function fetchJson(path) {
  const real = tryFetch(path);
  return sampleAllowed() ? real.catch(() => tryFetch('sample/' + path)) : real;
}

const UNIVERSE = 'universe.json';

export function sampleAllowed(loc = globalThis.location) {
  if (!loc) return false;
  return ['localhost', '127.0.0.1'].includes(loc.hostname) || new URLSearchParams(loc.search).has('sample');
}

export function getJson(path) {
  if (!cache.has(path)) {
    const pending = path === UNIVERSE
      ? fetchJson(path).catch((error) => { throw error.status === 404 ? new NoDataError() : error; })
      : hasUniverse().then((ok) => { if (!ok) throw new NoDataError(); return fetchJson(path); });
    cache.set(path, pending);
    pending.catch((error) => { if (!isNoData(error)) cache.delete(path); });
  }
  return cache.get(path);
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
