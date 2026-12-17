import assert from 'node:assert/strict';
import { SOURCES, crowdBoard, fanRace, momentGame, momentText, momentWhen, plotLines } from './model.js';
import { bestMoments, topMarks, careerSources, dealProgress, fanCount, gainOf, growthPoints, leaderboard, nextMilestone, normalSplit, signedCount, simLabel, stateOf, thinPoints } from './model.js';
import { offerWindow } from './manage.js';
import { emptyLogHtml, momentLines } from './view.js';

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
assert.deepEqual(careerSources([...log, { sim_id: 4, season: 2028, kind: 'offseason', number: 1, total: 80, sources: { summer: 30, decay: -2 }, moments: [] }]).map((s) => [s.key, s.value]),
  [['games', 50], ['wins', 10], ['summer', 30], ['decay', -12]], 'summer fans are their own source, before drift');
assert.deepEqual(careerSources([...log, { sim_id: 5, season: 2028, kind: 'offseason', number: 2, total: -40, sources: { move: -40 }, moments: [] }]).map((s) => [s.key, s.value]),
  [['games', 50], ['wins', 10], ['move', -40], ['decay', -10]], 'fans lost in a move are their own source');
assert.ok(SOURCES.some(([k, label]) => k === 'move' && label === 'Moved teams'));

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

const friends = [...board, { fans: 999 }, { public_id: 'bot', friend: false, fans: 500 }];
const history = (sim_id, total) => ({ sim_id, total, moments: ['Big game'], sources: { games: total } });
const logs = new Map([['a', [history(4, 5), history(3, 10)]], ['c', [history(1, 1), history(2, 50), history(3, 100)]]]);
const crowd = crowdBoard(friends, logs);
assert.deepEqual(crowd.players.map((p) => p.public_id), ['c', 'a', 'b']);
assert.equal(crowd.players[1].best.sim_id, 3);
assert.deepEqual(crowd.moments.map((m) => m.sim_id), [4, 3, 3, 2, 1]);
assert.equal(crowd.moments[1].player.public_id, 'c');
const seasons = new Map([['a', [{ ...history(305, 8), season: 2028, kind: 'regular', number: 3 }]],
  ['c', [{ ...history(348, 9), season: 2027, kind: 'offseason' }, { ...history(349, 9), season: 2028, kind: 'preseason' }]]]);
assert.deepEqual(crowdBoard(friends, seasons).moments.map((m) => m.sim_id), [305, 349, 348]);
const race = fanRace(crowd.players);
assert.equal(race.percent, true);
assert.deepEqual(race.lines.map((l) => l.values), [[0, 100], [0, -50]]);
assert.equal(fanRace(crowdBoard(friends, logs, 'pro').players), null);
logs.set('a', [history(3, 0), history(4, 10)]);
assert.equal(fanRace(crowdBoard(friends, logs).players).percent, false);
assert.deepEqual(plotLines([[4, 4]], 10, 8).lines, [[[0, 4], [10, 4]]]);
const cold = crowdBoard(board.map((r) => ({ ...r, fans: 0 })), logs);
assert.ok(cold.warming && !cold.moments.length && !fanRace(cold.players));
assert.equal(crowdBoard([], logs).warming, false);
// Engine moments are { text, g, day } for a game, { text, pre } for a preseason game, { text } otherwise. Old rows are strings.
assert.ok(SOURCES.some(([k, label]) => k === 'move' && label === 'Moved teams'));
const gl = { season: 2028, level: 'prep', cols: ['g', 'day', 'opp', 'tm', 'op', 'pts', 'reb', 'ast'], rows: [['g_prep_9_1', 9, 'DAL', 80, 70, 31, 4, 2]] };
const tms = { DAL: { city: 'Dallas', nickname: 'Derricks' } };
const wk = { season: 2028, level: 'prep', kind: 'regular', number: 1 };
assert.equal(momentText({ text: 'Player of the Week' }), 'Player of the Week');
assert.equal(momentText('Player of the Week'), 'Player of the Week');
assert.equal(momentGame({ text: 'Player of the Week' }, wk, gl, tms), null);
let mg = momentGame({ text: 'Dropped 31 on Dallas Derricks', g: 'g_prep_9_1', day: 9 }, wk, gl, tms);
assert.deepEqual([mg.game.g, mg.game.day, mg.game.tm, mg.game.league, mg.pre], ['g_prep_9_1', 9, 80, 'prep', false]);
mg = momentGame({ text: 'Dropped 31 on Dallas Derricks', g: 'g_prep_9_1', day: 9 }, wk, null, tms);
assert.deepEqual([mg.game.g, mg.game.day, mg.game.tm], ['g_prep_9_1', 9, undefined], 'an id is enough without the log');
mg = momentGame('Dropped 31 on Dallas Derricks', wk, gl, tms);
assert.equal(mg.game.g, 'g_prep_9_1', 'old text rows still match the log');
assert.ok(momentGame('Dropped 40 on Dallas Derricks', wk, gl, tms).missing);
assert.equal(momentGame({ text: 'Dropped 51 on Parma Hams', pre: true }, wk, gl, tms).pre, true);
assert.equal(momentWhen({ season: 2028, kind: 'preseason' }), "'28 preseason");
const mixed = bestMoments([{ ...history(400, 50), moments: [{ text: 'Player of the Week' }, 'Dropped 31 on Dallas Derricks', { text: 'Dropped 31 on Dallas Derricks', g: 'g_prep_9_1', day: 9 }] }]);
assert.equal(mixed[0].text, 'Player of the Week. Dropped 31 on Dallas Derricks. Dropped 31 on Dallas Derricks');
// Box only when the box is published; otherwise the line from the log; preseason with nothing says so.
const glog = { season: 2028, level: 'college', cols: ['g', 'day', 'opp', 'tm', 'op', 'min', 'pts', 'reb', 'ast'], rows: [['g_college_38_0', 38, 'FLN', 82, 64, 26, 22, 6, 1], ['g_college_36_5', 36, 'MUN', 69, 65, 38, 31, 4, 7]] };
const lines = momentLines({ season: 2028, level: 'college', kind: 'regular', moments: [{ text: 'a', g: 'g_college_38_0', day: 38 }, { text: 'b', g: 'g_college_36_5', day: 36 }, { text: 'c', pre: true }] }, glog, {}, { boxes: new Set(['g_college_38_0']), pid: 'p_x' });
const markup = lines[Object.getOwnPropertySymbols(lines)[0]];
assert.equal((markup.match(/leagues\.html/g) || []).length, 1);
assert.match(markup, /game=g_college_38_0/);
assert.match(markup, /<details class="fm-game fm-more">.*31 pts.*player\.html\?id=p_x&amp;game=g_college_36_5/s);
assert.match(markup, /c <small class="fm-pre">Preseason\. No box kept\.<\/small>/);
const unknown = momentLines({ season: 2028, level: 'college', kind: 'regular', moments: [{ text: 'a', g: 'g_college_38_0', day: 38 }] }, glog, {});
assert.doesNotMatch(unknown[Object.getOwnPropertySymbols(unknown)[0]], /leagues\.html/);
const rawOf = (h) => h[Object.getOwnPropertySymbols(h)[0]];
assert.match(rawOf(emptyLogHtml(0)), /No fans tracked yet.*Go win a game or two\./);
assert.match(rawOf(emptyLogHtml(null)), /No fans tracked yet/);
assert.match(rawOf(emptyLogHtml(50)), /No fan history yet.*Fan history starts with the next sim\./);
assert.doesNotMatch(rawOf(emptyLogHtml(5)), /No fans tracked yet/);
console.log('fans model ok');
