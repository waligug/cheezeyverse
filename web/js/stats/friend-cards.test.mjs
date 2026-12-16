import assert from 'node:assert/strict';
import { friendRanks, statValue } from './friend-cards.js';

const row = (id, gp, pts, reb, friend = 0) => ({ id, gp, pts, reb, ast: gp, min: gp * 30, friend });
const rows = [row('a', 10, 200, 50), row('b', 10, 150, 90, 1), row('c', 0, 0, 0), row('d', 5, 60, 80)];
assert.equal(statValue(rows[1], 'pts', 'pg'), 15);
assert.equal(statValue(rows[1], 'pts', 'tot'), 150);
assert.equal(statValue(rows[2], 'pts', 'pg'), null);
assert.deepEqual(friendRanks(rows[1], rows, 'pg'), { pts: 2, reb: 2, ast: 1, min: 1 });
assert.deepEqual(friendRanks(rows[1], rows, 'tot'), { pts: 2, reb: 1, ast: 1, min: 1 });
assert.deepEqual(friendRanks(rows[2], rows, 'pg'), { pts: null, reb: null, ast: null, min: null });
console.log('friend-cards tests passed');
