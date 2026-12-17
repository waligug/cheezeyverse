import assert from 'node:assert/strict';
import { nearestTrait, traitsBlock, traitsView } from './traits-ui.js';

const NEXT = ['Bronze', 'Silver', 'Gold', ''];
const T = (id, name, count, tier, pct, left, extra = {}) => ({ id, name, does: name + ' does a thing.', what: 'things made',
  noun: ['thing', 'things'], count, tier, label: ['', 'Bronze', 'Silver', 'Gold'][tier], pct, left, season: 30,
  next_label: NEXT[tier], worn: false, ...extra });
const traits = { slots: 2, level: 'prep', new: [{ name: 'Sniper', label: 'Silver' }], list: [
  T('sniper', 'Sniper', 90, 2, 40, 1310, { worn: true }), T('bucket', 'Bucket Getter', 120, 0, 60, 80), T('glass', 'Glass Cleaner', 42, 0, 30, 140),
  T('pickpocket', 'Pickpocket', 25, 1, 10, 1, { worn: true }), T('swatter', 'Swatter', 12, 1, 50, 20), T('magnet', 'Foul Magnet', 1, 0, 2, 64),
  T('ironman', 'Iron Man', 318, 0, 90, 40), T('money', 'Money', 99, 3, 100, null)] };

assert.equal(traitsView(null), null);
assert.equal(traitsView({ list: [] }), null);
const v = traitsView(traits);
assert.deepEqual(v.worn.map((r) => r.id), ['sniper', 'pickpocket']);
assert.deepEqual(v.spare.map((r) => r.id), ['money', 'swatter'], 'earned but not worn, best tier first');
assert.deepEqual(v.near.map((r) => r.id), ['ironman', 'bucket', 'glass'], 'closest locked traits first');
assert.deepEqual(v.far.map((r) => r.id), ['magnet']);
assert.equal(v.worn[0].goal, '90 things so far. About 1,310 more Prep things for Gold.');
assert.equal(v.worn[1].goal, '25 things so far. About 1 more Prep thing for Silver.');
assert.equal(v.far[0].goal, '1 thing so far. About 64 more Prep things for Bronze.');
assert.equal(v.spare[0].goal, '99 things. Top tier.');
assert.equal(v.spare[0].pct, 100);
assert.equal(v.near[1].pct, 60, 'the bar comes from the engine');
assert.equal(v.worn[0].season, 'A good prep season is about 30 things.');
assert.match(v.note, /top 2 are worn automatically/);
assert.match(traitsView({ slots: 2, level: 'prep', list: [T('glass', 'Glass Cleaner', 3, 0, 1, 100)] }).note, /Reach a goal below.*top 2 are worn automatically/);
assert.match(traitsView({ ...traits, estimate: true }).note, /best guess/, 'an estimate says so');
assert.doesNotMatch(v.note, /best guess/);

const old = traitsView({ slots: 2, list: [{ id: 'sniper', name: 'Sniper', what: 'threes made', count: 4, tier: 0, next: 20, next_label: 'Bronze' }] });
assert.equal(old.near[0].goal, '4 threes made so far.', 'an old payload still reads');
assert.equal(old.near[0].pct, 0);

const page = traitsBlock(traits);
const out = String(Object.getOwnPropertySymbols(page).map((s) => page[s])[0]);
assert.match(out, /Wearing 2 of 2/);
assert.match(out, /New: Silver Sniper/);
assert.match(out, /Wearing/);
assert.match(out, /All traits/);
assert.match(out, /About 1,310 more Prep things for Gold/);
assert.equal(traitsBlock(undefined), '');
assert.equal(v.worn[0].need, '1,310 more Prep things', 'the number still needed, naming the level');
assert.equal(v.worn[1].need, '1 more Prep thing');
assert.equal(v.spare[0].need, '', 'top tier needs nothing');
assert.equal(v.worn[0].nextTone, 'gold');
assert.match(out, /<b class="tr-need">1,310 more Prep things<\/b> for Gold <span class="tr-have">· 90 career things<\/span>/);
assert.match(out, /class="fold tr-more"><summary><span>All traits<\/span><small>1 more to chase/);
const near = nearestTrait(traits);
assert.equal(near.id, 'ironman', 'closest next tier by the engine bar');
assert.equal(nearestTrait(null), null);
assert.equal(nearestTrait({ list: [T('money', 'Money', 99, 3, 100, null)] }), null, 'all maxed: nothing to chase');
const capped = traitsBlock({ slots: 2, list: [T('sniper', 'Sniper', 90, 3, 100, null, { worn: true }),
  T('money', 'Money', 99, 3, 100, null, { worn: true, capped: true })] });
const cappedOut = String(Object.getOwnPropertySymbols(capped).map((s) => capped[s])[0]);
assert.equal((cappedOut.match(/Capped by your other shooting traits/g) || []).length, 1, 'only the capped trait says so');
assert.doesNotMatch(out, /Capped/);
console.log('traits-ui tests ok');
