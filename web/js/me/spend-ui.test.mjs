import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { indexTree, nodeState } from './rules.js';
import { bestBuys, effectText, nodeFor, weakLinks } from './spend-ui.js';

const tree = JSON.parse(readFileSync(new URL('../../../game/tree.json', import.meta.url), 'utf8'));
const index = indexTree(tree);
const ratings = { InsideScoring: 41, JumpShot: 52, FtShot: 55, '3pShot': 56, Handling: 44, Passing: 40, Quickness: 47, PostDefense: 32,
  PerimeterDefense: 43, Stealing: 38, Blocking: 28, OReb: 30, DReb: 36, Jumping: 45, Strength: 37, Stamina: 50 };
const me = { player: { level: 'prep', points: 120, path: null, ratings }, nodes: [] };

const buys = bestBuys(me, index);
assert.equal(buys.length, 3, 'three best buys');
for (const b of buys) {
  assert.equal(nodeState(b.node, me.player, new Set(), index).state, 'buyable', 'only skills he can take now');
  assert.ok(!['path', 'specialty', 'signature'].includes(b.node.kind), 'big picks stay in the tree');
  assert.ok(b.cost <= 120 && b.effect, 'cost and effect');
}
const runs = index.byId.get('core.prep.01');
assert.equal(effectText(runs, ratings), '+1 Stamina, 50 to 51');
assert.equal(bestBuys({ ...me, player: { ...me.player, points: 0 } }, index).length, 0, 'broke means no buys');

const weak = weakLinks(me, index);
assert.ok(weak.length >= 1 && weak.length <= 3);
for (const w of weak) assert.ok(w.node.effects.ratings[w.key] > 0, 'each link raises that rating');
assert.equal(nodeFor('NotARating', me, index), null);
console.log('spend-ui ok');
