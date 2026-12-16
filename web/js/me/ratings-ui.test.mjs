import assert from 'node:assert/strict';
import { previousRatings } from './ratings-ui.js';

const me = { player: { id: 'p1', ratings: { Passing: 40 } }, next_sim: { id: 7 } };
globalThis.localStorage = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); } };
assert.equal(previousRatings(me), null, 'blocked storage: no history, no crash');
const box = {};
globalThis.localStorage = { getItem: (k) => box[k] ?? null, setItem: (k, v) => { box[k] = v; } };
assert.equal(previousRatings(me), null, 'first visit has nothing to compare');
assert.equal(previousRatings({ ...me, next_sim: { id: 8 }, player: { ...me.player, ratings: { Passing: 41 } } }).Passing, 40, 'next sim compares to the last one seen');
assert.deepEqual(previousRatings({ ...me, player: { ...me.player, ratings_prev: { Passing: 39 } } }), { Passing: 39 }, 'the engine value wins');
console.log('ratings-ui ok');
