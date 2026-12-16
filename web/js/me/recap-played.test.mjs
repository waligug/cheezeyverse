import assert from 'node:assert/strict';
import { buildRecap } from './recap.js';

// A few seconds on the floor round to 0 minutes. He still played: only a line with nothing in it is the bench.
const cols = ['g', 'day', 'ph', 'opp', 'home', 'tm', 'op', 'min', 'pts', 'reb', 'ast'];
const log = { season: 2026, level: 'prep', cols, rows: [
  ['a', 10, 'r', 'X', 1, 70, 60, 20, 10, 1, 1],
  ['b', 11, 'r', 'Y', 1, 70, 60, 0, 2, 0, 0],
  ['c', 12, 'r', 'Z', 1, 70, 60, 0, 0, 0, 0],
] };
const me = { player: { id: 'p1', level: 'prep' }, last_sim: { id: 7, season: 2026, kind: 'regular', number: 1, summary: { days: { prep: 14 } } } };
const r = buildRecap({ me, publicPlayer: { game_log: log }, fanRows: null });
assert.equal(r.games.games, 3);
assert.equal(r.games.played, 2, 'the sub-minute scorer played');
assert.deepEqual(r.games.bars.map((b) => b.dnp), [false, false, true]);
assert.equal(r.games.avg.pts, 6);

const flagged = { ...log, cols: [...cols, 'played'], rows: log.rows.map((row, i) => [...row, i === 2]) };
const f = buildRecap({ me, publicPlayer: { game_log: flagged }, fanRows: null });
assert.deepEqual(f.games.bars.map((b) => b.dnp), [true, true, false], 'the played flag wins when a row has one');
console.log('recap played ok');

// Fan moments: old rows hold text, new rows hold { text, g, day }. The recap quotes the text either way.
import { fanGain } from './recap.js';
assert.equal(fanGain([{ sim_id: 7, total: 9, sources: { games: 9 }, moments: ['Dropped 31 on Rams'] }], 7).moment, 'Dropped 31 on Rams');
assert.equal(fanGain([{ sim_id: 7, total: 9, sources: { games: 9 }, moments: [{ text: 'Dropped 31 on Rams', g: 'g_prep_3_1', day: 3 }] }], 7).moment, 'Dropped 31 on Rams');
console.log('recap moment ok');
