import assert from 'node:assert/strict';
import { shortLeft, startCountdown } from './countdown.js';

assert.equal(shortLeft(30_000), 'under a minute');
assert.equal(shortLeft(12 * 60_000), '12m');
assert.equal(shortLeft((3 * 60 + 5) * 60_000), '3h 05m');

const el = { textContent: '' };
let late = 0;
const t = startCountdown(el, new Date(Date.now() - 1000).toISOString(), { late: 'a moment', onLate: () => { late += 1; } });
assert.equal(el.textContent, 'a moment');
assert.equal(late, 1);
clearInterval(t);
const t2 = startCountdown(el, new Date(Date.now() + 3_600_000).toISOString());
assert.match(el.textContent, /^00:59:5\d$|^01:00:00$/);
clearInterval(t2);
console.log('ok countdown.test');

// Review 3, finding 9: pages redraw at the cutoff without a reload.
{
  const { atTime } = await import('./countdown.js');
  const set = [];
  const fake = (fn, ms) => { set.push(ms); return set.length; };
  const t0 = 1_000_000;
  assert.equal(atTime(new Date(t0 + 5000).toISOString(), () => {}, { now: () => t0, set: fake }), 1);
  assert.ok(set[0] >= 5000 && set[0] < 7000, 'fires just after the cutoff');
  assert.equal(atTime(new Date(t0 - 5).toISOString(), () => {}, { now: () => t0, set: fake }), 0, 'a past cutoff needs no timer');
  assert.equal(atTime(null, () => {}, { now: () => t0, set: fake }), 0);
  atTime(new Date(t0 + 90 * 864e5).toISOString(), () => {}, { now: () => t0, set: fake });
  assert.ok(set.at(-1) <= 2 ** 31 - 1, 'a far cutoff stays inside the timer limit');
  let fired = 0;
  await new Promise((r) => { atTime(new Date(Date.now() + 20).toISOString(), () => { fired += 1; r(); }); });
  assert.equal(fired, 1);
  console.log('ok countdown.test cutoff');
}
