export const RATING_KEYS = [
  'InsideScoring', 'JumpShot', 'FtShot', '3pShot', 'Handling', 'Passing', 'Quickness', 'PostDefense',
  'PerimeterDefense', 'Stealing', 'Blocking', 'OReb', 'DReb', 'Jumping', 'Strength', 'Stamina',
];
export const SLIDER_KEYS = ['threes', 'attack_rim', 'post_up', 'pass_first', 'crash_boards', 'gamble_defense', 'physical'];

export const START_SLIDER_RANGE = 1;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export function positionOf(creator, id) {
  return creator.positions.find((p) => p.id === id) || creator.positions[0];
}

export function clampHeight(creator, position, heightIn) {
  const pos = positionOf(creator, position);
  return clamp(Math.round(heightIn || pos.default), pos.min, pos.max);
}

export function formatHeight(inches) {
  return `${Math.floor(inches / 12)}'${inches % 12}"`;
}

const BUILD_WEIGHT = { lean: -18, athletic: 0, strong: 28 };

export function weightFor(heightIn, build) {
  return clamp(Math.round(190 + ((heightIn || 74) - 74) * 6.5 + (BUILD_WEIGHT[build] ?? 0)), 120, 320);
}

export function chosenAnswers(interview, answers) {
  return interview.questions
    .map((q) => q.answers.find((a) => a.id === answers?.[q.id]))
    .filter(Boolean);
}

export function rawRatings(creator, { position, height_in: heightIn, build }) {
  const pos = positionOf(creator, position);
  const out = { ...creator.baselines[pos.id] };
  const mid = (pos.min + pos.max) / 2;
  const inches = clampHeight(creator, pos.id, heightIn) - mid;
  for (const [k, per] of Object.entries(creator.height_per_inch)) out[k] += per * inches;
  const b = creator.builds.find((x) => x.id === build) || creator.builds[1];
  for (const [k, v] of Object.entries(b.ratings)) out[k] += v;
  return out;
}

export function addAnswerRatings(raw, interview, answers) {
  const out = { ...raw };
  for (const a of chosenAnswers(interview, answers)) {
    for (const [k, v] of Object.entries(a.effects.ratings || {})) out[k] = (out[k] || 0) + v;
  }
  return out;
}

export function capRating(v, caps) {
  const soft = v > caps.soft ? caps.soft + (v - caps.soft) * caps.soft_rate : v;
  return clamp(Math.round(soft), caps.min, caps.max);
}

export function computeRatings(creator, interview, profile, answers) {
  const raw = addAnswerRatings(rawRatings(creator, profile), interview, answers);
  return Object.fromEntries(RATING_KEYS.map((k) => [k, capRating(raw[k], creator.rating_caps)]));
}

export function computeSliders(interview, answers) {
  const out = Object.fromEntries(SLIDER_KEYS.map((k) => [k, 0]));
  for (const a of chosenAnswers(interview, answers)) {
    for (const [k, v] of Object.entries(a.effects.sliders || {})) if (k in out) out[k] += v;
  }
  for (const k of SLIDER_KEYS) out[k] = clamp(out[k], -START_SLIDER_RANGE, START_SLIDER_RANGE);
  return out;
}

export function computeTendencies(creator, position, ratings, sliders) {
  const out = {};
  for (const [id, t] of Object.entries(creator.tendencies)) {
    let v = t.base[position] ?? 30;
    for (const [k, per] of Object.entries(t.per_slider)) v += per * (sliders[k] || 0);
    for (const [k, per] of Object.entries(t.per_rating)) v += per * ((ratings[k] || 0) - t.pivot);
    out[id] = clamp(Math.round(v), t.min, t.max);
  }
  return out;
}

export function archetypeScores(archetypes, interview, profile, answers) {
  const scores = Object.fromEntries(archetypes.archetypes.map((a) => [a.id, 0]));
  for (const ans of chosenAnswers(interview, answers)) {
    for (const [k, v] of Object.entries(ans.effects.archetypes || {})) if (k in scores) scores[k] += v;
  }
  for (const a of archetypes.archetypes) {
    scores[a.id] += a.fit?.positions?.[profile.position] || 0;
    scores[a.id] += a.fit?.builds?.[profile.build] || 0;
  }
  return scores;
}

export function pickArchetype(archetypes, interview, profile, answers) {
  const scores = archetypeScores(archetypes, interview, profile, answers);
  let best = archetypes.archetypes[0];
  for (const a of archetypes.archetypes) if (scores[a.id] > scores[best.id]) best = a;
  return best;
}

export function seedFrom(text) {
  let h = 2166136261;
  for (const ch of String(text)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

export function pickVariant(list, seed) {
  return list[seed % list.length];
}

export function buildPlayer(data, profile, answers) {
  const { creator, interview, archetypes } = data;
  const position = positionOf(creator, profile.position).id;
  const p = { ...profile, position, height_in: clampHeight(creator, position, profile.height_in) };
  const ratings = computeRatings(creator, interview, p, answers);
  const sliders = computeSliders(interview, answers);
  const tendencies = computeTendencies(creator, position, ratings, sliders);
  const archetype = pickArchetype(archetypes, interview, p, answers);
  const seed = seedFrom(`${p.first_name}|${p.last_name}|${Object.values(answers || {}).join('')}`);
  return {
    archetype,
    report: pickVariant(archetype.reports, seed),
    note: pickVariant(interview.reveal.by_archetype[archetype.id] || [''], seed >>> 3),
    ratings,
    tendencies,
    sliders,
  };
}

export function buildPayload(profile, avatar, answers, built) {
  return {
    first_name: profile.first_name.trim(),
    last_name: profile.last_name.trim(),
    jersey: avatar.number,
    position: profile.position,
    height_in: profile.height_in,
    weight: weightFor(profile.height_in, profile.build),
    build: profile.build,
    avatar: { ...avatar, height_in: profile.height_in, build: profile.build },
    answers: { ...answers },
    archetype: built.archetype.id,
    ratings: { ...built.ratings, ...built.tendencies },
    sliders: { ...built.sliders },
  };
}
