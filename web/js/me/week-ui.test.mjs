import assert from 'node:assert/strict';
import { freshDraft, gamesAhead, gamesNote, savedGoal } from './week-ui.js';

const ranges = { attack_rim: { lo: -1, hi: 2 }, threes: { lo: -1, hi: 1 }, physical: { lo: -2, hi: 1 } };
const me = { player: { last_focus: 'shooting', sliders: { threes: 2, physical: -2, attack_rim: 0 }, slider_ranges: ranges },
  week: { sliders: { attack_rim: 2 } } };
assert.deepEqual(freshDraft(me).sliders, { threes: 1, physical: -2, attack_rim: 2 }, 'an old card value past his range is pulled back in');

const bare = freshDraft({ player: { sliders: { threes: -2, spacing: 'x' } } });
assert.deepEqual(bare.sliders, { threes: -1, spacing: 0 }, 'no ranges on file: the base range, and junk becomes even');
assert.deepEqual(freshDraft({ player: {} }).sliders, {}, 'an old player with no sliders still loads');
assert.equal(gamesNote({ games: 1, games_next: 2 }), null, 'one game: nothing to say');
assert.deepEqual(gamesNote({ games: 'total', games_next: 2 }), { text: 'Added up across the sim · about 2 games this sim', short: false }, 'a total is combined');
assert.deepEqual(gamesNote({ games: 4, games_next: 2, games_basis: 'scheduled' }), { text: 'Needs 4 games that each hit it · 2 games scheduled this sim', short: true });
assert.deepEqual(gamesNote({ games: 2, games_next: 3 }), { text: 'Needs 2 games that each hit it · about 3 games this sim', short: false }, 'each game on its own, as the engine scores it');
assert.equal(gamesAhead({ games_next: 1, games_basis: 'minimum' }), 'at least 1 game this sim', 'a playoff series promises one');
assert.equal(gamesAhead({ games_next: 3, games_basis: 'estimate' }), 'about 3 games this sim', 'only fixtures are called scheduled');
assert.equal(gamesAhead({ games_next: 2, games_basis: 'scheduled' }), '2 games scheduled this sim');
assert.equal(gamesAhead({}), null);
assert.deepEqual(gamesNote({ games: 3 }), { text: 'Needs 3 games that each hit it', short: false });
const offers = [{ challenge_id: 'e1', tier: 'easy', text: 'Score 10 in any game, we believe in you.' }, { challenge_id: 'h1', tier: 'hard', text: 'Get a triple-double' }];
assert.deepEqual(savedGoal({ week: { challenge_id: 'e1' }, challenge_offers: offers }), { tier: 'Easy', text: 'Score 10 in any game, we believe in you.', pay: 3 });
assert.equal(savedGoal({ week: { challenge_id: 'h1' }, challenge_offers: offers }).text, 'Get a triple-double.', 'the goal reads as a sentence');
assert.equal(savedGoal({ week: { challenge_id: 'gone' }, challenge_offers: offers }), null, 'a pick that is no longer offered names nothing');
assert.equal(savedGoal({ week: null, challenge_offers: offers }), null);
console.log('ok week-ui');
