import assert from 'node:assert/strict';
import { previousRatings, ratingsSection } from './ratings-ui.js';

const me = { player: { id: 'p1', ratings: { Passing: 40 } }, next_sim: { id: 7 } };
globalThis.localStorage = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
assert.equal(previousRatings(me), null, 'blocked storage: no history, no crash');
const box = {};
globalThis.localStorage = { getItem: (k) => box[k] ?? null, setItem: (k, v) => { box[k] = v; } };
assert.equal(previousRatings(me), null, 'first visit has nothing to compare');
assert.equal(previousRatings({ ...me, next_sim: { id: 8 }, player: { ...me.player, ratings: { Passing: 41 } } }).Passing, 40, 'next sim compares to the last one seen');
assert.deepEqual(previousRatings({ ...me, player: { ...me.player, ratings_prev: { Passing: 39 } } }), { Passing: 39 }, 'the engine value wins');
const str = (v) => String(Object.getOwnPropertySymbols(v).map((s) => v[s])[0]);
const data = { creator: { ratings: [{ id: 'Passing', label: 'Passing' }] } };
assert.match(str(ratingsSection({ me: { player: { id: 'p2', ratings: { Passing: 40 }, ratings_prev: { Passing: 40 } } }, data })), /No rating changes last sim/);
assert.match(str(ratingsSection({ me: { player: { id: 'p2', ratings: { Passing: 41 }, ratings_prev: { Passing: 40 } } }, data })), /Change since last sim/);
assert.ok(!str(ratingsSection({ me: { player: { id: 'p3', ratings: { Passing: 40 } }, next_sim: { id: 1 } }, data })).includes('Change since'), 'no snapshot, no subtitle');
assert.match(str(ratingsSection({ me: { player: { id: 'p3', ratings: { Passing: 41 } }, next_sim: { id: 2 } }, data })), /Change since your last visit/);
console.log('ratings-ui ok');
