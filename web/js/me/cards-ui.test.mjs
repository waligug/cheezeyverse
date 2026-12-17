import assert from 'node:assert/strict';
import { capPreview, cardBudget, filler, outcomeGains, resultWhen, takeawayText } from './cards-ui.js';

const texts = (effects) => outcomeGains(effects).map((g) => g.text);

assert.deepEqual(texts({ points: 2, ratings: { FtShot: 1 }, morale: -1 }), ['+2 skill points', '+1 Free throws', 'Mood down']);

const capped = texts({ points: 2, ratings: {}, morale: 0, capped: { FtShot: 1 } });
assert.ok(capped.some((t) => t === 'Free throws hit its season limit. You got +1 mood instead.'), 'a capped point says so');
assert.ok(!capped.some((t) => t === '+1 Free throws'), 'and never shows the gain it did not give');
assert.ok(capped.includes('Mood down'), 'the option still cost 1 mood before the swap');

const lifted = texts({ ratings: {}, morale: 1, capped: { Passing: 1 } });
assert.ok(!lifted.includes('Mood up'), 'the swap is not counted twice');

const f = filler({ name: 'Bo', opp: 'Albany Tulips' });
assert.equal(f('{name} beat the {opp}'), 'Bo beat the Albany Tulips');
assert.equal(f('You had {fouls} against the {opp}.', 'A whole sentence.'), 'A whole sentence.', 'a slot nobody can fill never shows');
assert.equal(f('{fouls}'), '', 'no fallback means nothing, not braces');

const room = { room: { FtShot: false, Passing: true, JumpShot: false } };
const shown = capPreview(room, [{ id: 'a', effects: { ratings: { FtShot: 1 }, morale: -1 } }, { id: 'b', effects: { ratings: { Passing: 1 } } }]);
assert.match(shown.options.a, /Mood lift instead of \+1 Free throws/, 'before the pick, the option says it turns into mood');
assert.equal(shown.options.b, undefined, 'a boost with room says nothing');
assert.equal(shown.note, '', 'known options need no general note');
assert.match(capPreview(room, [{ id: 'a', label: 'x' }]).note, /only fit Passing/, 'live cards without effects get a general note');
assert.match(capPreview({ room: { FtShot: false } }, [{ id: 'a' }]).note, /used up this season/);
assert.equal(capPreview({ room: { FtShot: true } }, [{ id: 'a' }]).note, '', 'room everywhere: nothing to warn about');
assert.deepEqual(capPreview(undefined, [{ id: 'a' }]), { options: {}, note: '' }, 'no budget yet, no warning');

const live = [{ id: 'a', label: 'Shoot', effects: { ratings: { FtShot: 1 } } }, { id: 'b', label: 'Rest', effects: { ratings: {} } }];
const dealt = capPreview(cardBudget({ card_room: room }), live);
assert.match(dealt.options.a, /instead of \+1 Free throws/, 'a live deal names the boost that turns into mood');
assert.equal(dealt.options.b, undefined);
assert.equal(dealt.note, '', 'a live deal with its gains needs no general note');
assert.equal(cardBudget({ card_room: room, coach: { card_room: { room: {} } } }), room, 'the page field wins');
assert.equal(cardBudget({ coach: { card_room: room } }), room, 'an older page keeps it in the coach block');
assert.equal(cardBudget({}), undefined);

assert.deepEqual(texts({ points: 1, sliders: { threes: 1 }, tendencies: { '3pUsage': 2, Fouling: -1 } }), ['+1 skill point', 'Takes more threes', 'Fouls less']);
assert.equal(takeawayText('The logo shot paid 8 points and 50 fans.', { points: 8, fans: 50 }, [{ text: '+8 skill points' }]), '', 'redundant takeaway hidden');
assert.equal(takeawayText('No points, but 60 fans and a mood lift of 2. A good mood helps training stick.', { fans: 60, morale: 2 }, [{ text: '+60 fans' }, { text: 'Mood up' }]), 'A good mood helps training stick.', 'removes repeated sentence, keeps separate tip');
assert.equal(takeawayText('Your play style nudges toward taking more threes.', { sliders: { threes: 1 } }, [{ text: 'Takes more threes' }]), '', 'hides slider repeat');
assert.equal(resultWhen({ next_sim: { scheduled_at: new Date(2026, 11, 16, 19).toISOString() } }, new Date(2026, 11, 15, 10)), "Result after tomorrow's 7 PM sim.");
assert.equal(resultWhen({ next_sim: null }), 'Result after the next sim.');

console.log('cards-ui ok');
