import assert from 'node:assert/strict';
import { emptyText, endWhy, energyNow, pinText, energyText, focusedOf, friendly, gradeOf, keyOf, leftText, lockedOf, lostBonus, memorable, revealFor, savedText, wastedText, screenOf, stopsFor, summerPlayer, toneOf, twistBase, whereText } from './summer-ui.js';

assert.equal(revealFor(0, null), null, 'nothing played, nothing to reveal');
assert.equal(revealFor(5, null), null, 'no record on this device: no surprise replay');
assert.equal(revealFor(5, 5), null, 'already seen');
assert.deepEqual(revealFor(3, 2), { kind: 'week', index: 0 }, 'week 1 twist just saved');
assert.deepEqual(revealFor(9, 8), { kind: 'week', index: 3 });
assert.deepEqual(revealFor(5, 2), { kind: 'week', index: 1 }, 'missed reveals show the latest week');
assert.deepEqual(revealFor(10, 9), { kind: 'finale' });
assert.equal(revealFor(2, 1), null, 'an activity pick has nothing to reveal');
assert.equal(revealFor(1, 0), null, 'a crew pick has nothing to reveal');

assert.equal(gradeOf({ grade: 'bust', tired: true }), 'tired');
assert.equal(gradeOf({ grade: 'fine', tired: true }), 'fine');
assert.equal(gradeOf({ grade: 'great' }), 'great');

assert.equal(toneOf('Mood -2'), 'bad');
assert.equal(toneOf("Coach's trust -1"), 'bad');
assert.equal(toneOf('+30 fans'), 'good');
assert.equal(toneOf('+1 in what you train'), 'good');
assert.equal(energyText(-2), '-2 energy');
assert.equal(energyText(1), '+1 energy');
assert.equal(energyText(0), 'No energy change');

assert.equal(keyOf({ id: 'family' }), 'family');
assert.equal(keyOf({ pick: 'b', label: 'x' }), 'b');

assert.equal(friendly(new TypeError('Failed to fetch')).startsWith('That did not save'), true);
assert.equal(friendly(new Error('The offseason sim is about to run. Your summer is locked.')), 'The offseason sim is about to run. Your summer is locked.');
assert.equal(friendly(new Error('null value in column "summer_run" violates not-null constraint')).startsWith('That did not save'), true);
assert.equal(friendly(null).startsWith('That did not save'), true);

const weeks = [{ week: 1, grade: 'great' }, { week: 2, grade: 'bust', tired: true }];
const mid = stopsFor({ step: 5, done: false, weeks });
assert.deepEqual(mid.map((s) => s.state), ['done', 'done', 'done', 'now', 'todo', 'todo']);
assert.deepEqual(mid.map((s) => s.grade || null), [null, 'great', 'tired', null, null, null]);
assert.equal(stopsFor({ step: 6, done: false, weeks })[3].state, 'now', 'twist step keeps its week current');
assert.equal(stopsFor({ step: 0, done: false, weeks: [] })[0].state, 'now');
assert.equal(stopsFor({ step: 9, done: false, weeks: [1, 2, 3, 4].map((week) => ({ week, grade: 'fine' })) })[5].state, 'now');
assert.equal(stopsFor({ step: 10, done: true, weeks: [1, 2, 3, 4].map((week) => ({ week, grade: 'fine' })) })[5].state, 'done');

const ui = { started: false, reveal: null };
assert.equal(screenOf({ step: 0, done: false, pending: { kind: 'crew' } }, ui), 'start');
assert.equal(screenOf({ step: 0, done: false, pending: { kind: 'crew' } }, { ...ui, started: true }), 'crew');
assert.equal(screenOf({ step: 3, done: false, pending: { kind: 'activity' } }, { ...ui, reveal: { kind: 'week', index: 0 } }), 'reveal');
assert.equal(screenOf({ step: 4, done: false, pending: { kind: 'twist' } }, ui), 'twist');
assert.equal(screenOf({ step: 10, done: true, pending: null }, ui), 'journal');
assert.equal(screenOf({ step: 10, done: true, pending: null }, { ...ui, reveal: { kind: 'finale' } }), 'reveal');

// Finding 8: no choices after the deadline or without one.
const soon = { next_sim: { scheduled_at: new Date(Date.now() + 3600e3).toISOString() } };
assert.equal(lockedOf(soon), false);
assert.equal(lockedOf({ next_sim: { scheduled_at: new Date(Date.now() - 1000).toISOString() } }), true);
assert.equal(lockedOf({ next_sim: { scheduled_at: null } }), true, 'no start time: the database refuses, so the page does too');
assert.equal(screenOf({ step: 3, done: false, pending: { kind: 'activity' } }, ui, { locked: true }), 'locked');
assert.equal(screenOf({ step: 10, done: true, pending: null }, ui, { locked: true }), 'journal', 'a finished summer still shows');

// Finding 4: a pro waits for the band the engine published; the frozen level wins.
const me = (level, run = null) => ({ player: { level, summer_run: run }, next_sim: { season: 2026 } });
assert.equal(summerPlayer(me('pro'), null), null, 'pro without his page: no game, no guessed menu');
assert.equal(summerPlayer(me('pro'), { age: 33 }), null, 'the old age field is not enough');
assert.equal(summerPlayer(me('pro'), { summer_band: 'vet', summer_age: 33 }).age, 33);
assert.equal(summerPlayer(me('prep'), null).level, 'prep', 'prep and college do not need the page');
assert.equal(summerPlayer(me('college', { season: 2026, level: 'pro', picks: [] }), null), null, 'frozen level is pro');
assert.equal(summerPlayer(me('pro', { season: 2026, level: 'college', picks: [] }), null).level, 'college');
// Review 3, finding 8: once he started, the age stored with his run wins over whatever the page says now.
const run30 = { season: 2026, level: 'pro', picks: [{ c: 'fun', r: 1 }], age: 30 };
assert.equal(summerPlayer(me('pro', run30), { summer_band: 'pro', summer_age: 29 }).age, 30);
assert.equal(summerPlayer(me('pro', run30), null).age, 30, 'a started pro run plays on without his page');
assert.equal(summerPlayer(me('pro', { ...run30, age: null }), { summer_band: 'pro', summer_age: 29 }).age, 29);

// Finding 9: an option shows its real energy change and says why it differs.
assert.equal(wastedText({ energy: 1, gain: 1, after: 4 }, 5), '');
assert.equal(wastedText({ energy: 1, gain: 0, after: 5 }, 5), 'Your tank is already full');
assert.equal(wastedText({ energy: -1, gain: 0, after: 5 }, 5), 'Costs nothing. Your tank stays full');
assert.equal(wastedText({ energy: -1, gain: 0, after: 0 }, 5), 'No energy left to lose');
assert.equal(wastedText({ energy: 1, gain: 0, after: 0 }, 5), 'Not enough to get you off empty');

// Round 3: each week has two labelled parts on the track and in the top row.
const parts = stopsFor({ step: 4, done: false, weeks: [{ week: 1, grade: 'fine' }] });
assert.deepEqual(parts.map((s) => s.part ?? null), [null, 2, 1, 0, 0, null], 'week 2 plan done, twist next');
assert.deepEqual(whereText({ pending: { week: 2 } }, { reveal: null }, 'activity'), ['Week 2 of 4 · Part 1', 'Plan the week']);
assert.deepEqual(whereText({ pending: { week: 2 } }, { reveal: null }, 'twist'), ['Week 2 of 4 · Part 2', 'Midweek twist']);
assert.deepEqual(whereText({}, { reveal: { kind: 'week', index: 0 } }, 'reveal'), ['Week 1 of 4', 'How it went']);

// Focus only while he plays: not on the start screen or the journal. Time running out mid-game keeps him on his summary.
assert.equal(focusedOf({ focus: true }, 'activity'), true);
assert.equal(focusedOf({ focus: true }, 'reveal'), true);
assert.equal(focusedOf({ focus: false }, 'twist'), false);
for (const s of ['start', 'journal']) assert.equal(focusedOf({ focus: true }, s), false);
assert.equal(focusedOf({ focus: true }, 'locked'), true);
assert.equal(focusedOf({ focus: false }, 'locked'), false);

// The postcard quotes his best week, else his worst.
const wk = (week, grade, extra = {}) => ({ week, grade, name: 'Camp', text: `w${week}`, ...extra });
assert.equal(memorable({ weeks: [wk(1, 'fine'), wk(2, 'great'), wk(3, 'bust')] }).text, 'w2');
assert.equal(memorable({ weeks: [wk(1, 'fine'), wk(2, 'bust'), wk(3, 'bust', { tired: true })] }).tag, 'Worst week');
assert.equal(memorable({ weeks: [wk(1, 'bust', { away: true })], finale: { line: 'f' } }).text, 'f', 'away weeks are not his story');
assert.equal(memorable({ weeks: [] }), null);

// Endings explain themselves.
const sum = { summer: { endings: { fresh: { energy: 4 }, cooked: { energy: 0 }, variety: { need: 'work' } }, kinds: { work: 'Work' } } };
assert.match(endWhy({ id: 'fresh' }, sum), /4 or more energy/);
assert.match(endWhy({ id: 'cooked' }, sum), /no energy left/);
assert.match(endWhy({ id: 'variety' }, sum), /work included/);
assert.equal(endWhy({ id: 'crew' }, sum), '');

console.log('summer-ui ok');

// Fourth video review, finding 4: the last hour shows in the top row, and running out leaves a summary.
const at = '2026-12-17T01:00:00Z';
const t0 = Date.parse(at);
assert.equal(leftText(at, t0 - 2 * 3600e3), '', 'more than an hour: the top row stays quiet');
assert.equal(leftText(at, t0 - 39 * 60e3 - 57e3), '39 min left');
assert.equal(leftText(at, t0 - 299e3), '4:59 left', 'under five minutes it counts seconds');
assert.equal(leftText(at, t0 - 500), '0:01 left');
assert.equal(leftText(at, t0), '');
const sc = { summer: { weeks: 4, crews: [{ id: 'family', effects: { morale: 2 } }, { id: 'grinders', effects: {} }], finales: { prep: [{}] } }, me: { next_sim: { kind: 'offseason', scheduled_at: at } } };
const two = { weeks: [{ grade: 'fine' }, { grade: 'great' }], crew: 'family', band: 'prep', totals: {} };
const past = t0 + 1;
assert.deepEqual(savedText(two, sc, past).title, '2 weeks saved.');
assert.deepEqual(savedText(two, sc, past).lines, ['The last 2 weeks are a bust.', 'No crew bonus (Mood +2).']);
assert.deepEqual(savedText({ ...two, crew: 'grinders', weeks: [{ grade: 'fine' }, { grade: 'fine' }, { grade: 'fine' }] }, sc, past).lines, ['The last week is a bust.'], 'no bonus to lose, none mentioned');
assert.deepEqual(savedText({ ...two, weeks: [1, 2, 3, 4].map(() => ({ grade: 'fine' })) }, sc, past).lines, ['No last weekend. Your four weeks count.']);
assert.match(savedText({ weeks: [], crew: null, band: 'prep' }, sc, past).lines[0], /family plans it/);
assert.equal(savedText(two, { ...sc, me: { next_sim: {} } }).title, 'Your summer is on hold.');
assert.equal(savedText(two, { ...sc, me: { sim_running: true, next_sim: { scheduled_at: at } } }, t0 - 600e3).title, 'Your summer is on hold.', 'a running sim is a pause, not the end');
assert.equal(lockedOf({ sim_running: true, next_sim: { kind: 'offseason', scheduled_at: at } }, t0 - 600e3), true, 'no picks while a sim runs');
assert.equal(lockedOf({ clockOffset: 120e3, next_sim: { kind: 'offseason', scheduled_at: new Date(Date.now() + 60e3).toISOString() } }), true, 'the database clock decides');
assert.deepEqual(lostBonus({ crew: 'family', end: [{ id: 'partial' }] }, sc), { morale: 2 }, 'a partial summer says what it lost');
assert.equal(lostBonus({ crew: 'family', end: [{ id: 'crew', effects: { morale: 2 } }] }, sc), null);
assert.equal(lostBonus({ crew: 'grinders', end: [] }, sc), null);

// Finding 8: one energy story on a twist. The top row and the bar start from the energy after the activity.
const tw = { name: 'Travel Ball', tired: true, act: { energy: -2 }, options: [{ after: 0, gain: 0 }, { after: 0, gain: 0 }] };
assert.equal(twistBase(tw), 0);
assert.match(emptyText(tw), /^Travel Ball uses your last energy\. No great week now/);
assert.equal(emptyText({ ...tw, tired: false }), 'Travel Ball uses your last energy.');
assert.equal(emptyText({ ...tw, options: [{ after: 2, gain: -1 }] }), '', 'energy left: nothing to say');
assert.match(emptyText(tw, 0), /^You started this week empty\. No great week now/, 'already empty: the activity took nothing');
assert.equal(emptyText({ ...tw, tired: false }, 2), 'Travel Ball uses your last energy.');
assert.match(pinText(true), /would not load/, 'a failed archive fetch never promises the old price');
assert.doesNotMatch(pinText(false), /still pays|way you saw/);
// ux5: leaving at the twist, the Continue card showed the energy before the week's activity, the top bar after it
const atTwist = { energy: 3, maxEnergy: 5, pending: { kind: 'twist', options: [{ after: 2, gain: 0 }, { after: 3, gain: 1 }] } };
assert.equal(energyNow(atTwist, 'twist'), 2, 'camp is already paid at the twist');
assert.equal(energyNow(atTwist, 'activity'), 3, 'before the week is picked nothing is paid');
assert.equal(energyNow({ ...atTwist, pending: {} }, 'twist'), 3, 'no options yet: what he has');
console.log('summer-ui review 4 ok');
