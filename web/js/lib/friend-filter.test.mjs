import assert from 'node:assert/strict';
import { FRIENDS_ONLY_KEY, friendsOnly, overallRankOf, setFriendsOnly, withOverallRank } from './friend-filter.js';

const memory = () => {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)), removeItem: (k) => data.delete(k), data };
};

{
  const store = memory();
  assert.equal(friendsOnly(store), false);
  setFriendsOnly(true, store);
  assert.equal(store.data.get(FRIENDS_ONLY_KEY), '1');
  assert.equal(friendsOnly(store), true);
  setFriendsOnly(false, store);
  assert.equal(friendsOnly(store), false);
}

{
  const broken = { getItem() { throw new Error('blocked'); }, setItem() { throw new Error('blocked'); }, removeItem() { throw new Error('blocked'); } };
  setFriendsOnly(true, broken);
  assert.equal(friendsOnly(broken), true);
  setFriendsOnly(false, broken);
  assert.equal(friendsOnly(broken), false);
}

{
  const ranked = [{ id: 'a' }, { id: 'b', friend: true }, { id: 'c' }, { id: 'd', friend: true }];
  assert.deepEqual(withOverallRank(ranked, (p) => p.friend).map((p) => [p.id, p.overall]), [['b', 2], ['d', 4]]);
  assert.deepEqual(withOverallRank([{ id: 'x', rank: 9, overall: 7, friend: true }], (p) => p.friend)[0].overall, 7);
  assert.deepEqual(withOverallRank(ranked, () => false), []);
}

{
  const rows = [{ v: 10 }, { v: 30 }, { v: 20 }, { v: 30 }, { v: null }];
  const read = (r) => r.v;
  assert.equal(overallRankOf(rows[1], rows, read), 1);
  assert.equal(overallRankOf(rows[3], rows, read), 1);
  assert.equal(overallRankOf(rows[2], rows, read), 3);
  assert.equal(overallRankOf(rows[0], rows, read), 4);
  assert.equal(overallRankOf(rows[4], rows, read), null);
}

console.log('ok friend-filter.test');
