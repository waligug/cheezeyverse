const cache = new Map();
const base = new URL('../../data/', import.meta.url);

async function tryFetch(path) {
  const res = await fetch(new URL(path, base));
  if (!res.ok) throw new Error(path + ' ' + res.status);
  return res.json();
}

export function sampleAllowed(loc = globalThis.location) {
  if (!loc) return false;
  return ['localhost', '127.0.0.1'].includes(loc.hostname) || new URLSearchParams(loc.search).has('sample');
}

export function getJson(path) {
  if (!cache.has(path)) {
    const real = tryFetch(path);
    const pending = sampleAllowed() ? real.catch(() => tryFetch('sample/' + path)) : real;
    cache.set(path, pending);
    pending.catch(() => cache.delete(path));
  }
  return cache.get(path);
}

export async function loadUniverse() {
  const universe = await getJson('universe.json');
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
