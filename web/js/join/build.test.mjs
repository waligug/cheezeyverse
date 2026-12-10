import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { withLines, buildPlayer, computeRatings, RATING_KEYS, SLIDER_KEYS, formatHeight, buildPayload } from './build.js';

const load = (name) => JSON.parse(readFileSync(new URL(`../../../game/${name}`, import.meta.url), 'utf8'));
const lines = JSON.parse(readFileSync(new URL('../../../content/interview_lines.json', import.meta.url), 'utf8'));
const data = { creator: load('creator.json'), interview: withLines(load('interview.json'), lines), archetypes: load('archetypes.json') };
const { creator, interview, archetypes } = data;
let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };

ok(interview.questions.length === 16, 'sixteen questions');
ok(interview.questions.filter((q) => q.answers.some((a) => a.effects.growth)).length === 1, 'one growth question');
for (const q of interview.questions) {
  ok(q.answers.length === 4, `${q.id} has 4 answers`);
  for (const a of q.answers) {
    ok(a.replies.length >= 4, `${q.id}${a.id} has 4+ replies`);
    for (const k of Object.keys(a.effects.ratings || {})) ok(RATING_KEYS.includes(k), `${q.id}${a.id} rating ${k}`);
    for (const k of Object.keys(a.effects.sliders || {})) ok(SLIDER_KEYS.includes(k), `${q.id}${a.id} slider ${k}`);
    for (const k of Object.keys(a.effects.archetypes || {})) ok(archetypes.archetypes.some((x) => x.id === k), `${q.id}${a.id} archetype ${k}`);
  }
}
ok(archetypes.archetypes.length >= 10 && archetypes.archetypes.length <= 20, '10-20 archetypes');
for (const a of archetypes.archetypes) {
  ok(a.reports.length >= 3, `${a.id} has report variants`);
  ok(interview.reveal.by_archetype[a.id]?.length >= 1, `${a.id} has a Colby note`);
}
for (const p of creator.positions) ok(creator.baselines[p.id] && RATING_KEYS.every((k) => k in creator.baselines[p.id]), `${p.id} baseline complete`);

const text = ['creator.json', 'interview.json', 'archetypes.json'].map((f) => readFileSync(new URL(`../../../game/${f}`, import.meta.url), 'utf8')).join('\n');
ok(!/—|–/.test(text), 'no em or en dashes');
ok(!/journey|dive in|testament|elevate/i.test(text), 'no banned words');

let seed = 7;
const rand = () => ((seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff);
const pick = (list) => list[Math.floor(rand() * list.length)];
const seen = new Set();
let inBand = 0;
let total = 0;
for (let i = 0; i < 4000; i++) {
  const pos = pick(creator.positions);
  const profile = {
    first_name: 'Test', last_name: String(i), position: pos.id, build: pick(creator.builds).id,
    dream_in: creator.dream_height.min + Math.floor(rand() * (creator.dream_height.max - creator.dream_height.min + 1)),
    weight: rand() < 0.5 ? 0 : 100 + Math.floor(rand() * 240),
  };
  const answers = Object.fromEntries(interview.questions.map((q) => [q.id, pick(q.answers).id]));
  const built = buildPlayer(data, profile, answers);
  seen.add(built.archetype.id);
  const values = Object.values(built.ratings);
  ok(values.length === 16 && values.every((v) => Number.isInteger(v) && v >= 20 && v <= 60), 'ratings in 20..60');
  ok(Math.max(...values) <= 60, 'best skill capped');
  values.forEach((v) => { total++; if (v >= 25 && v <= 55) inBand++; });
  ok(SLIDER_KEYS.every((k) => Number.isInteger(built.sliders[k]) && built.sliders[k] >= -1 && built.sliders[k] <= 1), 'sliders start within one step');
  ok(built.report && built.note, 'report and note picked');
  const payload = buildPayload(profile, { number: 5 }, answers, built);
  ok(payload.archetype === built.archetype.id && payload.answers.q1 && payload.avatar.height_in === built.size.height_in && payload.height_target === built.size.dream_in && payload.height_target - payload.height_in >= 4, 'payload shape');
  ok(Number.isInteger(payload.weight) && payload.weight >= 120 && payload.weight <= 320, 'payload has a weight the db accepts');
}
ok(inBand / total > 0.85, `most ratings land in 25..55 (${(inBand / total).toFixed(3)})`);
for (const a of archetypes.archetypes) ok(seen.has(a.id), `archetype ${a.id} is reachable`);

const base = { position: 'SF', build: 'athletic' };
const short = computeRatings(creator, interview, { ...base, height_in: 71 }, {});
const tall = computeRatings(creator, interview, { ...base, height_in: 80 }, {});
ok(tall.Blocking > short.Blocking && tall.DReb > short.DReb, 'tall blocks and rebounds more');
ok(tall.Quickness < short.Quickness, 'tall is slower');
const lean = computeRatings(creator, interview, { ...base, height_in: 75, build: 'lean' }, {});
const strong = computeRatings(creator, interview, { ...base, height_in: 75, build: 'strong' }, {});
ok(lean.Quickness > strong.Quickness, 'lean is quicker');
ok(strong.Strength > lean.Strength && strong.PostDefense > lean.PostDefense, 'strong is stronger in the post');
ok(formatHeight(75) === `6'3"`, 'height format');

const shooter = Object.fromEntries(interview.questions.map((q) => [q.id, q.id === 'q2' ? 'a' : 'a']));
ok(buildPlayer(data, { first_name: 'A', last_name: 'B', position: 'SG', build: 'lean', height_in: 72 }, shooter).archetype.id === 'sniper', 'shooter answers make a sniper');

console.log(`build.test: ${checks} checks passed, ${seen.size} archetypes seen`);
