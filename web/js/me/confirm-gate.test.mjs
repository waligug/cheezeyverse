import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// UX review 4, finding 1: an open confirmation follows the same deadline as the page, and the demo refuses what the
// database refuses. Finding 6: one status line per decision group.
globalThis.document ??= { createElement: () => ({ getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8Array(w * h * 4) }), putImageData() {} }), style: {}, toDataURL: () => 'data:,' }) };
const store = new Map();
Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) } });
const { gateButton } = await import('../lib/countdown.js');
const { dbRefusal } = await import('./due.js');
const { declareWhy, cardsSection } = await import('./cards-ui.js');
const { createDemo } = await import('./demo.js');
const { manageHtml } = await import('../fans/manage.js');
const { mount } = await import('../lib/dom.js');

const later = (ms) => new Date(Date.now() + ms).toISOString();
const draw = (fn, ctx) => { const box = {}; mount(box, fn(ctx)); return box.innerHTML; };
const count = (s, re) => (s.match(re) || []).length;

// The gate greys out Yes and shows why while the pick is closed, checks again on demand, and stops with the dialog.
{
  let reason = '';
  const yes = { disabled: false };
  const why = { textContent: '', hidden: true };
  const gate = gateButton(yes, why, () => reason, { every: 5 });
  assert.equal(yes.disabled, false, 'open: Yes works');
  assert.equal(why.hidden, true);
  reason = 'The offseason sim is about to run. Your pick is locked.';
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(yes.disabled, true, 'the deadline passes with the dialog open: Yes goes grey without a tap');
  assert.equal(why.textContent, reason, 'and the dialog says why');
  assert.equal(why.hidden, false);
  reason = '';
  assert.equal(gate.run(), '', 'the tap checks again right then');
  assert.equal(yes.disabled, false);
  gate.stop();
  reason = 'closed';
  await new Promise((r) => setTimeout(r, 30));
  assert.equal(yes.disabled, false, 'a closed dialog stops checking');
  assert.equal(gate.run(), 'closed');
  const thrown = gateButton({}, {}, () => { throw new Error('boom'); }, { every: 1e6 });
  assert.match(thrown.run(), /try again/, 'a broken check keeps Yes shut');
  thrown.stop();
  assert.equal(gateButton({}, {}, null).run(), '', 'no check: an ordinary dialog');
}

// dbRefusal is cv2_lock_sim: a running sim, no sim, or past the start time. No start time is not a refusal.
{
  const now = Date.parse('2026-12-16T12:00:00Z');
  const sim = (at, extra = {}) => ({ next_sim: { id: 9, seq: 40, status: 'scheduled', scheduled_at: at, ...extra } });
  assert.equal(dbRefusal(sim('2026-12-16T13:00:00Z'), now), '');
  assert.equal(dbRefusal(sim(null), now), '', 'no start time yet: the database takes it');
  assert.match(dbRefusal(sim('2026-12-16T12:00:00Z'), now), /about to run/, 'at the start time: refused');
  assert.match(dbRefusal(sim('2026-12-16T11:00:00Z'), now), /about to run/);
  assert.match(dbRefusal({ ...sim('2026-12-16T13:00:00Z'), sim_running: true }, now), /running/);
  assert.match(dbRefusal(sim('2026-12-16T13:00:00Z', { status: 'running' }), now), /running/);
  assert.match(dbRefusal({ next_sim: null }, now), /No sim is scheduled/);
}

// The demo says no past the cutoff, like the database, and yes before it.
{
  const root = new URL('../../../', import.meta.url);
  const json = (p) => JSON.parse(readFileSync(new URL(p, root), 'utf8'));
  const universe = json('web/data/sample/universe.json');
  const demo = createDemo({ tree: json('game/tree.json'), cards: json('content/choice_cards.json'), challenges: json('content/challenges.json'), universe });
  const me = await demo.me();
  const deal = me.open_cards[0];
  assert.ok(deal, 'the demo deals a card');
  {
    const late = { ...me, next_sim: { ...me.next_sim, scheduled_at: later(-60e3) } };
    const pinned = Object.assign(Object.create(demo), { me: async () => late });
    await assert.rejects(pinned.call('cv2_answer_card', { deal_id: deal.id, option_id: deal.options[0].id }), /about to run/, 'demo: a card answer past the cutoff is refused');
    const running = Object.assign(Object.create(demo), { me: async () => ({ ...me, sim_running: true }) });
    await assert.rejects(running.call('cv2_answer_card', { deal_id: deal.id, option_id: deal.options[0].id }), /running/, 'demo: refused while a sim runs');
    const none = Object.assign(Object.create(demo), { me: async () => ({ ...me, next_sim: null }) });
    await assert.rejects(none.call('cv2_answer_card', { deal_id: deal.id, option_id: deal.options[0].id }), /No sim/, 'demo: refused with no sim set');
    await demo.call('cv2_answer_card', { deal_id: deal.id, option_id: deal.options[0].id });
    assert.equal((await demo.me()).open_cards.find((d) => d.id === deal.id)?.answer, deal.options[0].id, 'demo: before the cutoff it takes the answer');
  }
  const late = { ...me, next_sim: { ...me.next_sim, scheduled_at: later(-60e3) } };
  const pinned = Object.assign(Object.create(demo), { me: async () => late });
  for (const [name, args] of [['cv2_pick_college', { offer_id: 1 }], ['cv2_declare_early', { declare_flag: true }], ['cv2_request_move', {}], ['cv2_respec', {}]]) {
    await assert.rejects(pinned.call(name, args), /about to run/, 'demo refuses ' + name + ' past the cutoff');
  }
}

// The draft call shares the reason the page and the open sheet show.
{
  const me = (kind, at, extra = {}) => ({ player: { declare_early: false }, next_sim: { id: 3, seq: 9, kind, status: 'scheduled', scheduled_at: at }, can_declare: true, ...extra });
  assert.equal(declareWhy(me('offseason', later(3600e3))), '');
  assert.match(declareWhy(me('offseason', later(-1000))), /locked/, 'past the offseason cutoff: closed');
  assert.match(declareWhy(me('offseason', later(3600e3), { can_declare: false })), /second college season/);
  assert.equal(declareWhy(me('offseason', later(3600e3), { can_declare: false }), false), '', 'staying in college is not held to can_declare');
}

// A paused card says why once, not in the corner and again under the answers.
{
  const card = { id: 7, title: 'Big night', body: 'People are talking.', deadline_seq: 40, answer: null, options: [{ id: 'a', label: 'Stay humble' }, { id: 'b', label: 'Talk big' }] };
  const paused = draw(cardsSection, { me: { player: { first_name: 'Bo', level: 'prep' }, next_sim: { seq: 40, status: 'scheduled', scheduled_at: later(3600e3) }, sim_running: true, open_cards: [card] }, publicPlayer: null, teams: {} });
  assert.equal(count(paused, /Closed while the sim runs/g), 1, 'one reason on the card');
  assert.match(paused, /class="cc-due[^"]*">Paused</);
  const open = draw(cardsSection, { me: { player: { first_name: 'Bo', level: 'prep' }, next_sim: { seq: 40, status: 'scheduled', scheduled_at: later(3600e3) }, open_cards: [card] }, publicPlayer: null, teams: {} });
  assert.match(open, /Due /);
  assert.match(open, /No answer by then takes the safe pick/);
}

// Sponsors: one status line for the group, and offers say they are paused, not just open.
{
  const page = (extra) => ({ owner: true, enabled: true, slots: 2, next_seq: 40, drop_cost: 19,
    deals: [{ id: 1, brand_id: 'a', name: 'Gooch', tier: 1, pay: 1, sims: 6, sims_left: 3, exposure: 2, status: 'active' }],
    offers: [{ id: 2, brand_id: 'b', name: 'Mop Co', tier: 1, pay: 1, sims: 6, exposure: 2, status: 'offered', expires_seq: 41 }], ...extra });
  const shut = draw(manageHtml, page({ sim_running: true }));
  assert.equal(count(shut, /Closed while the sim runs/g), 1, 'the reason shows once');
  assert.match(shut, /class="fd-status"[^>]*>Closed while the sim runs/, 'in the live status line, which the cutoff timer rewrites');
  assert.match(shut, /Paused for now\. Open for 2 more sims/);
  const open = draw(manageHtml, page({ next_sim: { seq: 40, status: 'scheduled', scheduled_at: later(3600e3) } }));
  assert.doesNotMatch(open, /Paused/);
  assert.match(open, /Open for 2 more sims/);
}

// The receipt right after Save names the goal itself, the way Home does.
{
  const { weekSection, freshDraft } = await import('./week-ui.js');
  const game = (name) => JSON.parse(readFileSync(new URL('../../../game/' + name + '.json', import.meta.url), 'utf8'));
  const data = { training: game('training'), sliders: game('sliders') };
  const focus = data.training.focuses[0];
  const me = { player: { level: 'prep', sliders: {}, slider_ranges: {} }, next_sim: { id: 12, seq: 40, kind: 'regular', status: 'scheduled', scheduled_at: later(3 * 3600e3) },
    week: { challenge_id: 'c1', training_focus: focus.id }, challenge_offers: [{ challenge_id: 'c1', tier: 'easy', text: 'Grab six boards in a game.' }] };
  const html = draw(weekSection, { me, data, draft: freshDraft(me), publicPlayer: null, weekSaved: true });
  assert.match(html, /class="saved-pill">Saved<\/span>/, 'saved pill shows by Weekly challenge');
  assert.match(html, /id="save-week" disabled>Saved<\/button>/, 'saved state shows quiet disabled Saved button');
  assert.match(html, /id="week-msg" role="status"><\/p>/, 'no redundant recap text under Saved button');
}

// Review 5, finding 10: one boundary and one clock for the state, the redraw timer and the countdown.
{
  const { simState, syncClock, atLock, lockAt, nowFor, respecShut } = await import('./due.js');
  const delays = [];
  const fake = (fn, ms) => { delays.push(ms); return 1; };
  const at = (ms) => ({ next_sim: { id: 1, seq: 4, status: 'scheduled', scheduled_at: new Date(Date.now() + ms).toISOString() } });
  const near = at(1750);
  assert.equal(simState(near), 'open', '1,750 ms left: still open');
  assert.equal(atLock(near, () => {}, fake), 1, 'and the redraw timer is set, not skipped');
  assert.ok(delays[0] > 0 && delays[0] < 1000, 'it fires at the boundary, about 300 ms out');
  const inside = at(1000);
  assert.notEqual(simState(inside), 'open', 'inside the grace: already closed when drawn');
  assert.equal(atLock(inside, () => {}, fake), 0, 'so there is nothing left to wait for');
  assert.ok(Math.abs(lockAt(near) - (Date.parse(near.next_sim.scheduled_at) - 1500)) < 2, 'the countdown counts to the same moment');

  // A reply that took four seconds: the database read its clock early in the trip, the cutoff passed in transit.
  const sent = Date.parse('2026-12-17T00:59:56Z');
  const got = sent + 4000;
  const slow = { now: new Date(sent + 10).toISOString(), next_sim: { id: 1, seq: 4, status: 'scheduled', scheduled_at: new Date(sent + 3500).toISOString() } };
  syncClock(slow, got, sent);
  assert.notEqual(simState(slow, {}, got + slow.clockOffset), 'open', 'closed at receipt, 500 ms after the cutoff');
  const old = { ...slow };
  syncClock(old, got);
  assert.equal(simState(old, {}, got + old.clockOffset), 'open', 'measured at receipt only, it would still say open');
  assert.equal(typeof nowFor(slow), 'number');

  // The reset entry reads its window on the server clock.
  const ahead = { now: new Date(Date.now() + 2 * 3600e3).toISOString(), next_sim: null, player: { respec_until: new Date(Date.now() + 3600e3).toISOString() } };
  syncClock(ahead);
  assert.match(respecShut(ahead), /window has closed/, 'the server is past the reset window though the phone is not');
  assert.equal(respecShut({ next_sim: null, player: { respec_until: new Date(Date.now() + 3600e3).toISOString() } }), '', 'no sim set: open');
}

// The demo lets a reset through with no sim set or running, like the database.
{
  const root = new URL('../../../', import.meta.url);
  const json = (p) => JSON.parse(readFileSync(new URL(p, root), 'utf8'));
  const demo = createDemo({ tree: json('game/tree.json'), cards: json('content/choice_cards.json'), challenges: json('content/challenges.json'), universe: json('web/data/sample/universe.json') });
  const base = await demo.me();
  const none = Object.assign(Object.create(demo), { me: async () => ({ ...base, next_sim: null }) });
  await assert.rejects(none.call('cv2_respec', {}), /only open for a short time/, 'no sim: past the lock, on to its own rules');
  const run = Object.assign(Object.create(demo), { me: async () => ({ ...base, next_sim: null, sim_running: true }) });
  await assert.rejects(run.call('cv2_respec', {}), /running/, 'a running sim still holds it');
}

console.log('confirm-gate tests passed');
