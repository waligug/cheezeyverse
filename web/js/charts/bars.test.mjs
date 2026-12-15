import assert from 'node:assert/strict';
import { barLayout } from './bars.js';

const rows = [
  { label: 'A', values: { games: 30, wins: 10 } },
  { label: 'B', values: { games: 20, decay: -8 } },
  { label: 'C', values: {} },
];
const L = barLayout(rows, ['games', 'wins', 'decay'], { width: 300, height: 200 });
assert.equal(L.bars.length, 3);
const [a, b, c] = L.bars;
assert.equal(a.total, 40);
assert.equal(b.total, 12);
assert.equal(c.segs.length, 0, 'an empty sim draws nothing');
assert.ok(L.hi >= 40 && L.lo <= -8, 'range covers the tallest stack and the deepest dip');
const [g, w] = a.segs;
assert.ok(Math.abs(g.y - (w.y + w.h)) < 1e-6, 'segments stack without gaps');
assert.ok(Math.abs(g.y + g.h - L.zeroY) < 1e-6, 'gains sit on the zero line');
const dip = b.segs.find((s) => s.key === 'decay');
assert.ok(Math.abs(dip.y - L.zeroY) < 1e-6, 'losses hang below the zero line');
assert.ok(a.x + a.w <= b.x, 'bars do not overlap');
assert.ok(c.x + c.w <= 300 - L.pad.r + 1e-6, 'bars stay inside the plot');
assert.ok(L.ticks.every((t) => t.y >= L.pad.t - 1e-6 && t.y <= 200 - L.pad.b + 1e-6), 'ticks inside the plot');
const flat = barLayout([{ label: 'X', values: {} }], ['games']);
assert.ok(Number.isFinite(flat.zeroY) && flat.hi > 0, 'all-zero data still lays out');
console.log('bars ok');
