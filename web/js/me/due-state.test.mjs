import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// Review 3, finding 9: the due list, the strip count, the status tile and the card buttons follow the database rules.
globalThis.document ??= { createElement: () => ({ getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8Array(w * h * 4) }), putImageData() {} }), style: {}, toDataURL: () => 'data:,' }) };
const { cardDue, simState } = await import('./due.js');
const { dueCount, moveFor, todoGroups, todoList } = await import('./todo.js');
const { cardsSection } = await import('./cards-ui.js');
const { statusSection } = await import('./status-ui.js');
const { mount } = await import('../lib/dom.js');

const summer = JSON.parse(readFileSync(new URL('../../../content/summer.json', import.meta.url), 'utf8'));
const now = Date.now();
const soon = new Date(now + 3 * 3600e3).toISOString();
const gone = new Date(now - 60e3).toISOString();
const picks = (n) => Array.from({ length: n }, () => ({ c: 'x', r: 1 }));
const card = (id, seq) => ({ id, deadline_seq: seq, answer: null, title: 'Big night', body: 'Talk.', options: [{ id: 'a', label: 'Calm' }, { id: 'b', label: 'Loud' }] });
const senior = (at, extra = {}) => ({
  player: { level: 'prep', status: 'active', points: 0, first_name: 'Bo', summer_run: { season: 2035, picks: [] } },
  week: { challenge_id: 'c' },
  open_cards: [card(1, 5), card(2, 8)],
  college_offers: [{ id: 1, status: 'offered' }],
  next_sim: at === false ? null : { id: 12, kind: 'offseason', season: 2035, seq: 5, status: 'scheduled', scheduled_at: at },
  last_sim: { id: 11, seq: 4, kind: 'playoff', season: 2035, status: 'done' },
  ...extra,
});
const labels = (list) => list.map((t) => t.label);
const view = (me) => { const box = {}; mount(box, cardsSection({ me, publicPlayer: null, teams: {} })); return box.innerHTML; };
const tile = (me) => {
  const box = {};
  mount(box, statusSection({ me, publicPlayer: null, teams: {}, index: null, summer }));
  return [...box.innerHTML.matchAll(/class="mst-k">([^<]*)</g)].map((m) => m[1]).at(-1) ?? '';
};

// The states.
assert.equal(simState(senior(soon), {}, now), 'open');
assert.equal(simState(senior(gone), {}, now), 'settling', 'the next sim is due: what it settles is being settled');
assert.equal(simState(senior(gone), { seq: 8 }, now), 'paused', 'a later deadline is only paused while this sim runs');
assert.equal(simState(senior(gone), { seq: 3 }, now), 'expired');
assert.equal(simState(senior(false), { seq: 8 }, now), 'paused', 'no scheduled sim: the database refuses, so paused');
assert.equal(simState(senior(false), { seq: 5 }, now), 'paused', 'review 4: with nothing scheduled the page does not guess which sim settles it');
assert.equal(simState(senior(null), {}, now), 'open', 'no start time: the database still takes answers');
assert.equal(simState(senior(null), { needsTime: true }, now), 'paused', 'Summer needs a start time');
assert.equal(simState({ next_sim: { ...senior(gone).next_sim, kind: 'regular' } }, { kind: 'offseason' }, now), 'paused',
  'review 4: cv2_lock_sim refuses a college pick once an in-season sim is due, and it opens again after');
assert.equal(simState({ ...senior(soon), sim_running: true }, {}, now), 'paused', 'review 4: a running sim pauses everything, whatever next_sim says');
assert.equal(simState({ ...senior(soon), sim_running: true }, { seq: 3 }, now), 'expired');

// Past the cutoff of the offseason sim: nothing is due, no card buttons.
{
  const me = senior(gone);
  const g = todoGroups(me, null, summer);
  assert.deepEqual(labels(g.due), [], 'past the cutoff nothing is due');
  assert.equal(dueCount(todoList(me, null, summer)), 0);
  assert.ok(!labels(g.later).includes('Pick a college'), 'the college pick is locked, not later');
  assert.ok(labels(g.later).some((l) => /card/.test(l)), 'the card due at sim 8 waits for this sim');
  assert.match(g.later.find((t) => /card/.test(t.label)).sub, /opens again after/);
  assert.ok(![...g.due, ...g.later].some((t) => /summer/i.test(t.label)), 'a locked summer is not a task');
  assert.equal(cardDue(card(1, 5), me, new Date(now)).state, 'settling');
  assert.equal(cardDue(card(2, 8), me, new Date(now)).state, 'paused');
  const html = view(me);
  assert.equal((html.match(/data-option=/g) || []).length, 2, 'the paused card still shows its options');
  assert.equal((html.match(/disabled/g) || []).length, 2, 'but they are disabled');
  assert.doesNotMatch(tile(me), /due/i, 'the status leaves deadlines to the due list');
}

// No scheduled sim: cards are not due and their buttons are off.
{
  const me = senior(false, { open_cards: [card(2, 8)] });
  assert.equal(dueCount(todoList(me, null, summer)), 0, 'no sim scheduled: the database refuses, so nothing is due');
  assert.equal(cardDue(card(2, 8), me, new Date(now)).open, false);
  assert.ok(view(me).includes('disabled'), 'card buttons are off');
}

// No start time: Summer is not due, and when something else is due the tile says so.
{
  const me = senior(null);
  const g = todoGroups(me, null, summer);
  assert.ok(!labels(g.due).includes('Play your summer'), 'Summer needs a start time');
  assert.ok(labels(g.due).includes('Answer your card'), 'the card closing at the next sim is due');
  assert.equal(dueCount(todoList(me, null, summer)), g.due.length);
  assert.doesNotMatch(tile(me), /Nothing due/, 'the tile never says nothing is due while the list has items due');
}

// Open window: cards due at 5 and 8 are two tasks with their own deadlines.
{
  const me = senior(soon);
  const g = todoGroups(me, null, summer);
  assert.deepEqual(labels(g.due), ['Play your summer', 'Answer your card', 'Pick a college']);
  const later = g.later.find((t) => /card/.test(t.label));
  assert.equal(later.label, 'Answer your card', 'the sim-8 card is its own task');
  assert.match(later.sub, /about/, 'a date three sims out is an estimate and says so');
  assert.match(cardDue(card(1, 5), me, new Date(now)).text, /^Due (tonight|today|tomorrow) at /, 'the next sim time is exact');
  assert.ok(!/about/.test(cardDue(card(1, 5), me, new Date(now)).text));
  assert.equal((view(me).match(/disabled/g) || []).length, 0, 'open cards have live buttons');
  assert.doesNotMatch(tile(me), /deadline/i, 'the deadline is said once, above the due list, not again in the status');
}

// A finished summer leaves the count at once.
{
  const me = senior(soon, { open_cards: [], college_offers: [] });
  me.player.summer_run.picks = picks(10);
  assert.equal(dueCount(todoList(me, null, summer)), 0);
  assert.equal(dueCount(todoList(me, null, null)), 0);
}

// No challenge prompt before the offseason sim, and none once the week is locked.
{
  const offers = [{ challenge_id: 'c1', tier: 'easy' }];
  assert.ok(!labels(todoList(senior(soon, { week: null, challenge_offers: offers }), null, summer)).includes('Pick a challenge'));
  const reg = senior(soon, { week: null, challenge_offers: offers, open_cards: [], college_offers: [] });
  reg.next_sim = { ...reg.next_sim, kind: 'regular' };
  const inSeason = todoList(reg, null, summer).filter((t) => t.href === '#week');
  assert.equal(inSeason.length, 1, 'ux4: in season the week and its challenge are one task, not two');
  assert.match(inSeason[0].sub, /Pick a challenge/, 'in season the prompt is back, inside the one line');
  const saved = { ...reg, week: { challenge_id: 'c1', training_focus: 'shooting' }, challenge_offers: [{ challenge_id: 'c1', tier: 'easy', text: 'Score 10 in any game, we believe in you.' }] };
  const after = todoList(saved, null, summer).filter((t) => t.href === '#week');
  assert.equal(after.length, 1, 'after saving, one line');
  assert.equal(after[0].due, false);
  assert.equal(after[0].label, 'Score 10 in any game, we believe in you. Earn 3 skill points if you do.', 'it names the actual goal and pay with unit');
  const half = todoList({ ...saved, week: { training_focus: 'shooting' } }, null, summer).filter((t) => t.href === '#week');
  assert.deepEqual(half.map((t) => t.label), ['Pick a challenge'], 'saved without a goal: just the goal is left');
}

// Home loads the transfer state, so a due transfer shows there too.
{
  const me = senior(soon, { open_cards: [], college_offers: [] });
  me.player.summer_run.picks = picks(10);
  const calls = [];
  me.move = await moveFor(me, async (name) => { calls.push(name); return { enabled: true, request: { kind: 'transfer', status: 'offered', season: 2035 } }; });
  assert.deepEqual(calls, ['cv2_my_move']);
  assert.deepEqual(labels(todoGroups(me, null, summer).due), ['Pick a new team']);
  me.next_sim.scheduled_at = gone;
  assert.deepEqual(labels(todoGroups(me, null, summer).due), [], 'and it closes at the cutoff like the database');
  const warn = console.warn;
  console.warn = () => {};
  assert.deepEqual(await moveFor(me, async () => { throw new Error('down'); }), { failed: true }, 'a failed load shows the retry, not a crash');
  console.warn = warn;
  assert.equal(await moveFor({ player: { status: 'pending' } }, async () => ({})), null);
}
// Review 3, finding 6 (list half): last year's picked contract does not hide this year's open offer.
{
  const me = { player: { level: 'pro', status: 'active', summer_run: { season: 2032, picks: picks(10) } }, week: {},
    next_sim: { season: 2032, seq: 9, status: 'scheduled', kind: 'offseason', scheduled_at: soon },
    contract_offers: [{ season: 2031, status: 'picked' }, { season: 2032, status: 'offered' }] };
  assert.deepEqual(labels(todoGroups(me, null, summer).due), ['Pick a contract']);
  me.contract_offers[1].status = 'picked';
  assert.deepEqual(labels(todoGroups(me, null, summer).due), [], 'this year picked: done');
}
console.log('due-state ok');
