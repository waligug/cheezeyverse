import assert from 'node:assert/strict';
import {
  fmtDistance, fmtProgress, fmtSigned, fmtSignedInt,
  mappingNotes, ratingProgressBlock, trustProgressBlock, weekProgressLine,
} from './progress-ui.js';
import { ratingsSection } from './ratings-ui.js';
import { coachSection } from './coach-ui.js';
import { askLine } from './week-ui.js';
import { resolveLoadout, traitsBlock } from './traits-ui.js';

const str = (x) => (typeof x === 'string' ? x : String(Object.getOwnPropertySymbols(x).map((s) => x[s])[0] ?? x));
const LABELS = { '3pShot': 'Three', JumpShot: 'Jumper', FtShot: 'Free throw', InsideScoring: 'Inside' };
const labelOf = (k) => LABELS[k] || k;
const FOCUSES = [{ id: 'shooting', name: 'Shooting', blurb: 'Work on your jumper.', ratings: ['3pShot', 'JumpShot', 'FtShot'] }];

// 1. Formatting rules
assert.equal(fmtSigned(0.3125), '+0.31');
assert.equal(fmtSigned(-0.09), '\u22120.09');
assert.equal(fmtSigned(-0.0001), '+0.00');
assert.equal(fmtSignedInt(-1), '\u22121');
assert.equal(fmtSignedInt(2), '+2');
assert.equal(fmtDistance(0.001), '<0.01');
assert.equal(fmtDistance(0.75), '0.75');
assert.equal(fmtProgress(0.996), '<1.00');
assert.equal(fmtProgress(-0.996), '>\u22121.00');
assert.equal(fmtProgress(-0.0001), '0.00');

// 2. Week summary: whole gain, closest uncapped, slider-only whole drop, changed focus forecast
const sampleTraining = {
  key: '2030-reg-1',
  focus: 'shooting',
  confirmed: true,
  rows: [
    {
      id: '3pShot', before: 58, after: 59, carry_in: 0.94, focus: 0.31, slider: 0, drift: 0,
      net: 0.31, whole: 1, accum: 0.25, to_up: 0.75, to_down: 1.25, floor: false,
      stored: 59, mapped: { tp: 59 },
    },
    {
      id: 'JumpShot', before: 54, after: 54, carry_in: 0.42, focus: 0.20, slider: 0.03, drift: -0.09,
      net: 0.14, whole: 0, accum: 0.56, to_up: 0.44, to_down: 1.56, floor: false,
      stored: 54, mapped: { fg: 54, oiq: 46 },
    },
  ],
};
const wWhole = str(weekProgressLine(sampleTraining, 'shooting', FOCUSES[0], null, labelOf));
assert.ok(wWhole.includes('Last practice · Three rose from 58 to 59.'));
assert.ok(wWhole.includes('href="#ratings"'));
assert.ok(!wWhole.includes('\u2014') && !wWhole.includes('pts'));

const wNoWhole = str(weekProgressLine({ ...sampleTraining, confirmed: false, rows: [sampleTraining.rows[1]] }, 'shooting', FOCUSES[0], null, labelOf));
assert.ok(wNoWhole.includes('Last practice · Jumper needs 0.44 more to reach 55.'));
assert.ok(wNoWhole.includes('Same focus as last week.'));

// Round 2 #5: slider-only whole change not hidden by fractional shooting gain
const wSliderDrop = str(weekProgressLine({
  key: '2030-reg-2',
  focus: 'shooting',
  confirmed: true,
  rows: [
    sampleTraining.rows[1],
    {
      id: 'InsideScoring', before: 26, after: 25, carry_in: -0.98, focus: 0, slider: 0, drift: -0.035,
      net: -0.035, whole: -1, accum: -0.015, to_up: 1.015, to_down: null, floor: false,
      stored: 25, mapped: { ins: 25 },
    },
  ],
}, 'shooting', FOCUSES[0], null, labelOf));
assert.ok(wSliderDrop.includes('Last practice · Inside dropped from 26 to 25.'));

const wForecast = str(weekProgressLine(sampleTraining, 'finishing', { id: 'finishing', name: 'Finishing' }, {
  ageKnown: true,
  items: [
    { key: '3pShot', label: 'Three', step: 0.32, capped: false },
    { key: 'JumpShot', label: 'Jumper', step: 0.32, capped: false },
    { key: 'FtShot', label: 'Free throw', step: 0.32, capped: false },
  ],
}, labelOf));
assert.ok(wForecast.includes('Next practice · About +0.32 each for Three, Jumper and Free throw.'));

// 3. Ratings plain-language lines & Round 2 copy polish
const jumperHtml = str(ratingProgressBlock(sampleTraining.rows[1]));
assert.ok(jumperHtml.includes('+0.14 · 0.44 to reach 55'));
assert.ok(!jumperHtml.includes('Jumper'), 'drop repeated rating name under row');
assert.ok(jumperHtml.includes('Practice +0.20 · Slider gains +0.03 · Slider losses \u22120.09'));
assert.ok(jumperHtml.includes('Progress toward 55 · 0.42 → 0.56'));
assert.ok(jumperHtml.includes('Also affects Offensive IQ (46)'));
for (const banned of ['pts', 'landed', 'carry', 'gap', 'drift', 'pr-grid', '\u2014']) {
  assert.ok(!jumperHtml.toLowerCase().includes(banned), `banned word ${banned} in ratings HTML`);
}

// Round 2 #3: after 58 -> 59, omit backward fractional arrow; expand to Practice +0.31 only
const threeHtml = str(ratingProgressBlock(sampleTraining.rows[0]));
assert.ok(threeHtml.includes('Rose to 59 · 0.25 toward 60'));
assert.ok(threeHtml.includes('Practice +0.31'));
assert.ok(!threeHtml.includes('→'), 'omit fractional arrow whenever whole changes');
assert.ok(!threeHtml.includes('Slider gains') && !threeHtml.includes('Slider losses'));

// Round 2 #3: practice gain to 59 then second reward to 60 -> "Practice raised it to 59. Now 60."
const secondRewardHtml = str(ratingProgressBlock({
  ...sampleTraining.rows[0], stored: 60, mapped: { tp: 60 },
}));
assert.ok(secondRewardHtml.includes('Practice raised it to 59. Now 60.'));
assert.ok(!secondRewardHtml.includes('→'));

// Round 2 #2: 26 -> 25 slider loss arrival (suppress impossible 24 target) and next blocked tick
const arr25Html = str(ratingProgressBlock({
  id: 'InsideScoring', before: 26, after: 25, carry_in: -0.98, focus: 0, slider: 0, drift: -0.035,
  net: -0.035, whole: -1, accum: -0.015, to_up: 1.015, to_down: null, floor: false, stored: 25, mapped: { ins: 25 },
}));
assert.ok(arr25Html.includes('Dropped to 25 · Sliders can&#39;t lower this below 25'));
assert.ok(!arr25Html.includes('to 24'), 'must not predict impossible 24 target');
assert.equal((arr25Html.match(/below 25/g) || []).length, 1, 'show floor message once');

const blk25Html = str(ratingProgressBlock({
  id: 'InsideScoring', before: 25, after: 25, carry_in: 0, focus: 0, slider: 0, drift: 0,
  net: 0, whole: 0, accum: 0, to_up: 1.0, to_down: null, floor: true, stored: 25, mapped: { ins: 25 },
}));
assert.ok(blk25Html.includes('Sliders can&#39;t lower this below 25'));
assert.ok(!blk25Html.includes('<details'), 'omit empty details when no new info on expansion');
assert.equal((blk25Html.match(/below 25/g) || []).length, 1);

// Positive training at 25 stays visible
const pos25Html = str(ratingProgressBlock({
  id: 'InsideScoring', before: 25, after: 25, carry_in: 0, focus: 0.20, slider: 0, drift: 0,
  net: 0.20, whole: 0, accum: 0.20, to_up: 0.80, to_down: null, floor: false, stored: 25, mapped: { ins: 25 },
}));
assert.ok(pos25Html.includes('+0.20 · 0.80 to reach 26'));

// Loss above floor: omit duplicate loss line on expansion
const lossHtml = str(ratingProgressBlock({
  id: 'InsideScoring', before: 54, after: 54, carry_in: -0.16, focus: 0, slider: 0, drift: -0.09,
  net: -0.09, whole: 0, accum: -0.25, to_up: 1.25, to_down: 0.75, floor: false, stored: 54, mapped: { ins: 54 },
}));
assert.equal((lossHtml.match(/0\.75 more lost would lower this rating to 53/g) || []).length, 1, 'omit duplicate loss line');

// Copy polish: Maxed at 125 · Games use 100 for direct map; Maxed at 125 alone for composite input
const maxedHtml = str(ratingProgressBlock({
  id: 'Stamina', before: 124, after: 124, carry_in: 0.10, focus: 0.04, slider: 0, drift: 0,
  net: 0.04, whole: 0, accum: 0.14, to_up: null, to_down: 1.14, floor: false, stored: 125, mapped: { endu: 100 },
}));
assert.ok(maxedHtml.includes('Maxed at 125 · Games use 100'));
assert.equal((maxedHtml.match(/125/g) || []).length, 1, 'show Maxed at 125 once');

const maxedCompHtml = str(ratingProgressBlock({
  id: 'DReb', before: 125, after: 125, carry_in: 0, focus: 0.04, slider: 0, drift: 0,
  net: 0.04, whole: 0, accum: 0.04, to_up: null, to_down: 1.04, floor: false, stored: 125, mapped: { reb: 97 },
}));
assert.ok(maxedCompHtml.includes('Maxed at 125') && !maxedCompHtml.includes('Games use 100'));
assert.ok(maxedCompHtml.includes('Also affects Rebounding (97)'));

const clipNotes = mappingNotes({ id: '3pShot', stored: 103, after: 103, mapped: { tp: 100 } });
assert.deepEqual(clipNotes, ['Rating 103 · Counts as 100 in games']);

// 4. Trust breakdown & stale coach ask in Week (Round 2 #4)
const sampleTrust = {
  key: '2030-reg-1',
  start: 60,
  rows: [
    { reason: 'ask', amount: 2, text: 'You practiced shooting.', after: 62 },
    { reason: 'drift', amount: -1, text: 'Pull toward 50.', after: 61 },
  ],
  end: 61,
  label: 'Proving it',
  team: 'NEW',
};
const trustHtml = str(trustProgressBlock(sampleTrust, 61));
assert.ok(trustHtml.includes('Last sim · <b class="num">60 → 61</b>'));
assert.ok(trustHtml.includes('<b>Practice</b> <b class="num up">+2</b> → <span class="num">62</span>'));
assert.ok(trustHtml.includes('Trust moves toward 50 · <b class="num down">\u22121</b> → <span class="num">61</span>'));
assert.ok(!trustHtml.includes('Drift'));

const emptyTrustHtml = str(trustProgressBlock({ key: 's2', start: 50, rows: [], end: 50, label: 'Proving it' }, 50));
assert.ok(emptyTrustHtml.includes('No change · 50'));
assert.equal((emptyTrustHtml.match(/Pull toward 50 · 0/g) || []).length, 1);

const stalePubCoach = { name: 'Coach Pruitt', trust: 48, label: 'Proving it', ask: { text: 'Old team ask', kind: 'game' }, last: { sim_id: '2030-reg-0', rows: [] } };
const alignedHtml = str(coachSection(stalePubCoach, null, { progressView: true, ownerTrust: sampleTrust, publicTeam: 'OLD' }));
assert.ok(alignedHtml.includes('>61</b> / 100') && !alignedHtml.includes('See what Coach Pruitt wants'));

// Round 2 #4: stale coach ask hidden in weekSection too
const weekCtx = {
  me: {
    player: { id: 'p1', ratings: { '3pShot': 59 }, sliders: {}, slider_ranges: {}, owner_progress: { training: sampleTraining, trust: sampleTrust } },
    next_sim: { id: 41, status: 'scheduled', scheduled_at: new Date(Date.now() + 3600e3).toISOString() },
    challenge_offers: [],
  },
  draft: { focus: 'shooting', challenge: null, sliders: {} },
  publicPlayer: { team: 'OLD', coach: stalePubCoach },
  data: { training: { focuses: FOCUSES }, sliders: { sliders: [] }, creator: { ratings: [{ id: '3pShot', label: 'Three' }] } },
  flags: { progress_view_v1: true },
};
const staleWeekHtml = str(askLine(weekCtx));
assert.equal(staleWeekHtml, '', 'stale coach ask must be hidden in Week');
const freshWeekHtml = str(askLine({
  ...weekCtx,
  publicPlayer: { team: 'NEW', coach: { ...stalePubCoach, last: { sim_id: '2030-reg-1', rows: [] } } },
}));
assert.ok(freshWeekHtml.includes('Old team ask'), 'fresh coach ask stays visible in Week');

// 5. Off-mode identity
const baseCtx = {
  me: {
    player: {
      id: 'p1',
      ratings: { '3pShot': 59, JumpShot: 54 },
      ratings_prev: { '3pShot': 58, JumpShot: 54 },
      owner_progress: { training: sampleTraining, trust: sampleTrust },
    },
    next_sim: { id: 41 },
  },
  data: { creator: { ratings: [{ id: '3pShot', label: 'Three' }, { id: 'JumpShot', label: 'Jumper' }] } },
};
assert.equal(str(ratingsSection({ ...baseCtx, flags: { progress_view_v1: false } })), str(ratingsSection(baseCtx)));
assert.equal(str(coachSection(stalePubCoach, null, { progressView: false, ownerTrust: sampleTrust })), str(coachSection(stalePubCoach, null)));

// 6. Trait loadout UI
const pubTraits = {
  slots: 2,
  level: 'prep',
  worn: ['sniper', 'bucket'],
  list: [
    { id: 'sniper', name: 'Sniper', does: 'Threes.', what: 'threes', noun: ['three', 'threes'], count: 70, season: 34, tier: 1, label: 'Bronze', worn: true, capped: false, pct: 10, left: 100, next_label: 'Silver' },
    { id: 'bucket', name: 'Bucket Getter', does: 'Points.', what: 'points', noun: ['point', 'points'], count: 650, season: 310, tier: 1, label: 'Bronze', worn: true, capped: false, pct: 10, left: 100, next_label: 'Silver' },
    { id: 'general', name: 'Floor General', does: 'Assists.', what: 'assists', noun: ['assist', 'assists'], count: 240, season: 115, tier: 1, label: 'Bronze', worn: false, capped: false, pct: 10, left: 100, next_label: 'Silver' },
  ],
};
assert.equal(str(traitsBlock(pubTraits, { loadoutOn: false })), str(traitsBlock(pubTraits)));
const ownerTraits = { earned: ['sniper', 'bucket', 'general'], auto: ['sniper', 'bucket', 'general'], slots: 2, worn: ['sniper', 'bucket'], last_pin: null, preview: null, preview_active: false, retired: true };
assert.deepEqual(resolveLoadout(ownerTraits, 'general').worn, ['general', 'sniper']);

console.log('progress-ui tests ok');
