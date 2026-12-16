// Your Summer, the rules. Mirrors engine/cv/season/summer.py step for step: integer odds in basis points, every
// random number is a roll the database stored with a pick. engine/tests/fixtures/summer_parity.json keeps them equal.
export const VET_AGE = 30;
/** Replay rules revision, the same in engine/cv/season/summer.py and cv2_summer_build(). Raise it with the engine's. */
export const RULES = 2;
/** What this build's replay pays, the same in engine/cv/season/summer.py. content/summer_check.py computes it. */
export const REPLAY = '14523bdb25317e10';
/** The build a pick is made against: the database refuses picks from any other. */
export const buildKey = (content) => `${content?.version}.${RULES}.${content?.math}.${REPLAY}`;
export const BP = 10000;
const ENERGY_EDGE = 500;
const REPEAT_BUST = 1500;
const TIRED_SHIFT = 2500;
const REPEAT_HALF = ['points', 'fans'];
const FOCUS_FALLBACK = ['JumpShot', 'Handling'];
const BLANK_TWIST = { text: '', options: [{ label: '' }, { label: '' }] };
export const GRADES = ['great', 'fine', 'bust'];
export const GRADE_WORDS = { great: 'Great week', fine: 'Fine week', bust: 'Bust' };
const LEVELS = ['prep', 'college', 'pro'];
const RATING_MAX = 125;

export function bandOf(level, age) {
  if (level === 'pro') return Number(age) >= VET_AGE ? 'vet' : 'pro';
  return level || 'prep';
}

/** The run he started this season, with what the database froze at his first pick. Anything else is no run. */
export function frozen(run, season) {
  return run && typeof run === 'object' && run.season === season && Array.isArray(run.picks) ? run : {};
}

export function runLevel(run, season) {
  const level = frozen(run, season).level;
  return LEVELS.includes(level) ? level : null;
}

/** His focus id: the one frozen with the run once he started, else this week's or the last one. */
export function focusIdFor(run, season, weekFocus, lastFocus) {
  const f = frozen(run, season);
  if ('focus' in f) return typeof f.focus === 'string' ? f.focus : null;
  return weekFocus || lastFocus || null;
}

/** The ratings his focus was mapped to at his first pick (the database stores them), or null before that. */
export function frozenFocus(run, season) {
  const f = frozen(run, season).focus_ratings;
  return Array.isArray(f) && f.length && f.every((x) => typeof x === 'string') ? f : null;
}

/** The rules revision his run started under, when it is not this page's. */
export function otherRules(run, season) {
  const f = frozen(run, season);
  return f.picks?.length && f.rules !== RULES ? f.rules ?? 0 : null;
}

/** He started on the same version number but another build (other numbers or replay), or before runs stored one. */
export function otherBuild(content, run, season) {
  const f = frozen(run, season);
  return Boolean(f.picks?.length) && f.version === content?.version && (f.math !== content?.math || f.replay !== REPLAY);
}

/** The content version his run was priced with at his first pick, when the page has a different one loaded. */
export function pinnedVersion(content, run, season) {
  const v = frozen(run, season).version;
  return Number.isInteger(v) && v !== content?.version ? v : null;
}

/** The offseason sim his run started on, when that sim was replaced by another one. The run carries over as is. */
export function carriedFrom(run, season, simId) {
  const f = frozen(run, season);
  if (f.carried_from != null) return f.carried_from;
  return f.sim_id != null && simId != null && String(f.sim_id) !== String(simId) ? f.sim_id : null;
}

/** The age stored with his run at his first pick, or null. */
export const runAge = (run, season) => (Number.isInteger(frozen(run, season).age) ? frozen(run, season).age : null);

export function summerOpen(me) {
  return me?.player?.status === 'active' && me?.next_sim?.kind === 'offseason';
}

export function menuFor(content, band) {
  return content.activities.filter((a) => a.bands.includes(band));
}

export function finalesFor(content, band) {
  return content.finales?.[band] || [];
}

export function stepsFor(content, band) {
  return 1 + 2 * content.weeks + (finalesFor(content, band).length ? 1 : 0);
}

export function bp(x) {
  const n = Number(x) || 0;
  return n < 0 ? 0 - Math.floor(-n * BP + 0.5) : Math.floor(n * BP + 0.5);
}

export function oddsBp(act, crew, energy, repeat, edge = 0, away = false) {
  const tired = energy + act.energy < 0;
  if (away) return { great: 0, fine: 0, bust: BP, total: BP, tired };
  let [great, fine, bust] = act.odds.map(bp);
  const shift = bp(crew?.great?.[act.kind]);
  great += shift; fine -= shift;
  const risk = bp(crew?.bust?.[act.kind]);
  bust += risk; fine -= risk;
  if (act.kind === 'work') {
    const e = ENERGY_EDGE * (energy - 3);
    great += e; fine -= e;
  }
  const t = bp(edge);
  if (!tired) { great += t; fine -= t; }
  if (repeat) {
    const half = Math.floor(great / 2);
    fine += great - half - REPEAT_BUST;
    great = half;
    bust += REPEAT_BUST;
  }
  if (tired) {
    bust += great + TIRED_SHIFT - t;
    fine += t - TIRED_SHIFT;
    great = 0;
  }
  [great, fine, bust] = [great, fine, bust].map((x) => Math.max(0, x));
  return { great, fine, bust, total: great + fine + bust, tired };
}

export function percent(o) {
  return [o.great, o.fine, o.bust].map((x) => (o.total ? Math.floor((200 * x + o.total) / (2 * o.total)) : 0));
}

export function gradeOf(o, r) {
  const x = Math.floor(((r % BP) * o.total) / BP);
  return x < o.great ? 'great' : x < o.great + o.fine ? 'fine' : 'bust';
}

const num = (x, d) => (typeof x === 'number' && Number.isFinite(x) ? x : d);

function bandBp(rows, x, inclusive) {
  for (const [limit, value] of rows) if (inclusive ? x <= limit : x < limit) return value;
  return rows.length ? rows[rows.length - 1][1] : BP;
}

export function pointCost(growth, age, rating) {
  const scale = Math.floor((bandBp(growth.age, age, true) * bandBp(growth.rating, rating, false)) / BP);
  return scale > 0 ? Math.floor((BP * BP + scale - 1) / scale) : null;
}

/** Rating points go through his summer budget g. Returns [effects he really gets, points it could not pay]. */
export function grow(effects, g) {
  const ups = effects.ratings || {};
  if (!g?.growth || !Object.keys(ups).length) return [effects, {}];
  let used = g.used;
  const gained = { ...g.gained };
  const got = {};
  const capped = {};
  for (const name of Object.keys(ups).sort()) {
    const n = Math.trunc(ups[name]);
    for (let i = 0; i < Math.max(0, n); i++) {
      const now = num(g.base[name], 50) + (gained[name] || 0);
      const cost = pointCost(g.growth, g.age, now);
      if (now < RATING_MAX && cost && used + cost <= g.growth.budget) {
        used += cost;
        gained[name] = (gained[name] || 0) + 1;
        got[name] = (got[name] || 0) + 1;
      } else capped[name] = (capped[name] || 0) + 1;
    }
    if (n < 0) { gained[name] = (gained[name] || 0) + n; got[name] = n; }
  }
  if (g.live) Object.assign(g, { used, gained });
  const out = Object.fromEntries(Object.entries(effects).filter(([k]) => k !== 'ratings'));
  if (Object.keys(got).length) out.ratings = got;
  return [out, capped];
}

export function concrete(effects = {}, focus = FOCUS_FALLBACK) {
  const out = {};
  for (const [k, v] of Object.entries(effects || {})) {
    if (k === 'focus' || !v || (typeof v === 'object' && !Object.keys(v).length)) continue;
    out[k] = typeof v === 'object' ? { ...v } : v;
  }
  const names = focus?.length ? focus : FOCUS_FALLBACK;
  for (let n = 0; n < Math.trunc(effects?.focus || 0); n++) {
    const name = names[n % names.length];
    out.ratings = out.ratings || {};
    out.ratings[name] = (out.ratings[name] || 0) + 1;
  }
  return out;
}

export function addEffects(total, effects) {
  for (const [k, v] of Object.entries(effects || {})) {
    if (v && typeof v === 'object') {
      total[k] = total[k] || {};
      for (const [name, n] of Object.entries(v)) total[k][name] = (total[k][name] || 0) + n;
    } else total[k] = (total[k] || 0) + v;
  }
  return total;
}

export function filled(text, fill) {
  let out = text || '';
  for (const [k, v] of Object.entries(fill || {})) out = out.split('{' + k + '}').join(String(v));
  return out;
}

/** Only what costs him: an unearned week or crew never pays anything. */
export const hurts = (effects) => Object.fromEntries(Object.entries(effects || {}).filter(([, v]) => typeof v !== 'object' && v < 0));

/** A tired or away bust keeps only what hurts. A repeat week pays half the points and fans. */
export function weekEffects(effects, o, grade, repeat, away, focus) {
  let out = concrete(effects, focus);
  if (grade === 'bust' && (o.tired || away)) out = hurts(out);
  if (repeat) out = Object.fromEntries(Object.entries(out).map(([k, v]) => [k, REPEAT_HALF.includes(k) && v > 0 ? Math.floor(v / 2) : v]));
  return Object.fromEntries(Object.entries(out).filter(([, v]) => v));
}

const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x));
const lineAt = (lines, r) => (lines?.length ? Math.floor(r / BP) % lines.length : 0);
/** Entry r picks out of n, skipping the ones in used (seen this summer). Once all n are used the pool starts over,
 * never with the one just seen. used is changed. */
export function fresh(n, r, used) {
  if (n <= 1) return 0;
  if (used.length >= n) used.splice(0, used.length - 1);
  let i = r % n;
  while (used.includes(i)) i = (i + 1) % n;
  used.push(i);
  return i;
}
const roll = (p) => (Number.isInteger(p?.r) && p.r >= 0 ? p.r : 0);

function cleanPicks(run, season, steps) {
  if (!run || run.season !== season || !Array.isArray(run.picks)) return [];
  return run.picks.slice(0, steps).map((p) => ({ c: typeof p?.c === 'string' ? p.c : '', r: roll(p) }));
}

function crewPending(content, band) {
  return { kind: 'crew', week: 0, options: content.crews.map((c) => ({ id: c.id, name: c.names[band], blurb: c.blurbs[band],
    great: c.great || {}, bust: c.bust || {}, effects: c.effects || {} })) };
}

function markOf(rules, energy, away) {
  if (energy >= rules.fresh.energy && !away) return 'fresh';
  return energy <= rules.cooked.energy ? 'cooked' : null;
}

function endings(content, crew, band, weeks, energy, r, [every, some, crewMine], fill) {
  const rules = content.endings;
  const line = (lines) => (lines?.length ? filled(lines[Math.floor(r / 100) % lines.length], fill) : '');
  const end = [];
  if (!every) {
    const kind = some && rules.partial ? 'partial' : 'unplanned';
    end.push({ id: kind, text: line(rules[kind].lines), effects: {} });
  }
  const v = rules.variety;
  const played = weeks.filter((w) => !w.away);
  const kinds = new Set(played.map((w) => w.kind));
  if (played.length === content.weeks && new Set(played.map((w) => w.activity)).size === played.length && kinds.size >= v.kinds
    && (v.need == null || kinds.has(v.need))) end.push({ id: 'variety', text: line(v.lines), effects: { ...v.effects } });
  const mark = markOf(rules, energy, played.length < weeks.length);
  if (mark) end.push({ id: mark, text: line(rules[mark].lines), effects: { ...rules[mark].effects } });
  const showed = crewMine && played.length === weeks.length && weeks.length === content.weeks; // the crew pays only if he was there every week
  const paid = showed ? { ...(crew.effects || {}) } : hurts(crew.effects);
  if (Object.keys(paid).length) end.push({ id: 'crew', text: line(crew.lines?.[band]), effects: paid });
  return end;
}

function endsAfter(content, weeks, energy) {
  const rules = content.endings;
  const mark = markOf(rules, energy, weeks.some((w) => w.away));
  return mark ? [{ id: mark, effects: { ...rules[mark].effects } }] : [];
}

/** The summer after the stored picks. `picks` may carry `mine: false` (the engine's filled defaults).
 * growth = { ratings, age } runs rating points through the summer budget in content.growth. */
export function play(content, band, picks, { focus = FOCUS_FALLBACK, fill = {}, growth = null } = {}) {
  const steps = stepsFor(content, band);
  const crews = new Map(content.crews.map((c) => [c.id, c]));
  const acts = new Map(menuFor(content, band).map((a) => [a.id, a]));
  const top = content.energy.max;
  const st = { step: Math.min(picks.length, steps), done: false, planned: false, band, crew: null, crew_name: null,
    energy: content.energy.start, maxEnergy: top, weeks: [], pending: null, finale: null, end: [], totals: {} };
  if (!picks[0]) return { ...st, pending: crewPending(content, band) };
  const g = { growth: content.growth, base: { ...(growth?.ratings || {}) }, age: num(growth?.age, 0), used: 0, gained: {}, live: true };
  const peek = () => ({ ...g, live: false });
  const crew = crews.get(picks[0].c) || crews.get(content.default.crew);
  Object.assign(st, { crew: crew.id, crew_name: crew.names[band] });
  fill = { ...fill, crew: crew.names[band] };
  let last = null;
  const shown = {};
  for (let w = 0; w < content.weeks; w++) {
    const pa = picks[1 + 2 * w];
    const energy = st.energy;
    if (!pa) {
      st.pending = { kind: 'activity', week: w + 1, options: [...acts.values()].map((act) => {
        const o = oddsBp(act, crew, energy, act.id === last);
        const great = grow(weekEffects(act.grades.great.effects, { ...o, tired: false }, 'great', act.id === last, false, focus), peek())[0];
        return { id: act.id, act, name: filled(act.name, fill), kind: act.kind, energy: act.energy, repeat: act.id === last, tired: o.tired, odds: percent(o), great };
      }) };
      return st;
    }
    const act = acts.get(pa.c) || acts.get(content.default.weeks[band][w]);
    const twists = act.twists?.length ? act.twists : [BLANK_TWIST];
    const index = fresh(twists.length, pa.r, (shown[act.id] ||= [])); // no scene twice until he has seen them all
    const twist = twists[index];
    const repeat = act.id === last;
    const base = clamp(energy + act.energy, 0, top);
    const pt = picks[2 + 2 * w];
    if (!pt) {
      st.pending = { kind: 'twist', week: w + 1, activity: act.id, act, name: filled(act.name, fill), repeat, index,
        tired: energy + act.energy < 0, text: filled(twist.text, fill), options: twist.options.map((opt, i) => {
          const after = clamp(energy + act.energy + (opt.energy || 0), 0, top);
          return { pick: 'ab'[i], label: filled(opt.label, fill), energy: opt.energy || 0, edge: opt.edge || 0,
            effects: grow(concrete(opt.effects, focus), peek())[0], odds: percent(oddsBp(act, crew, energy, repeat, opt.edge)), after, gain: after - base };
        }) };
      return st;
    }
    const pick = pt.c === 'a' || pt.c === 'b' ? pt.c : 'b';
    const opt = twist.options[pick === 'a' ? 0 : 1] || {};
    const away = pt.mine === false;
    const o = oddsBp(act, crew, energy, repeat, opt.edge, away);
    const grade = gradeOf(o, pt.r);
    let lines = o.tired && grade === 'bust' && act.tired_lines?.length ? act.tired_lines : act.grades[grade].lines;
    if (away && content.away_lines?.length) lines = content.away_lines;
    const pool = away && content.away_lines?.length ? 'away' : act.id + (lines === act.tired_lines ? ':tired' : ':' + grade);
    const line = fresh(lines?.length || 0, Math.floor(pt.r / BP), (shown[pool] ||= []));
    let twistEffects = concrete(opt.effects, focus);
    if (away || (o.tired && grade === 'bust')) twistEffects = hurts(twistEffects); // a bonus he had to show up for
    const [effects, capped] = grow(addEffects(weekEffects(act.grades[grade].effects, o, grade, repeat, away, focus), twistEffects), g);
    st.energy = clamp(energy + act.energy + (opt.energy || 0), 0, top);
    const row = { week: w + 1, activity: act.id, name: filled(act.name, fill), kind: act.kind, grade, tired: o.tired, repeat, away,
      line_index: line, text: lines?.length ? filled(lines[line], fill) : '', effects, before: energy, energy: st.energy, odds: percent(o),
      twist: { index, text: filled(twist.text, fill), pick, label: filled(opt.label, fill), effects: twistEffects, energy: opt.energy || 0 } };
    if (Object.keys(capped).length) row.capped = capped;
    if (!away && (pa.c !== act.id || pt.c !== pick)) row.swapped = true;
    st.weeks.push(row);
    addEffects(st.totals, effects);
    last = act.id;
  }
  const finales = finalesFor(content, band);
  const fp = picks[1 + 2 * content.weeks];
  if (finales.length) {
    const index = picks[2 * content.weeks].r % finales.length;
    const fin = finales[index];
    if (!fp) {
      const energy = st.energy;
      st.pending = { kind: 'finale', week: content.weeks + 1, index, text: filled(fin.text, fill), options: fin.options.map((opt) => {
        const after = clamp(energy + (opt.energy || 0), 0, top);
        const [effects, capped] = grow(concrete(opt.effects, focus), peek());
        const out = { id: opt.id, label: filled(opt.label, fill), energy: opt.energy || 0, effects, after, gain: after - energy, ends: endsAfter(content, st.weeks, after) };
        if (Object.keys(capped).length) out.capped = capped;
        return out;
      }) };
      return st;
    }
    const mine = fp.mine !== false;
    let opt = mine && fin.options.find((x) => x.id === fp.c);
    const swapped = mine && !opt && fin.options.length > 0;
    if (swapped) opt = fin.options[0];
    if (opt) {
      const line = lineAt(opt.lines, fp.r);
      st.energy = clamp(st.energy + (opt.energy || 0), 0, top);
      const [effects, capped] = grow(concrete(opt.effects, focus), g);
      st.finale = { index, text: filled(fin.text, fill), pick: opt.id, label: filled(opt.label, fill), line_index: line,
        line: opt.lines?.length ? filled(opt.lines[line], fill) : '', effects, energy: opt.energy || 0 };
      if (Object.keys(capped).length) st.finale.capped = capped;
      if (swapped) st.finale.swapped = true;
      addEffects(st.totals, effects);
    }
  }
  const lastPick = picks[steps - 1];
  const mine = picks.slice(0, steps).map((p) => p && p.mine !== false);
  st.planned = mine.every(Boolean);
  st.end = endings(content, crew, band, st.weeks, st.energy, lastPick.r, [st.planned, mine.some(Boolean), mine[0]], fill);
  st.end.forEach((e) => addEffects(st.totals, e.effects));
  return { ...st, done: true, step: steps };
}

/** What the page shows: the state after his stored picks. player needs level, age (the engine's, for pro), ratings and
 * name (or first_name, last_name). A started run replays with the level and ratings frozen at his first pick. */
export function replay(content, player, run, { season, focusRatings, fill = {} } = {}) {
  const band = bandOf(runLevel(run, season) || player?.level, player?.age);
  const name = fill.name ?? player?.name ?? [player?.first_name, player?.last_name].filter(Boolean).join(' ');
  const picks = cleanPicks(run, season, stepsFor(content, band));
  const base = frozen(run, season).ratings;
  const growth = { ratings: base && typeof base === 'object' ? base : player?.ratings || {}, age: player?.age };
  return { season, ...play(content, band, picks, { focus: focusRatings, fill: { ...fill, name }, growth }) };
}

export function gainsText(effects = {}, label = (id) => id) {
  const out = [];
  const signed = (n) => (n > 0 ? '+' + n : String(n));
  if (effects.focus) out.push(`+${effects.focus} in what you train`);
  Object.entries(effects.ratings || {}).forEach(([k, v]) => out.push(`${label(k)} ${signed(v)}`));
  if (effects.points) out.push(`${signed(effects.points)} points`);
  if (effects.fans) out.push(`${signed(effects.fans)} fans`);
  if (effects.morale) out.push(`Mood ${signed(effects.morale)}`);
  if (effects.trust) out.push(`Coach's trust ${signed(effects.trust)}`);
  return out;
}

export function energyWord(change) {
  return change < 0 ? `Costs ${-change} energy` : change > 0 ? `Gives ${change} energy` : 'No energy cost';
}

export function crewText(crew, kinds = {}) {
  const out = [];
  Object.entries(crew.great || {}).forEach(([k, v]) => out.push(`${kinds[k] || k} weeks go great more often (+${Math.round(v * 100)}%)`));
  Object.entries(crew.bust || {}).forEach(([k, v]) => out.push(`${kinds[k] || k} weeks bust more often (+${Math.round(v * 100)}%)`));
  return out;
}

export function oddsWords(odds) {
  return `Great ${odds[0]}% · Fine ${odds[1]}% · Bust ${odds[2]}%`;
}

/** Display only. Whole percents that add to 100: floor each part, then the biggest remainders get the rest. */
export function shares(o) {
  if (!o?.total) return [0, 0, 0];
  const parts = [o.great, o.fine, o.bust];
  const out = parts.map((x) => Math.floor((100 * x) / o.total));
  const order = parts.map((x, i) => [(100 * x) % o.total, i]).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  const left = 100 - out.reduce((a, b) => a + b, 0);
  for (let k = 0; k < left; k++) out[order[k][1]]++;
  return out;
}

/** Display only: his summer rating budget after the weeks already played, so a preview can price the next one. */
export function budgetAfter(content, state, ratings = {}, age = 0) {
  const g = { growth: content.growth, base: { ...(ratings || {}) }, age: num(age, 0), used: 0, gained: {}, live: true };
  for (const w of state.weeks || []) grow(w.effects || {}, g);
  if (state.finale) grow(state.finale.effects || {}, g);
  return { ...g, live: false };
}

/** Display only: an activity option before the twist. Energy now and after, chances that add to 100, and what each
 * grade would really pay this week (tired, repeat and his summer limit applied). */
export function activityPreview(content, state, opt, { focus, ratings, age } = {}) {
  const crew = content.crews.find((c) => c.id === state.crew);
  const repeat = Boolean(opt.repeat);
  const o = oddsBp(opt.act, crew, state.energy, repeat);
  const g = budgetAfter(content, state, ratings, age);
  const pays = {};
  const capped = {};
  for (const grade of GRADES) {
    const [got, cap] = grow(weekEffects(opt.act.grades[grade].effects, o, grade, repeat, false, focus), g);
    pays[grade] = got;
    if (Object.keys(cap).length) capped[grade] = cap;
  }
  const after = clamp(state.energy + opt.act.energy, 0, state.maxEnergy);
  return { before: state.energy, after, gain: after - state.energy, tired: o.tired, repeat, chances: shares(o), pays, capped };
}

/** Display only: the chances a twist option gives, adding to 100. */
export function twistChances(content, state, opt) {
  const p = state.pending;
  const crew = content.crews.find((c) => c.id === state.crew);
  return shares(oddsBp(p.act, crew, state.energy, p.repeat, opt.edge));
}
