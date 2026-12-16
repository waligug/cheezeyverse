import assert from 'node:assert/strict';
import { buildRecap, fanGain, gamesFor, hasNews, payWord, ratingMoves, seenValue, shouldShow, simTitle } from './recap.js';

const cols = ['g', 'day', 'ph', 'opp', 'home', 'tm', 'op', 'min', 'pts', 'reb', 'ast'];
const log = { season: 2026, level: 'prep', cols, rows: [
  ['a', 10, 'r', 'X', 1, 70, 60, 20, 30, 1, 1],
  ['b', 20, 'r', 'Y', 0, 50, 60, 20, 8, 4, 2],
  ['c', 22, 'r', 'Z', 1, 80, 70, 0, 0, 0, 0],
  ['d', 24, 'r', 'W', 1, 66, 60, 25, 12, 9, 5],
] };

assert.deepEqual(gamesFor(log, 14).map((r) => r.g), ['b', 'c', 'd']);
assert.deepEqual(gamesFor(log, 0), []);
assert.deepEqual(gamesFor(null, 14), []);

const game = (id, day, home, away, hs, as, phase = 'regular') => ({ id, day, phase, home, away, home_score: hs, away_score: as, status: 'final' });
const sched = { league: 'prep', season: 2026, games: [
  game('a', 10, 'US', 'X', 70, 60), game('b', 20, 'Y', 'US', 60, 50), game('x', 21, 'Q', 'R', 1, 2),
  game('c2', 23, 'US', 'V', 40, 55), game('d', 24, 'US', 'W', 66, 60), game('e', 26, 'T', 'US', 70, 80),
] };
const withBench = gamesFor(log, 14, sched, 'US');
assert.deepEqual(withBench.map((r) => r.g), ['b', 'c2', 'd', 'e']);
assert.deepEqual(withBench.map((r) => r.min), [20, 0, 25, 0]);
assert.deepEqual([withBench[1].opp, withBench[1].tm, withBench[1].op], ['V', 40, 55]);
assert.deepEqual([withBench[3].opp, withBench[3].home, withBench[3].tm], ['T', 0, 80]);
assert.deepEqual(gamesFor(null, 4, sched, 'US').map((r) => r.min), [0, 0, 0]);


const me = {
  player: { id: 'p1', level: 'prep', first_name: 'A', last_name: 'B', ratings: { JumpShot: 50, Passing: 40, '3pUsage': 30 }, ratings_prev: { JumpShot: 48, Passing: 41, '3pUsage': 20 } },
  last_sim: { id: 7, season: 2026, kind: 'regular', number: 3, started_at: '2026-12-10T00:00:00Z', summary: { days: { prep: 14 } } },
  ledger: [{ sim_id: 7, delta: 10, reason: 'sim_pay' }, { sim_id: 7, delta: 6, reason: 'challenge' }, { sim_id: 6, delta: 10, reason: 'sim_pay' }],
  recent_cards: [{ title: 'New', result: { text: 'ok' }, resolved_at: '2026-12-10T00:30:00Z' }, { title: 'Old', result: { text: 'x' }, resolved_at: '2026-12-01T00:00:00Z' }],
};
const r = buildRecap({ me, publicPlayer: { game_log: log }, fanRows: null });
assert.equal(r.title, 'Sim 3');
assert.equal(r.games.games, 3);
assert.equal(r.games.played, 2);
assert.equal(r.games.wins, 2);
assert.equal(r.games.avg.pts, 10);
assert.equal(r.games.best.opp, 'W');
assert.equal(r.points.total, 16);
assert.deepEqual(r.points.rows.map((x) => x.label), ['Showing up', 'Weekly challenge']);
assert.deepEqual(r.ratings.moves.map((m) => [m.key, m.diff]), [['JumpShot', 2], ['Passing', -1]]);
assert.deepEqual(r.cards.map((c) => c.title), ['New']);
assert.equal(r.fans, null);
assert.ok(hasNews(r));

const pub = { level: 'prep', team: 'US', game_log: log };
const benched = buildRecap({ me: { ...me, last_sim: { ...me.last_sim, summary: { days: { prep: 2 } } } }, publicPlayer: pub, schedule: sched });
assert.deepEqual([benched.games.games, benched.games.played, benched.games.wins, benched.games.best], [1, 0, 1, null]);
const oldLog = buildRecap({ me: { ...me, last_sim: { ...me.last_sim, season: 2027 } }, publicPlayer: pub, schedule: sched });
assert.equal(oldLog.games, null);

const off = buildRecap({ me: { ...me, last_sim: { id: 8, kind: 'offseason', summary: {} }, ledger: [], recent_cards: [] }, publicPlayer: { game_log: log } });
assert.equal(off.title, 'The offseason');
assert.equal(off.games, null);
assert.ok(hasNews(off));
assert.equal(buildRecap({ me: { ...me, last_sim: null } }), null);
assert.equal(hasNews(null), false);

assert.equal(fanGain([{ sim_id: 7, total: 120, sources: { games: 30, decay: -5 }, moments: ['m'] }], 7).gain, 25);
assert.equal(fanGain([{ sim_id: 7, total: 120 }, { sim_id: 6, total: 100 }], 7).gain, 20);
assert.equal(fanGain([{ sim_id: 6, total: 100 }], 7), null);
assert.equal(fanGain([{ sim_id: 7, total: 100 }], 7), null);

assert.deepEqual(ratingMoves({ A: 1 }, {}), { moves: [], ovr: 0 });
assert.equal(payWord('challenge:easy_1'), 'Weekly challenge');
assert.equal(payWord('mystery_thing'), 'Mystery thing');
assert.equal(simTitle({ kind: 'playoff', number: 2 }), 'Playoffs, round 2');

assert.equal(shouldShow(null, 7, false), true);
assert.equal(shouldShow(seenValue(7, false), 7, false), false);
assert.equal(shouldShow(seenValue(7, false), 7, true), true);
assert.equal(shouldShow(seenValue(7, true), 7, true), false);
assert.equal(shouldShow(seenValue(6, true), 7, true), true);
assert.equal(shouldShow(null, null, true), false);

console.log('recap ok');

// Review 2, finding 14: blocked storage must not throw a rendered page into its error state.
{
  const { readSeen, writeSeen } = await import('./recap.js');
  const blocked = {};
  Object.defineProperty(blocked, 'localStorage', { get() { throw Object.assign(new Error('denied'), { name: 'SecurityError' }); } });
  const old = Object.getOwnPropertyDescriptor(globalThis, 'localStorage');
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, get() { return blocked.localStorage; } });
  try {
    assert.equal(readSeen('p1'), null, 'a blocked read is just "not seen"');
    assert.doesNotThrow(() => writeSeen('p1', seenValue(7, true)));
  } finally {
    if (old) Object.defineProperty(globalThis, 'localStorage', old); else delete globalThis.localStorage;
  }
  const m = new Map();
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => m.set(k, v) } });
  writeSeen('p1', seenValue(7, true));
  assert.equal(readSeen('p1'), '7:full');
  delete globalThis.localStorage;
  console.log('recap ok storage');
}
