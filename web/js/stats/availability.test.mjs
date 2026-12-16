import assert from 'node:assert/strict';
import { emptyCopy, settle, statusText, viewState } from './availability.js';

assert.equal(viewState('teams', null).state, 'loading');
assert.equal(viewState('teams', { error: { status: 404 } }).state, 'unpublished');
assert.equal(viewState('teams', { error: { status: 503 } }).state, 'failed');
assert.equal(viewState('teams', { error: new TypeError('Failed to fetch') }).state, 'failed');
// leaders.json without a team section is "not posted", not "games have not started".
assert.equal(viewState('teams', { data: { categories: [] } }).state, 'unpublished');
assert.equal(viewState('teams', { data: { team_categories: [] } }).state, 'empty');
assert.deepEqual(viewState('teams', { data: { team_categories: [{}, {}] } }), { state: 'ready', count: 2 });
assert.equal(viewState('weekly', { data: { weekly: [{ rows: [] }] } }).state, 'empty');
assert.equal(viewState('weekly', { data: { weekly: [{ rows: [1] }, { rows: [2, 3] }] } }).count, 3);
assert.equal(viewState('weekly', { data: {} }).state, 'unpublished');
assert.equal(viewState('playoffs', { data: { playoffs: null } }).state, 'unpublished');
assert.equal(viewState('schedule', { data: null }).state, 'unpublished');

assert.equal(statusText('schedule', { state: 'ready', count: 1 }), '1 game');
assert.equal(statusText('moves', { state: 'ready', count: 4 }), '4 moves');
assert.equal(statusText('rosters', { state: 'unpublished' }), 'Not posted yet');
assert.equal(statusText('rosters', { state: 'failed' }), 'Did not load');
assert.equal(statusText('rosters', { state: 'empty' }), 'Nothing yet');

for (const view of ['players', 'leaders', 'standings', 'teams', 'pstand']) {
  assert.match(emptyCopy(view, { day: 0, phase: 'preseason' })[1], /first night of games/);
  assert.doesNotMatch(emptyCopy(view, { day: 38, phase: 'regular' })[1], /first night|not started/);
}
assert.match(emptyCopy('weekly', { day: 3 })[1], /week one/);
assert.doesNotMatch(emptyCopy('weekly', { day: 38 })[1], /week one/);

const ok = await settle(Promise.resolve({ a: 1 }));
assert.deepEqual(ok, { data: { a: 1 } });
const bad = await settle(Promise.reject(Object.assign(new Error('x'), { status: 503 })));
assert.equal(viewState('schedule', bad).state, 'failed');

console.log('availability tests passed');
