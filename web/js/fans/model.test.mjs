import assert from 'node:assert/strict';
import { bestMoments, topMarks, careerSources, dealProgress, fanCount, gainOf, growthPoints, leaderboard, nextMilestone, normalSplit, signedCount, simLabel, stateOf, thinPoints } from './model.js';
import { offerWindow } from './manage.js';

assert.equal(fanCount(0), '0');
assert.equal(fanCount(973), '973');
assert.equal(fanCount(9999), '9,999');
assert.equal(fanCount(12400), '12.4K');
assert.equal(fanCount(81298), '81.3K');
assert.equal(fanCount(250000), '250K');
assert.equal(fanCount(1250000), '1.25M');
assert.equal(fanCount(1000000), '1M');
assert.equal(signedCount(40), '+40');
assert.equal(signedCount(-1687), '-1,687');
assert.equal(signedCount(0), '0');

assert.equal(simLabel({ season: 2028, kind: 'regular', number: 3 }), "'28 Wk 3");
assert.equal(simLabel({ season: 2027, kind: 'offseason', number: 1 }), "'27 Off");

assert.deepEqual(normalSplit({ home: 300, local: 680, national: 20 }, 1000), { home: 300, local: 680, national: 20 });
const scaled = normalSplit({ home: 1, local: 1, national: 1 }, 100);
assert.equal(scaled.home + scaled.local + scaled.national, 100, 'a stale split still adds up to the fan count');
assert.deepEqual(normalSplit({}, 50), { home: 0, local: 50, national: 0 });

assert.deepEqual(nextMilestone(973), { next: 1000, prev: 250, pct: 96 });
assert.equal(nextMilestone(2000000), null);

const log = [
  { sim_id: 2, season: 2027, kind: 'regular', number: 2, level: 'prep', total: 60, sources: { games: 30, wins: 6 }, moments: ['Dropped 31 on Ridge'] },
  { sim_id: 1, season: 2027, kind: 'regular', number: 1, level: 'prep', total: 24, sources: { games: 20, wins: 4 }, moments: [] },
  { sim_id: 3, season: 2028, kind: 'preseason', number: 1, level: 'college', total: 50, sources: { decay: -10 }, moments: [] },
];
assert.equal(gainOf(log[0]), 36);
const pts = growthPoints(log);
assert.deepEqual(pts.map((p) => p.value), [24, 60, 50], 'sorted by sim');
assert.deepEqual(pts.map((p) => p.tick), ["'27", '', "'28"], 'one tick per season');
assert.deepEqual(pts.map((p) => p.mark), [false, true, false], 'stars only on gains with a moment');
assert.deepEqual(careerSources(log).map((s) => [s.key, s.value]), [['games', 50], ['wins', 10], ['decay', -10]]);

const many = Array.from({ length: 120 }, (_, i) => ({ value: i, level: i < 60 ? 'prep' : 'college', mark: i % 17 === 0, row: { season: 2020 + Math.floor(i / 30), sources: { games: i } } }));
const thin = thinPoints(many, 40);
assert.ok(thin.length <= 40, 'thinned to the cap');
assert.equal(thin[0].value, 0, 'keeps the first sim');
assert.equal(thin[thin.length - 1].value, 119, 'keeps the latest sim');
assert.ok(thin.some((p) => p.value === 59) && thin.some((p) => p.value === 60), 'keeps both sides of a level change');
assert.deepEqual(thin.map((p) => p.value), [...thin.map((p) => p.value)].sort((a, b) => a - b), 'stays in order');

const board = leaderboard([{ public_id: 'b', fans: 10, level: 'pro' }, { public_id: 'a', fans: 10, level: 'prep' }, { public_id: 'c', fans: 99, level: 'prep' }]);
assert.deepEqual(board.map((r) => [r.public_id, r.rank]), [['c', 1], ['a', 2], ['b', 3]]);
assert.deepEqual(leaderboard(board, 'prep').map((r) => r.public_id), ['c', 'a']);

assert.equal(stateOf('IA'), 'IA');
assert.equal(stateOf('Lethbridge, AB'), 'AB');
assert.equal(stateOf(null), null);

assert.deepEqual(dealProgress({ sims: 6, sims_left: 2 }), { done: 4, sims: 6, pct: 67 });
assert.equal(offerWindow({ expires_seq: 330 }, 329), 'Open for 2 more sims');
assert.equal(offerWindow({ expires_seq: 330 }, 330), 'Pick before the next sim');
assert.equal(offerWindow({ expires_seq: 330 }, 331), 'Expired');
const ranked = bestMoments([
  { sim_id: 1, season: 2027, kind: 'regular', number: 1, sources: { games: 50 }, moments: ['A', 'B'] },
  { sim_id: 2, season: 2027, kind: 'regular', number: 2, sources: { games: 90 }, moments: ['C'] },
  { sim_id: 3, season: 2027, kind: 'regular', number: 3, sources: { decay: -5 }, moments: ['D'] },
]);
assert.deepEqual(ranked.map((m) => m.text), ['C', 'A. B'], 'one row per sim, biggest first, no losses');
const marked = topMarks([{ mark: true, row: { sources: { games: 1 } } }, { mark: true, row: { sources: { games: 9 } } }, { mark: false, row: {} }], 1);
assert.deepEqual(marked.map((p) => p.mark), [false, true, false]);
console.log('fans model ok');
