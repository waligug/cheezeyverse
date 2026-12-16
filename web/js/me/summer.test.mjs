import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { REPLAY, RULES, activityPreview, bandOf, bp, buildKey, carriedFrom, crewText, otherBuild, otherRules, pinnedVersion, runAge, shares, twistChances, focusIdFor, frozen, runLevel, energyWord, gainsText, gradeOf, menuFor, oddsBp, percent, play, replay, stepsFor, summerOpen } from './summer.js';

const fixture = JSON.parse(readFileSync(new URL('../../../engine/tests/fixtures/summer_parity.json', import.meta.url), 'utf8'));
const content = fixture.content;

function summary(st) {
  const out = JSON.parse(JSON.stringify(st));
  delete out.maxEnergy;
  if (out.pending) {
    delete out.pending.act;
    out.pending.options.forEach((o) => delete o.act);
  }
  return out;
}

// The engine wrote these. If the page and the sim ever disagree, this fails.
for (const c of fixture.cases) {
  const got = summary(replay(content, c.player, c.run, { season: c.season, focusRatings: c.focus, fill: c.fill }));
  assert.deepStrictEqual(got, c.expect, `parity: ${c.name}`);
}
assert.ok(fixture.cases.length >= 12);
for (const c of fixture.filled) {
  const got = summary(play(content, c.band, c.picks, { focus: c.focus, fill: c.fill }));
  assert.deepStrictEqual(got, c.expect, `parity: ${c.name}`);
}
assert.ok(fixture.filled.some((c) => c.expect.weeks.some((w) => w.away)));

assert.equal(bandOf('prep', 15), 'prep');
assert.equal(bandOf('pro', 29), 'pro');
assert.equal(bandOf('pro', 30), 'vet');
assert.ok(summerOpen({ player: { status: 'active' }, next_sim: { kind: 'offseason' } }));
assert.ok(!summerOpen({ player: { status: 'active' }, next_sim: { kind: 'playoff' } }));
assert.ok(!summerOpen({ player: { status: 'pending' }, next_sim: { kind: 'offseason' } }));
assert.deepEqual(menuFor(content, 'pro').map((a) => a.id), ['x_body', 'x_family', 'x_nothing']);
assert.equal(stepsFor(content, 'prep'), 10);
assert.equal(stepsFor(content, 'pro'), 9);

const act = (id) => content.activities.find((a) => a.id === id);
const crew = (id) => content.crews.find((c) => c.id === id);
const parts = (o) => [o.great, o.fine, o.bust];
assert.deepEqual(parts(oddsBp(act('p_travel'), crew('family'), 3, false)), [3000, 5000, 2000]);
assert.deepEqual(parts(oddsBp(act('p_travel'), crew('family'), 1, false)), [0, 3500, 6500]);
assert.deepEqual(parts(oddsBp(act('p_travel'), crew('family'), 3, true)), [1500, 5000, 3500]);
assert.deepEqual(parts(oddsBp(act('p_camp'), crew('jerkoffs'), 0, true, -0.1)), [0, 250, 9750]);
assert.deepEqual(parts(oddsBp(act('p_camp'), crew('jerkoffs'), 0, true, 0.15)), [0, 2750, 7250], 'tired: a good option moves bust to fine');
assert.deepEqual(parts(oddsBp(act('p_nothing'), crew('jerkoffs'), 3, false)), [6000, 2000, 2000]);
assert.equal(bp(-0.15), -1500);
assert.ok(Object.is(bp(0), 0) && Object.is(bp(-0.00001), 0));
assert.deepEqual(percent({ great: 1, fine: 2, bust: 5, total: 8 }), [13, 25, 63]);
assert.equal(gradeOf({ great: 3000, fine: 5000, bust: 2000, total: 10000 }, 7999), 'fine');
assert.equal(gradeOf({ great: 3000, fine: 5000, bust: 2000, total: 10000 }, 18000), 'bust');

const start = replay(content, { level: 'prep', age: 15, first_name: 'Gravy', last_name: 'Jones' }, null, { season: 2026 });
assert.equal(start.pending.kind, 'crew');
assert.equal(start.step, 0);
const twist = replay(content, { level: 'prep', age: 15, name: 'G' }, fixture.cases.find((c) => c.name === 'partial at twist').run, { season: 2026, fill: { city: 'Wheel City' } });
assert.equal(twist.pending.kind, 'twist');
assert.equal(twist.pending.options.length, 2);
assert.ok(twist.pending.options.every((o) => o.odds.length === 3 && typeof o.after === 'number'));
assert.ok(!twist.pending.text.includes('{'));

assert.deepEqual(gainsText({ focus: 2, fans: 30, trust: 1 }), ['+2 in what you train', '+30 fans', "Coach's trust +1"]);
assert.deepEqual(gainsText({ ratings: { Strength: 2 }, morale: -1, points: 4, trust: -1 }), ['Strength +2', '+4 points', 'Mood -1', "Coach's trust -1"]);
assert.equal(energyWord(-2), 'Costs 2 energy');
assert.equal(energyWord(1), 'Gives 1 energy');
assert.deepEqual(crewText(crew('grinders'), content.kinds), ['Work weeks go great more often (+15%)', 'Rest weeks bust more often (+15%)']);

const real = JSON.parse(readFileSync(new URL('../../../content/summer.json', import.meta.url), 'utf8'));
for (const band of ['prep', 'college', 'pro', 'vet']) {
  const st = replay(real, { level: band === 'vet' ? 'pro' : band, age: band === 'vet' ? 33 : 20, name: 'G' }, { season: 1, picks: [{ c: 'family', r: 3 }] }, { season: 1 });
  assert.equal(st.pending.kind, 'activity');
  assert.ok(st.pending.options.length >= 8);
}
// Finding 4: frozen inputs.
const fz = { season: 2026, picks: [], level: 'pro', focus: 'shooting' };
assert.equal(focusIdFor(fz, 2026, 'passing', 'handles'), 'shooting', 'the frozen focus wins');
assert.equal(focusIdFor({ ...fz, focus: null }, 2026, 'passing'), null, 'frozen as unknown stays unknown');
assert.equal(focusIdFor(null, 2026, 'passing', 'handles'), 'passing');
assert.equal(focusIdFor(fz, 2027, null, 'handles'), 'handles', 'last season\'s run froze nothing for this one');
assert.equal(runLevel(fz, 2026), 'pro');
assert.equal(runLevel({ ...fz, level: 'nba' }, 2026), null);
assert.deepEqual(frozen(fz, 2025), {});

// Display helpers: chances add to 100, previews match what play() pays.
assert.deepEqual(shares({ great: 1, fine: 2, bust: 5, total: 8 }), [13, 25, 62]);
assert.deepEqual(shares({ great: 3334, fine: 3333, bust: 3333, total: 10000 }), [34, 33, 33]);
assert.deepEqual(shares({ great: 0, fine: 0, bust: 0, total: 0 }), [0, 0, 0]);
for (let a = 0; a <= 10000; a += 37) {
  const o = { great: a, fine: Math.floor((10000 - a) / 3), bust: 10000 - a - Math.floor((10000 - a) / 3), total: 10000 };
  assert.equal(shares(o).reduce((x, y) => x + y, 0), 100);
  shares(o).forEach((v, i) => assert.ok(Math.abs(v - percent(o)[i]) <= 1));
}
for (const c of fixture.cases.filter((x) => x.run?.picks?.length >= 9)) {
  for (const cut of [3, 5, 7]) {
    const run = { ...c.run, picks: c.run.picks.slice(0, cut) };
    const st = replay(content, c.player, run, { season: c.season, focusRatings: c.focus, fill: c.fill });
    if (st.pending?.kind !== 'activity') continue;
    const ratings = frozen(run, c.season).ratings || c.player.ratings || {};
    for (const opt of st.pending.options) {
      const pv = activityPreview(content, st, opt, { focus: c.focus, ratings, age: c.player.age });
      assert.deepEqual(pv.pays.great, opt.great, `preview pays what play() pays: ${c.name} ${cut} ${opt.id}`);
      assert.equal(pv.chances.reduce((x, y) => x + y, 0), 100);
      assert.equal(pv.tired, opt.tired);
      if (opt.tired) assert.equal(pv.chances[0], 0, 'tired: no great week');
      if (opt.tired) assert.ok(Object.values(pv.pays.bust).every((v) => typeof v === 'number' && v < 0), 'tired bust pays nothing good');
      assert.equal(pv.after, Math.max(0, Math.min(st.maxEnergy, st.energy + opt.energy)));
    }
  }
}
const tw = replay(content, { level: 'prep', age: 15, name: 'G' }, fixture.cases.find((c) => c.name === 'partial at twist').run, { season: 2026 });
for (const o of tw.pending.options) {
  const ch = twistChances(content, tw, o);
  assert.equal(ch.reduce((x, y) => x + y, 0), 100);
  ch.forEach((v, i) => assert.ok(Math.abs(v - o.odds[i]) <= 1));
}

// Finding 8: what the run was priced with at its first pick.
const started = { season: 2026, picks: [{ c: 'fun', r: 1 }], version: 2, sim_id: 12, age: 30 };
assert.equal(pinnedVersion({ version: 2 }, started, 2026), null, 'same version, nothing to load');
assert.equal(pinnedVersion({ version: 3 }, started, 2026), 2, 'a newer page loads the version he started with');
assert.equal(pinnedVersion({ version: 3 }, started, 2027), null, 'last year is no run');
assert.equal(pinnedVersion({ version: 3 }, { ...started, version: '2' }, 2026), null);
assert.equal(carriedFrom(started, 2026, 12), null);
assert.equal(carriedFrom(started, 2026, 13), 12, 'a replaced sim is said out loud');
assert.equal(carriedFrom({ ...started, sim_id: undefined }, 2026, 13), null);
assert.equal(carriedFrom({ ...started, sim_id: 13, carried_from: 12 }, 2026, 13), 12, 'moved by the database at a later pick');
assert.equal(runAge(started, 2026), 30);
assert.equal(runAge({ ...started, age: null }, 2026), null);
// Finding 13: a tired bust keeps only what hurts from the twist, and the crew pays only a summer he showed up for.
const tired = fixture.cases.find((c) => c.name === 'tired weeks').expect.weeks.filter((w) => w.tired && w.grade === 'bust');
assert.ok(tired.length && tired.every((w) => Object.values(w.twist.effects).every((v) => typeof v === 'number' && v < 0)));
const gone = fixture.filled.find((c) => c.name === 'filled from week 2').expect;
assert.ok(!gone.end.some((e) => e.id === 'crew') && gone.crew === 'fun');

// review 5, finding 8: one version number, two builds. The run keeps the build it was priced with.
assert.equal(buildKey(real), `${real.version}.${RULES}.${real.math}.${REPLAY}`);
const begun = { season: 2026, picks: [{ c: 'fun', r: 1 }], version: real.version, rules: RULES, math: real.math, replay: REPLAY };
assert.equal(otherBuild(real, begun, 2026), false);
assert.equal(otherBuild({ ...real, math: 'other' }, begun, 2026), true, 'same version, other numbers');
assert.equal(otherBuild(real, { ...begun, replay: 'old' }, 2026), true, 'same version, other replay');
assert.equal(otherBuild(real, { ...begun, math: undefined }, 2026), true, 'started before runs stored a build');
assert.equal(otherBuild(real, { ...begun, picks: [] }, 2026), false, 'nothing started');
assert.equal(otherRules({ ...begun, rules: undefined }, 2026), 0, 'a missing revision counts as another one');
assert.equal(otherRules(begun, 2026), null);

console.log('summer tests ok');
