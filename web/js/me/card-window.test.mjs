import assert from 'node:assert/strict';

globalThis.document ??= { createElement: () => ({ getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8Array(w * h * 4) }), putImageData() {} }), style: {}, toDataURL: () => 'data:,' }) };
const { cardDue } = await import('./due.js');
const { cardsSection } = await import('./cards-ui.js');
const { mount } = await import('../lib/dom.js');

// A card is answerable until the sim at deadline_seq starts. That sim settles it. Once the next sim is later than
// the deadline, the database refuses answers, so the page must not ask for one.
const now = new Date(2026, 11, 15, 10);
const at = new Date(2026, 11, 15, 19).toISOString();
const card = { id: 7, title: 'Big night', body: 'People are talking.', deadline_seq: 40, answer: null,
  options: [{ id: 'a', label: 'Stay humble' }, { id: 'b', label: 'Talk big' }] };
const me = (seq, extra = {}) => ({ player: { first_name: 'Bo', level: 'prep' }, next_sim: { seq, scheduled_at: at },
  open_cards: [{ ...card, ...extra }] });
// The page reads the real clock, so its sim starts an hour from now.
const view = (m) => { const box = {}; m.next_sim.scheduled_at = new Date(Date.now() + 3600e3).toISOString(); mount(box, cardsSection({ me: m, publicPlayer: null, teams: {} })); return box.innerHTML; };

const open = cardDue(card, me(40), now);
assert.equal(open.expired, false);
assert.equal(open.tonight, true, 'the deadline sim is next: due at its start');
assert.equal(open.text, 'Due tonight at 7 PM');
assert.equal(cardDue(card, me(38), now).expired, false);

const late = cardDue(card, me(41), now);
assert.equal(late.expired, true, 'the deadline sim has started');
assert.equal(late.tonight, false, 'nothing left to do, so it is not due');
assert.equal(late.iso, null);
assert.match(late.text, /^Being settled/);

assert.ok(view(me(40)).includes('data-option'), 'an open card has its answer buttons');
const settling = view(me(41));
assert.ok(!settling.includes('data-option'), 'no buttons on a card the database refuses');
assert.match(settling, /Being settled/);
assert.match(settling, /safe pick/);
assert.match(view(me(41, { answer: 'b' })), /Locked in/, 'an answer given in time still shows as locked in');
assert.equal(cardDue({ deadline_seq: null }, me(41), now).expired, false, 'an old card without a deadline is never expired');
console.log('card window ok');
