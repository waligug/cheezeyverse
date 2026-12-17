import assert from 'node:assert/strict';
import { coachBlock, coachView, signed, stakes } from './coach-ui.js';

const coach = { trust: 61, label: 'Proving it', lean: 1, name: 'Coach Hale',
  ask: { kind: 'game', text: 'Keep it to 2 turnovers or fewer across your next 2 games', hit: 5, miss: -3, points: 3 },
  last: { rows: [{ reason: 'new_team', amount: -12, text: 'New coach. Some of your standing came with you, the rest you earn again.' },
    { reason: 'ask', amount: 5, text: 'Grab at least 5 rebounds. You had 7 in 2 games.' },
    { reason: 'form', amount: -2, text: 'You played worse than others getting your minutes.' },
    { reason: 'practice', amount: -1, text: 'You did not set a training focus.' }] } };

assert.equal(signed(3), '+3');
assert.equal(signed(-2), '-2');
assert.equal(signed(0), '0');
assert.equal(coachView(null), null);
assert.equal(coachView({ label: 'x' }), null, 'no trust number, no panel');

const v = coachView(coach);
assert.equal(v.net, -10);
assert.deepEqual(v.rows.map((r) => r.tone), ['down', 'up', 'down', 'down']);
assert.equal(v.rows[0].tag, 'New coach', 'a team change shows in the breakdown');
assert.match(v.ask.stakes, /\+5 trust and 3 skill points.*-3 trust/);
assert.equal(stakes({ kind: 'practice', hit: 2, miss: -2, points: 1, cap: 62 }),
  'Do it: +2 trust (practice tops out at 62) and 1 skill point. Miss it: -2 trust.');
assert.equal(coachView({ trust: 140 }).trust, 100);

const out = String(Object.getOwnPropertySymbols(coachBlock(coach)).map((s) => coachBlock(coach)[s])[0]);
assert.match(out, /Coach Hale's trust/);
assert.match(out, /width:61%/);
assert.match(out, /You had 7 in 2 games/);
assert.match(out, /New coach/);
assert.match(out, /See what Coach Hale wants this week/);
assert.ok(!out.includes('Keep it to 2 turnovers'), 'trust card links to the ask instead of repeating it');
const practice = String(Object.getOwnPropertySymbols(coachBlock({ ...coach, ask: { kind: 'practice', text: 'Put your training focus on Finishing this sim' } }))
  .map((s) => coachBlock({ ...coach, ask: { kind: 'practice', text: 'Put your training focus on Finishing this sim' } })[s])[0]);
assert.match(practice, /href="#coach-ask"/);
assert.equal(coachBlock(undefined), '');
const carded = coachView({ trust: 52, last: { rows: [{ reason: 'card', amount: 2, text: 'Choice card: Media day' }, { reason: 'card:cc_1', amount: 1 }] } });
assert.deepEqual(carded.rows.map((r) => r.tag), ['Choice card', 'Choice card'], 'card changes are named, old saves too');
assert.equal(carded.net, 3);
assert.match(coachView({ trust: 72, lean: 1 }).lean, /At 72 it is 2\.6% higher\./, 'explains trust effect on share of minutes');
assert.match(coachView({ trust: 50, lean: 0 }).lean, /At 50 it changes nothing\./, 'neutral trust has no shift');
assert.ok(!/You start/.test(coachView({ trust: 72, lean: 1 }, { tier: 'starter' }).lean), 'does not promise starting spot');
assert.match(coachView({ trust: 48, lean: -1 }, { role: 'starter' }).lean, /At 48 it is 0\.2% lower\./);
console.log('coach-ui tests ok');
