import assert from 'node:assert/strict';
import { axisTicks } from './line.js';

const int = (v) => String(Math.round(v));
const texts = (lo, hi, f) => axisTicks(lo, hi, f).map((t) => t.text);

assert.deepEqual(texts(43.88, 45.12, int), ['44', '45'], 'a tight overall range never repeats a label');
assert.deepEqual(texts(0, 33.6, (v) => v.toFixed(1)), ['0.0', '10.0', '20.0', '30.0']);
assert.deepEqual(texts(0.38, 0.52, (v) => Math.round(v * 100) + '%'), ['40%', '45%', '50%']);
for (const [lo, hi] of [[0, 1.12], [0, 2400], [61.2, 61.9], [0, 0.4]]) {
  const t = texts(lo, hi, int);
  assert.equal(new Set(t).size, t.length, `${lo}-${hi}: ${t}`);
  assert.ok(axisTicks(lo, hi, int).every(({ v }) => v >= lo - 1e-9 && v <= hi + 1e-9));
}
assert.deepEqual(texts(0, 33.6, int), ['0', '10', '20', '30'], 'zero is never -0');
assert.deepEqual(texts(0, 0.32, (v) => String(v)), ['0', '0.1', '0.2', '0.3'], 'no float dust');
console.log('line ok');
