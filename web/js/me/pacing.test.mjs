import assert from 'node:assert/strict';
import { loadPacingFlags, parsePacingFlag } from '../lib/players.js';
import { traitsBlock } from './traits-ui.js';

const str = (x) => (typeof x === 'string' ? x : String(Object.getOwnPropertySymbols(x).map((s) => x[s])[0] ?? x));

// Literal JSON true only
assert.equal(parsePacingFlag(true), true);
for (const v of [false, null, undefined, 'true', 'True', 1, 0, {}, []]) {
  assert.equal(parsePacingFlag(v), false, `expected false for ${JSON.stringify(v)}`);
}

// Parallel settings read succeeds
const okRes = await loadPacingFlags(['progress_view_v1', 'trait_loadout_v1'], async (k) => (k === 'progress_view_v1' ? true : 'true'));
assert.deepEqual(okRes, { flags: { progress_view_v1: true, trait_loadout_v1: false }, failed: false });

// Failed settings read closes actions and reports failure
const failRes = await loadPacingFlags(['progress_view_v1', 'trait_loadout_v1'], async () => { throw new Error('offline'); });
assert.deepEqual(failRes, { flags: { progress_view_v1: false, trait_loadout_v1: false }, failed: true });

// Preview copy + no duplicate locked row + flagsFailed error message
const pubNoEarned = {
  slots: 2,
  level: 'prep',
  worn: [],
  list: [
    { id: 'sniper', name: 'Sniper', does: 'Threes.', what: 'threes', noun: ['three', 'threes'], count: 34, season: 34, tier: 0, label: '', worn: false, capped: false, pct: 50, left: 34, next_label: 'Bronze' },
    { id: 'bucket', name: 'Bucket Getter', does: 'Points.', what: 'points', noun: ['point', 'points'], count: 100, season: 310, tier: 0, label: '', worn: false, capped: false, pct: 16, left: 520, next_label: 'Bronze' },
  ],
};
const previewHtml = str(traitsBlock(pubNoEarned, {
  loadoutOn: true,
  ownerTraits: { earned: [], auto: [], slots: 2, worn: ['sniper'], preview: 'sniper', preview_active: true, next_preview: null, left_to_preview: null, retired: false },
  pinnedTrait: null,
  flagsFailed: true,
}));
assert.ok(previewHtml.includes('Half strength until your first Bronze.'));
assert.equal((previewHtml.match(/Preview/g) || []).length, 1, 'Preview badge must appear once');
assert.ok(previewHtml.includes('Reload to check your choices.'));
assert.equal((previewHtml.match(/<b>Sniper<\/b>/g) || []).length, 1, 'preview trait must not duplicate in locked list');
assert.ok(!previewHtml.includes('data-pin-trait'), 'preview trait cannot be pinned');

console.log('pacing tests ok');
