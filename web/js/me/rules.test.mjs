import { readFileSync } from 'node:fs';
import { indexTree, nodeState } from './rules.js';

const tree = JSON.parse(readFileSync(new URL('../../../game/tree.json', import.meta.url), 'utf8'));
const index = indexTree(tree);
let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) { console.error('FAIL', msg); process.exit(1); } };

const nodes = tree.nodes;
const [main, side, other] = tree.paths.map((p) => p.id);
const pick = (path) => nodes.find((n) => n.kind === 'path' && n.path === path);
const root = nodes.filter((n) => n.path === side && n.kind === 'node' && n.level === 'prep' && n.requires.length === 1 && n.requires[0] === pick(side).id)
  .sort((a, b) => a.cost - b.cost)[0];
const college = nodes.find((n) => n.path === side && n.kind === 'node' && n.level === 'college' && !n.specialty);
const spec = nodes.find((n) => n.path === side && n.kind === 'specialty');
const owned = new Set([pick(main).id]);
const base = { path: main, points: 500, level: 'prep' };

ok(nodeState(root, base, owned, index).state === 'later', 'prep: other path waits for college, not closed');
ok(/side path/.test(nodeState(root, base, owned, index).reason), 'prep: reason mentions the side path');
ok(nodeState(spec, { ...base, level: 'college' }, owned, index).state === 'blocked', 'other specialties stay closed');
const col = { ...base, level: 'college' };
ok(/Make .* your side path/.test(nodeState(root, col, owned, index).reason), 'college: says how to open it');
const withSide = { ...col, side_path: side };
const st = nodeState(root, withSide, owned, index);
ok(st.state === 'buyable' && st.cost === Math.ceil(root.cost * 1.5), 'side root buyable at 1.5x: ' + JSON.stringify(st));
ok(nodeState(college, withSide, owned, index).state === 'later', 'side college tier waits for pro');
ok(nodeState(spec, withSide, owned, index).state === 'blocked', 'side specialties closed');
ok(nodeState(root, { ...withSide, side_path: other }, owned, index).state === 'blocked', 'a third path is closed once a side path is set');
ok(nodeState(root, { ...withSide, points: 1 }, owned, index).state === 'expensive', 'side price checked against points');
ok(nodeState(pick(main), base, new Set(), index).cost === pick(main).cost, 'main path keeps its price');
console.log('rules.test: ' + checks + ' checks ok');
