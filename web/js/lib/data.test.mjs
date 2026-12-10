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
