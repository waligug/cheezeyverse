import assert from 'node:assert/strict';
import { sampleAllowed } from './data.js';

const at = (url) => { const u = new URL(url); return { hostname: u.hostname, search: u.search }; };
assert.equal(sampleAllowed(at('http://localhost:8000/index.html')), true);
assert.equal(sampleAllowed(at('http://127.0.0.1/player.html?id=p_1')), true);
assert.equal(sampleAllowed(at('https://waligug.github.io/cheezeyverse/')), false);
assert.equal(sampleAllowed(at('https://waligug.github.io/cheezeyverse/?sample')), true);
assert.equal(sampleAllowed(undefined), false);
console.log('ok data.test');

const fresh = async (files, loc) => {
  const calls = [];
  globalThis.location = loc;
  globalThis.fetch = async (url) => {
    const path = String(url).split('/data/')[1];
    calls.push(path);
    return path in files ? { ok: true, status: 200, json: async () => files[path] } : { ok: false, status: files.__status || 404, json: async () => ({}) };
  };
  const mod = await import('./data.js?t=' + Math.random());
  return { mod, calls };
};
const uni = { season: 1, day: 2, leagues: [{ key: 'prep', teams: [{ id: 'AAA' }] }] };

{
  const { mod, calls } = await fresh({}, at('https://waligug.github.io/cheezeyverse/'));
  assert.equal(await mod.hasUniverse(), false);
  await assert.rejects(mod.loadUniverse(), (e) => mod.isNoData(e));
  await assert.rejects(mod.getJson('home.json'), (e) => e instanceof mod.NoDataError);
  await assert.rejects(mod.getJson('players/index.json'), mod.NoDataError);
  const empty = await mod.loadUniverse({ orEmpty: true });
  assert.deepEqual(empty.universe.leagues, []);
  assert.deepEqual(empty.teams, {});
  assert.deepEqual(calls, ['universe.json']);
}
{
  const { mod, calls } = await fresh({ 'universe.json': uni, 'home.json': { day: 2 } }, at('https://waligug.github.io/cheezeyverse/'));
  assert.equal(await mod.hasUniverse(), true);
  assert.equal((await mod.loadUniverse()).teams.AAA.league, 'prep');
  assert.equal((await mod.getJson('home.json')).day, 2);
  await assert.rejects(mod.getJson('records.json'), (e) => !mod.isNoData(e) && e.status === 404);
  assert.deepEqual(calls, ['universe.json', 'home.json', 'records.json']);
}
{
  const { mod } = await fresh({ __status: 500 }, at('https://waligug.github.io/cheezeyverse/'));
  await assert.rejects(mod.hasUniverse(), (e) => !mod.isNoData(e) && e.status === 500);
}
{
  const { mod, calls } = await fresh({ 'sample/universe.json': uni, 'sample/home.json': { day: 9 } }, at('http://localhost:8000/'));
  assert.equal(await mod.hasUniverse(), true);
  assert.equal((await mod.getJson('home.json')).day, 9);
  assert.deepEqual(calls, ['universe.json', 'sample/universe.json', 'home.json', 'sample/home.json']);
}
{
  const { mod } = await fresh({}, at('http://localhost:8000/'));
  assert.equal(await mod.hasUniverse(), false);
}
console.log('ok data.test no-data');

const memStore = () => {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => m.set(k, String(v)),
    removeItem: (k) => m.delete(k),
    clear: () => m.clear(),
    _map: m,
  };
};

// Session cache: hit across fresh module loads, expiry, reload, SecurityError, sim publish invalidation
const origWindow = globalThis.window;
const origPerf = globalThis.performance;
try {
  const store = memStore();
  globalThis.window = { sessionStorage: store };
  globalThis.performance = { getEntriesByType: () => [{ type: 'navigate' }] };
  const url = at('https://waligug.github.io/cheezeyverse/');
  const u1 = { season: 2, day: 10, phase: 'regular', next_sim_at: '2026-12-16T01:00:00Z', leagues: [{ key: 'prep', teams: [{ id: 'AAA' }] }] };
  const u2 = { season: 2, day: 11, phase: 'regular', next_sim_at: '2026-12-17T01:00:00Z', leagues: [{ key: 'prep', teams: [{ id: 'AAA' }] }] };

  // 1. Populates cache and serves hit on next page (fresh module load)
  {
    const { mod, calls } = await fresh({ 'universe.json': u1, 'home.json': { day: 10 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 10);
    assert.deepEqual(calls, ['universe.json', 'home.json']);
  }
  {
    const { mod, calls } = await fresh({ 'universe.json': u1, 'home.json': { day: 10 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 10);
    assert.deepEqual(calls, []);
  }

  // 2. Expiry: stale universe entry re-fetches and does not mask HTTP 500
  for (const [k, v] of store._map.entries()) {
    const parsed = JSON.parse(v);
    parsed.t -= 120_000;
    store._map.set(k, JSON.stringify(parsed));
  }
  {
    const { mod, calls } = await fresh({ __status: 500 }, url);
    await assert.rejects(mod.hasUniverse(), (e) => !mod.isNoData(e) && e.status === 500);
    assert.deepEqual(calls, ['universe.json']);
  }

  // 3. Sim publication: when universe.json updates to day 11, home.json misses old day-10 cache
  store.clear();
  {
    const { mod } = await fresh({ 'universe.json': u1, 'home.json': { day: 10 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 10);
  }
  // Expire only universe.json (sim published while home.json is still within its 60s TTL)
  for (const [k, v] of store._map.entries()) {
    if (k.endsWith('universe.json')) {
      const parsed = JSON.parse(v);
      parsed.t -= 30_000;
      store._map.set(k, JSON.stringify(parsed));
    }
  }
  {
    const { mod, calls } = await fresh({ 'universe.json': u2, 'home.json': { day: 11 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 11);
    assert.deepEqual(calls, ['universe.json', 'home.json']);
  }

  // 4. Reload bypasses session cache completely
  globalThis.performance = { getEntriesByType: () => [{ type: 'reload' }] };
  {
    const { mod, calls } = await fresh({ 'universe.json': u2, 'home.json': { day: 11 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 11);
    assert.deepEqual(calls, ['universe.json', 'home.json']);
  }

  // 5. Blocked storage (SecurityError on sessionStorage getter) never breaks fetches
  globalThis.performance = { getEntriesByType: () => [{ type: 'navigate' }] };
  const blocked = {};
  Object.defineProperty(blocked, 'sessionStorage', {
    get() { throw Object.assign(new Error('Blocked'), { name: 'SecurityError' }); },
  });
  globalThis.window = blocked;
  {
    const { mod, calls } = await fresh({ 'universe.json': u1, 'home.json': { day: 10 } }, url);
    assert.equal((await mod.getJson('home.json')).day, 10);
    assert.deepEqual(calls, ['universe.json', 'home.json']);
  }
} finally {
  if (origWindow === undefined) delete globalThis.window;
  else globalThis.window = origWindow;
  globalThis.performance = origPerf;
}
console.log('ok data.test session-cache');

// Review 2, finding 14: memory entries expire like session ones, and a publication check drops stale entries.
{
  const url = at('https://waligug.github.io/cheezeyverse/');
  const realNow = Date.now;
  const files = { 'universe.json': { season: 2, day: 1, leagues: [] }, 'home.json': { day: 1 } };
  const opts = [];
  const { mod, calls } = await fresh(files, url);
  const wrapped = globalThis.fetch;
  globalThis.fetch = (u, o) => { opts.push(o?.cache || 'default'); return wrapped(u, o); };
  try {
    assert.equal((await mod.getJson('home.json')).day, 1);
    assert.equal(await mod.checkPublished(), false, 'same stamp: nothing to do');
    assert.equal((await mod.getJson('home.json')).day, 1);
    assert.deepEqual(calls, ['universe.json', 'home.json', 'universe.json'], 'an unchanged check keeps the memory entries');
    files['universe.json'] = { season: 2, day: 2, leagues: [] };
    files['home.json'] = { day: 2 };
    assert.equal(await mod.checkPublished(), true, 'a new publication is spotted');
    assert.equal((await mod.getJson('home.json')).day, 2, 'and stale memory entries are gone');
    assert.equal((await mod.getJson('universe.json')).day, 2);
    assert.equal(opts.at(-1), 'no-cache', 'after a publication, fetches skip the HTTP cache');
    calls.length = 0;
    files['universe.json'] = { season: 2, day: 3, leagues: [] };
    files['home.json'] = { day: 3 };
    const t0 = realNow();
    Date.now = () => t0 + 17 * 60_000;
    assert.equal((await mod.getJson('home.json')).day, 3, 'a page left open 17 minutes does not serve the old memory entry');
    assert.deepEqual(calls, ['universe.json', 'home.json']);
  } finally {
    Date.now = realNow;
  }
  {
    const { mod: m2 } = await fresh({ 'universe.json': uni }, url);
    assert.equal(await m2.checkPublished(), false, 'nothing loaded yet: nothing to check');
    globalThis.fetch = async () => { throw new Error('offline'); };
    await m2.getJson('universe.json').catch(() => null);
    assert.equal(await m2.checkPublished(), false, 'offline check never throws');
  }
  console.log('ok data.test publication');
}

// Review 3, finding 12: a new universe read by the page drops older child entries, and checkPublished compares against
// the universe the page was drawn with, not the newest one some other read fetched.
{
  const url = at('https://waligug.github.io/cheezeyverse/');
  const realNow = Date.now;
  let time = 1;
  let day = 1;
  const { mod } = await fresh({}, url);
  globalThis.fetch = async () => ({ ok: true, json: async () => ({ day }) });
  Date.now = () => time;
  try {
    assert.equal((await mod.getJson('players/P.json')).day, 1);
    time += 16_000;
    day = 2;
    assert.equal((await mod.getJson('universe.json')).day, 2);
    assert.equal((await mod.getJson('players/P.json')).day, 2, 'a new universe drops the old player entry');
    assert.equal(await mod.checkPublished(), true, 'the page was drawn with day 1, so day 2 is news');
    assert.equal(await mod.checkPublished(), false, 'once handled, the same day is not news again');
    day = 3;
    assert.equal(await mod.checkPublished(), true);
    assert.equal((await mod.getJson('players/P.json')).day, 3);

    // An old universe reply that lands after a newer one never wins.
    const gates = [];
    globalThis.fetch = () => new Promise((res) => gates.push((d) => res({ ok: true, json: async () => ({ day: d }) })));
    time += 16_000;
    const slow = mod.getJson('universe.json');
    time += 16_000;
    const quick = mod.getJson('universe.json');
    gates[1](5);
    assert.equal((await quick).day, 5);
    const child = mod.getJson('players/P.json');
    await new Promise((r) => setTimeout(r, 0));
    gates[2](5);
    assert.equal((await child).day, 5);
    gates[0](4);
    await slow;
    assert.equal(gates.length, 3);
    assert.equal((await mod.getJson('players/P.json')).day, 5, 'the late day-4 reply does not drop the day-5 entries');
    assert.equal(gates.length, 3, 'served from memory');
    globalThis.fetch = async () => ({ ok: true, json: async () => ({ day: 4 }) });
    assert.equal(await mod.checkPublished(), true, 'the page drew day 3, so the server answer is news');
  } finally {
    Date.now = realNow;
  }
  console.log('ok data.test drawn-stamp');
}
