import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { dueCount, todoList } from './todo.js';
import { cardDue, dayWord, simName, whenText } from './due.js';

const summer = JSON.parse(readFileSync(new URL('../../../content/summer.json', import.meta.url), 'utf8'));
const at = new Date(Date.now() + 3 * 3600e3);
const base = (extra = {}) => ({ player: { level: 'prep', status: 'active', points: 0 }, next_sim: { seq: 40, status: 'scheduled', scheduled_at: at.toISOString(), season: 2028 }, ...extra });

const off = (picks) => base({ next_sim: { ...base().next_sim, kind: 'offseason' }, player: { level: 'prep', status: 'active', summer_run: { season: 2028, picks } } });
const labels = (me) => todoList(me, null, summer).map((t) => t.label);
assert.ok(labels(off([])).includes('Play your summer'), 'open summer is on the list');
assert.equal(todoList(off([]), null, summer).find((t) => t.label === 'Play your summer').href, '#summer');
assert.ok(labels(off(Array.from({ length: 4 }, () => ({ c: 'x', r: 1 })))).includes('Play your summer'), 'half done still counts');
assert.ok(!labels(off(Array.from({ length: 30 }, () => ({ c: 'x', r: 1 })))).includes('Play your summer'), 'a finished summer drops off');
assert.ok(!labels(base()).includes('Play your summer'), 'no summer in season');

const card = (seq) => base({ open_cards: [{ id: 1, deadline_seq: seq, answer: null }] });
assert.equal(todoList(card(40), null)[0].due, true, 'a card closing at the next sim is due');
assert.equal(todoList(card(42), null)[0].due, false, 'a card with sims left can wait');
assert.match(todoList(card(42), null)[0].sub, /^Due .+ at .+\. No answer takes the safe pick\.$/);
assert.equal(dueCount(todoList({ ...card(42), week: { challenge_id: 'c' } }, null)), 0, 'nothing due once the week is saved');

const now = new Date(2026, 11, 15, 10, 0);
assert.equal(dayWord(new Date(2026, 11, 15, 19).toISOString(), now), 'tonight');
assert.equal(dayWord(new Date(2026, 11, 16, 19).toISOString(), now), 'tomorrow');
assert.match(dayWord(new Date(2026, 11, 18, 19).toISOString(), now), /^[A-Z][a-z]+day$/);
assert.match(whenText(new Date(2026, 11, 15, 19).toISOString(), now), /^tonight at 7 PM$/);
const me = { next_sim: { seq: 40, scheduled_at: new Date(2026, 11, 15, 19).toISOString() } };
assert.equal(cardDue({ deadline_seq: 41 }, me, now).text, 'Due in 2 sims, about tomorrow at 7 PM', 'one deadline source: the sim it closes at, and a later sim time is an estimate');
assert.equal(cardDue({ deadline_seq: 40 }, me, now).tonight, true);
assert.equal(simName(me, now), "tonight's sim");
console.log('todo ok');

// Review 2, finding 3: one list of what is due, the same on My Player and Home.
{
  const { readFileSync: rf } = await import('node:fs');
  const { indexTree } = await import('./rules.js');
  const { todoGroups } = await import('./todo.js');
  const index = indexTree(JSON.parse(rf(new URL('../../../game/tree.json', import.meta.url), 'utf8')));
  const offseason = { ...base().next_sim, kind: 'offseason' };
  const picks = (n) => Array.from({ length: n }, () => ({ c: 'x', r: 1 }));
  const senior = { player: { level: 'prep', status: 'active', points: 0, summer_run: { season: 2028, picks: picks(10) } }, next_sim: offseason,
    week: { challenge_id: 'c' }, college_offers: [{ id: 1, status: 'offered' }, { id: 2, status: 'offered' }] };
  for (const content of [summer, null]) {
    const g = todoGroups(senior, null, content);
    assert.deepEqual(g.due.map((t) => t.label), ['Pick a college'], 'a senior with offers must pick a college before the offseason sim (content ' + Boolean(content) + ')');
    assert.match(g.due[0].sub, /offseason sim/);
    assert.equal(dueCount(todoList(senior, null, content)), 1, 'never "all set" while the college pick is open');
  }
  const midSeason = { ...senior, next_sim: { ...offseason, kind: 'regular' } };
  assert.equal(todoGroups(midSeason, null, summer).due.length, 0, 'during the season the college pick can wait');
  assert.match(todoGroups(midSeason, null, summer).later[0].sub, /offseason sim/, 'and it says until when');

  const mid = (n) => ({ ...senior, college_offers: [{ id: 1, status: 'picked' }], player: { ...senior.player, summer_run: { season: 2028, picks: picks(n) } } });
  for (const n of [1, 5, 9]) {
    for (const content of [summer, null]) {
      assert.ok(todoGroups(mid(n), null, content).due.some((t) => t.label === 'Play your summer'), `summer with ${n} picks is unfinished (content ${Boolean(content)})`);
    }
  }
  assert.ok(!todoList(mid(10), null, null).some((t) => t.label === 'Play your summer'), 'ten picks finish the summer, even without the content file');
  assert.match(todoGroups(mid(4), null, summer).due[0].sub, /6 picks left/);

  const optional = { player: { level: 'college', status: 'active', points: 500 }, next_sim: offseason, week: { challenge_id: 'c' }, declare_open: true,
    open_cards: [{ id: 3, deadline_seq: 43, answer: null }], nodes: [] };
  optional.next_sim = { ...offseason, seq: 40 };
  optional.player.summer_run = { season: 2028, picks: picks(10) };
  const g = todoGroups(optional, index, summer);
  assert.equal(g.due.length, 0, 'only optional things: nothing is due');
  assert.ok(g.later.length >= 3, 'skills, a later card and the draft window are still listed');
  assert.ok(g.later.some((t) => /skill/.test(t.label)) && g.later.some((t) => /card/.test(t.label)) && g.later.some((t) => /draft/i.test(t.label)));
  assert.match(g.later.find((t) => /draft/i.test(t.label)).sub, /^Optional\./, 'the early draft window is optional and says when it closes');
  assert.equal(dueCount(todoList(optional, index, summer)), 0);
  console.log('todo ok review-2');
}

// Second UX review: finding 1 (finished summer) and finding 12 (expired cards).
{
  const { todoGroups } = await import('./todo.js');
  const offseason = { ...base().next_sim, kind: 'offseason' };
  const done = { player: { level: 'college', status: 'active', summer_run: { season: 2028, picks: Array.from({ length: 10 }, () => ({ c: 'x', r: 1 })) } }, next_sim: offseason, week: { challenge_id: 'c' } };
  for (const content of [summer, null]) {
    const g = todoGroups(done, null, content);
    assert.equal(g.due.length, 0, 'a finished summer leaves Due at once');
    assert.ok(!g.later.some((t) => /summer/i.test(t.label)), 'and is not an optional task either');
    assert.deepEqual(g.quiet.map((t) => [t.label, t.href]), [['View summer journal', '#summer']], 'it becomes a quiet journal link');
    assert.equal(dueCount(todoList(done, null, content)), 0);
  }
  assert.equal(todoGroups({ ...done, next_sim: base().next_sim }, null, summer).quiet.length, 0, 'no journal link outside the offseason window');
  const expired = base({ open_cards: [{ id: 1, deadline_seq: 39, answer: null }], week: { challenge_id: 'c' } });
  assert.ok(!todoList(expired, null).some((t) => /card/i.test(t.label)), 'an expired card being settled is not an action');
  const mixed = base({ open_cards: [{ id: 1, deadline_seq: 39, answer: null }, { id: 2, deadline_seq: 41, answer: null }], week: { challenge_id: 'c' } });
  assert.deepEqual(todoList(mixed, null).filter((t) => /card/i.test(t.label)).map((t) => t.label), ['Answer your card'], 'only the live card counts');
  console.log('todo ok ux2');
}
