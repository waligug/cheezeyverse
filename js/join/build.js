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
  const { min, max } = creator.dream_height;
  return clamp(Math.round(heightIn || pos.dream), min, max);
}

export function startGap(creator, dream) {
  return creator.dream_height.gaps.find(([upTo]) => dream <= upTo)[1];
}

export function startHeight(creator, dream) {
  return dream - startGap(creator, dream);
}

export function weightRange(creator, heightIn) {
  const w = creator.weight;
  const mid = weightFor(heightIn, 'athletic');
  return [clamp(mid - w.below, w.min, w.max), clamp(mid + w.above, w.min, w.max)];
}

export function sizeOf(creator, profile) {
  const position = positionOf(creator, profile.position).id;
  const dream = clampHeight(creator, position, profile.dream_in || (profile.height_in ? profile.height_in + 5 : 0));
  const now = startHeight(creator, dream);
  const [lo, hi] = weightRange(creator, now);
  const weight = clamp(Math.round(profile.weight || weightFor(now, profile.build)), lo, hi);
  return { position, dream_in: dream, height_in: now, weight };
}

export function formatHeight(inches) {
  return `${Math.floor(inches / 12)}'${inches % 12}"`;
}

const BUILD_WEIGHT = { lean: -18, athletic: 0, strong: 28 };

export function weightFor(heightIn, build) {
  return clamp(Math.round(190 + ((heightIn || 74) - 74) * 6.5 + (BUILD_WEIGHT[build] ?? 0)), 120, 320);
}

export function withLines(interview, lines) {
  const questions = interview.questions.map((q) => ({
    ...q, answers: q.answers.map((a) => ({ ...a, replies: lines.replies[q.id]?.[a.id] || [] })),
  }));
  return { ...interview, questions, greetings: lines.greetings, next_lines: lines.next_lines, chapters: lines.chapters };
}

export function chosenAnswers(interview, answers) {
  return interview.questions
    .map((q) => q.answers.find((a) => a.id === answers?.[q.id]))
    .filter(Boolean);
}

export function rawRatings(creator, profile) {
  const { position, height_in: now, weight } = sizeOf(creator, profile);
  const pos = positionOf(creator, position);
  const out = { ...creator.baselines[pos.id] };
  const mid = (pos.min + pos.max) / 2;
  const inches = now - (mid - startGap(creator, mid));
  for (const [k, per] of Object.entries(creator.height_per_inch)) out[k] += per * inches;
  const b = creator.builds.find((x) => x.id === profile.build) || creator.builds[1];
  for (const [k, v] of Object.entries(b.ratings)) out[k] += v;
  const over = (weight - weightFor(now, b.id)) / 10;
  for (const [k, per] of Object.entries(creator.weight.per_10_over)) out[k] += per * over;
  return out;
}

export function addAnswerRatings(raw, interview, answers) {
  const out = { ...raw };
  const scale = interview.answer_scale ?? 1;
  for (const a of chosenAnswers(interview, answers)) {
    for (const [k, v] of Object.entries(a.effects.ratings || {})) out[k] = (out[k] || 0) + v * scale;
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

const reachCache = new WeakMap();
function archetypeReach(interview) {
  if (!reachCache.has(interview)) {
    const out = {};
    for (const q of interview.questions) {
      const best = {};
      for (const a of q.answers) for (const [k, v] of Object.entries(a.effects.archetypes || {})) best[k] = Math.max(best[k] || 0, v);
      for (const [k, v] of Object.entries(best)) out[k] = (out[k] || 0) + v;
    }
    reachCache.set(interview, out);
  }
  return reachCache.get(interview);
}

export function archetypeScores(archetypes, interview, profile, answers) {
  const scores = Object.fromEntries(archetypes.archetypes.map((a) => [a.id, 0]));
  const reach = archetypeReach(interview);
  for (const ans of chosenAnswers(interview, answers)) {
    for (const [k, v] of Object.entries(ans.effects.archetypes || {})) if (k in scores) scores[k] += v * Math.sqrt(16 / Math.max(8, reach[k] || 16));
  }
  for (const a of archetypes.archetypes) {
    scores[a.id] += a.fit?.positions?.[profile.position] || 0;
    scores[a.id] += a.fit?.builds?.[profile.build] || 0;
    scores[a.id] += sizeFit(a.fit?.size, profile.dream_in);
  }
  return scores;
}

function sizeFit(size, dream) {
  if (!size || !dream) return 0;
  const over = size === 'big' ? dream - 78 : 76 - dream;
  return over > 0 ? Math.min(4, over * 0.6) : Math.max(-4, over * 0.5);
}

export function rankArchetypes(archetypes, interview, profile, answers) {
  const scores = archetypeScores(archetypes, interview, profile, answers);
  return [...archetypes.archetypes].sort((a, b) => scores[b.id] - scores[a.id]).map((a) => ({ ...a, score: scores[a.id] }));
}

export function pickArchetype(archetypes, interview, profile, answers) {
  return rankArchetypes(archetypes, interview, profile, answers)[0];
}

export function pickBuild(archetypes, interview, profile, answers) {
  const [first, second] = rankArchetypes(archetypes, interview, profile, answers);
  const within = archetypes.hybrid?.within ?? 3;
  return { primary: first, secondary: second && first.score - second.score <= within ? second : null };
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
  const p = { ...profile, ...sizeOf(creator, profile) };
  const { position } = p;
  const ratings = computeRatings(creator, interview, p, answers);
  const sliders = computeSliders(interview, answers);
  const tendencies = computeTendencies(creator, position, ratings, sliders);
  const { primary: archetype, secondary } = pickBuild(archetypes, interview, p, answers);
  const growth = chosenAnswers(interview, answers).find((a) => a.effects.growth)?.effects.growth || 'unknown';
  const seed = seedFrom(`${p.first_name}|${p.last_name}|${Object.values(answers || {}).join('')}`);
  return {
    archetype,
    secondary,
    title: secondary ? `${archetype.name} ${archetypes.hybrid?.joiner || 'with a side of'} ${secondary.name}` : archetype.name,
    size: { dream_in: p.dream_in, height_in: p.height_in, weight: p.weight, growth },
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
    nationality: profile.nationality || 'US',
    hometown: (profile.nationality || 'US') === 'US' ? profile.hometown || null : null,
    jersey: avatar.number,
    position: profile.position,
    height_in: built.size.height_in,
    height_target: built.size.dream_in,
    growth: built.size.growth,
    weight: built.size.weight,
    build: profile.build,
    avatar: { ...avatar, height_in: built.size.height_in, build: profile.build },
    answers: { ...answers },
    archetype: built.archetype.id,
    archetype2: built.secondary?.id || null,
    ratings: { ...built.ratings, ...built.tendencies },
    sliders: { ...built.sliders },
  };
}
