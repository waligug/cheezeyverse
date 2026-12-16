import { html, mount } from '../lib/dom.js?v=f1078e2427';
import { mountSprite } from '../lib/avatar-slot.js?v=ab74a8b180';
import { iconUrl } from './ui.js?v=08f9c71f49';
import { nowFor, simState } from './due.js?v=6b138427d7';
import { RULES, activityPreview, buildKey, carriedFrom, filled, finalesFor, focusIdFor, frozen, frozenFocus, otherBuild, otherRules, gainsText, hurts, pinnedVersion, replay, runAge, runLevel, summerOpen, twistChances } from './summer.js?v=693356dbed';

const STEPS = 10;
const GRADE = { great: 'Great week', fine: 'Fine week', bust: 'Bust', tired: 'Too tired' };
const GRADE_ICON = { great: 'star', fine: 'ball', bust: 'sweat', tired: 'zzz' };
const KIND_ICON = { work: 'muscle', people: 'heart', life: 'headphones', nothing: 'zzz' };
const FAIL = 'That did not save. Check your connection and try again.';

export const gradeOf = (w) => (w.tired && w.grade === 'bust' ? 'tired' : w.grade);
export const toneOf = (text) => (/(^|\s)-\d/.test(text) ? 'bad' : 'good');

export function energyText(n) {
  if (!n) return 'No energy change';
  return n < 0 ? `-${-n} energy` : `+${n} energy`;
}

export function revealFor(picks, seen) {
  if (seen == null || seen >= picks) return null;
  if (picks === STEPS) return { kind: 'finale' };
  if (picks >= 3 && picks % 2 === 1) return { kind: 'week', index: (picks - 3) / 2 };
  return null;
}

export function stopsFor(state) {
  const at = state.step;
  const stop = (n, label, done, extra = {}) => ({ n, label, state: done ? 'done' : n === at || (n > 0 && n < 9 && at === n + 1) ? 'now' : 'todo', ...extra });
  const out = [stop(0, 'Crew', at > 0, { icon: 'team' })];
  for (let w = 0; w < 4; w++) {
    const week = state.weeks[w];
    const part = week ? 2 : at === 2 + w * 2 ? 1 : 0;
    out.push(stop(1 + w * 2, `Wk ${w + 1}`, Boolean(week), { part, ...(week ? { grade: gradeOf(week), icon: GRADE_ICON[gradeOf(week)] } : {}) }));
  }
  out.push(stop(9, 'Finale', state.done, { icon: 'flame' }));
  return out;
}

export function screenOf(state, ui, { locked = false } = {}) {
  if (ui.reveal) return 'reveal';
  if (state.done) return 'journal';
  if (locked) return 'locked';
  if (state.step === 0 && !ui.started) return 'start';
  return state.pending?.kind || 'journal';
}

export function friendly(err) {
  const msg = String(err?.message || '');
  if (!msg || /fetch|network|load failed|timeout|^\d{3}\b|jwt|sql|null value|violates/i.test(msg) || msg.length > 160) return FAIL;
  return msg;
}

function labeler(ctx) {
  const names = Object.fromEntries((ctx.data?.creator?.ratings || []).map((r) => [r.id, r.label]));
  return (id) => names[id] || id;
}

/** The age the engine published for his summer, or null. */
function publishedAge(me, pub) {
  const from = pub?.summer_band ? pub : me.player;  // only the demo puts these on its player
  return Number.isFinite(from?.summer_age) && ['prep', 'college', 'pro', 'vet'].includes(from?.summer_band) ? from.summer_age : null;
}

/** The player the engine will replay: his frozen level, and the age stored with his run at his first pick (before
 * that, the age the engine published with his band). Null when a pro's age is not known yet, so the page never shows
 * the wrong menu. Prep and college ages all share the first growth row (content_check makes sure), so 18 stands in. */
export function summerPlayer(me, pub) {
  const p = me.player;
  const level = runLevel(p.summer_run, me.next_sim?.season) || p.level;
  const age = runAge(p.summer_run, me.next_sim?.season) ?? publishedAge(me, pub);
  if (level === 'pro' && age == null) return null;
  return { ...p, level, age: age ?? 18 };
}

/** No more choices once the offseason sim is due, while a sim runs or while it has no start time: the rule the
 * database uses, on the database's clock. */
export function lockedOf(me, now = nowFor(me)) {
  return simState(me, { kind: 'offseason', needsTime: true }, now) !== 'open';
}

function fillOf(ctx) {
  const pub = ctx.publicPlayer || {};
  return { name: ctx.me.player.first_name, city: pub.hometown || 'your hometown', coach: pub.coach?.name || 'your coach' };
}

function focusOf(ctx) {
  const season = ctx.me.next_sim?.season;
  const id = focusIdFor(ctx.me.player.summer_run, season, ctx.me.week?.training_focus, ctx.me.player.last_focus);
  return (ctx.data?.training?.focuses || []).find((f) => f.id === id) || null;
}

/** The ratings his summer pays: the ones the database mapped at his first pick, else his focus now. */
const focusRatings = (ctx) => frozenFocus(ctx.me.player.summer_run, ctx.me.next_sim?.season) || focusOf(ctx)?.ratings;

function stateOf(ctx) {
  const season = ctx.me.next_sim?.season;
  const run = ctx.me.player.summer_run;
  return replay(ctx.summer, summerPlayer(ctx.me, ctx.publicPlayer), run, { season, focusRatings: focusRatings(ctx), fill: fillOf(ctx) });
}

/** What the selected activity would really do, priced the same way replay() prices his summer. */
function previewOf(ctx, state, opt) {
  const season = ctx.me.next_sim?.season;
  const player = summerPlayer(ctx.me, ctx.publicPlayer);
  const base = frozen(ctx.me.player.summer_run, season).ratings;
  const ratings = base && typeof base === 'object' ? base : player?.ratings || {};
  return activityPreview(ctx.summer, state, opt, { focus: focusRatings(ctx), ratings, age: player?.age });
}

export const keyOf = (o) => o.id ?? o.pick;
const pickedOf = (state, ui) => state.pending?.options.find((o) => keyOf(o) === ui.sel);

const seenKey = (ctx) => `cv_summer_seen:${ctx.me.player.id}:${ctx.me.next_sim?.season}`;
function readSeen(ctx) {
  try { const v = localStorage.getItem(seenKey(ctx)); return v == null ? null : Number(v); } catch { return null; }
}
function writeSeen(ctx, n) {
  try { localStorage.setItem(seenKey(ctx), String(n)); } catch { /* private mode */ }
}

const icon = (id, cls = 'su-ico') => html`<img class="${cls}" src="${iconUrl(id)}" alt="" width="20" height="20">`;

function pips(n, max, from = null) {
  const lo = from == null ? n : Math.min(n, from);
  const hi = from == null ? n : Math.max(n, from);
  const cells = Array.from({ length: max }, (_, i) => {
    const moved = i >= lo && i < hi;
    const cls = moved ? (n < from ? 'gone' : 'on new') : i < n ? 'on' : '';
    return html`<i class="${cls}" style="--d:${moved ? i - lo : 0}"></i>`;
  });
  return html`<span class="su-pips${n <= 1 ? ' low' : ''}" role="img" aria-label="${n} of ${max} energy">${cells}</span>`;
}

function costPips(n) {
  if (!n) return html`<span class="su-cost zero">Free</span>`;
  const cells = Array.from({ length: Math.abs(n) }, () => html`<i></i>`);
  return html`<span class="su-cost ${n < 0 ? 'neg' : 'pos'}" role="img" aria-label="${n < 0 ? `Costs ${-n} energy` : `Gives ${n} energy`}"><b>${n < 0 ? '-' : '+'}${Math.abs(n)}</b>${cells}</span>`;
}

function chips(effects, label, extra = []) {
  const list = [...extra, ...gainsText(effects, label).map((t) => ({ t: pointsWord(t), tone: toneOf(t) }))];
  if (!list.length) return '';
  return html`<ul class="su-chips">${list.map((c, i) => html`<li class="${c.tone}" style="--i:${i}">${c.t}</li>`)}</ul>`;
}

const pointsWord = (t) => t.replace(/ points$/, ' skill points');

function energyChip(n) {
  return n ? { t: energyText(n), tone: n < 0 ? 'bad energy' : 'good energy' } : null;
}

function track(state, ui) {
  const pop = ui.reveal?.kind === 'week' ? 1 + ui.reveal.index * 2 : ui.reveal?.kind === 'finale' ? 9 : -1;
  const stops = stopsFor(state);
  const done = stops.filter((s) => s.state === 'done').length;
  return html`<ol class="su-track" aria-label="Summer progress: ${done} of 6 done" style="--fill:${Math.min(done, 5) / 5}">
    ${stops.map((s) => html`<li class="su-stop ${s.state}${s.grade ? ' g-' + s.grade : ''}${s.n === pop ? ' pop' : ''}">
      <span class="su-dot">${s.state === 'done' ? icon(s.icon, 'su-dot-ico') : html`<b>${s.n === 0 ? '' : s.n === 9 ? '' : (s.n + 1) / 2}</b>`}</span>
      ${s.part != null ? html`<span class="su-parts" aria-hidden="true"><i class="${s.part >= 1 ? 'on' : s.state === 'now' ? 'at' : ''}"></i><i class="${s.part >= 2 ? 'on' : s.part === 1 ? 'at' : ''}"></i></span>` : ''}
      <small>${s.state === 'now' && s.part != null && s.part < 2 ? (s.part ? 'Twist' : 'Plan') : s.label}${s.grade ? html`<span class="sr-only">: ${GRADE[s.grade]}</span>` : ''}</small></li>`)}
  </ol>`;
}

/** Top row: where he is ([small, big]). Each week has two parts, the plan and the midweek twist. */
export function whereText(state, ui, screen) {
  if (screen === 'reveal') return ui.reveal.kind === 'finale' ? ['Your Summer', "Summer's over"] : [`Week ${ui.reveal.index + 1} of 4`, 'How it went'];
  const week = state.pending?.week;
  if (screen === 'activity') return [`Week ${week} of 4 · Part 1`, 'Plan the week'];
  if (screen === 'twist') return [`Week ${week} of 4 · Part 2`, 'Midweek twist'];
  if (screen === 'locked') return ['Your Summer', "Time's up"];
  return ['Your Summer', screen === 'crew' ? 'Pick your crew' : screen === 'finale' ? 'The last weekend' : 'Your Summer'];
}

const BACK = html`<svg class="su-back" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>`;

/** Real time left before the sim locks his summer, only in the last hour: "39 min left", then "4:59 left". */
export function leftText(at, now = Date.now()) {
  const ms = Date.parse(at || '') - now;
  if (!(ms > 0) || ms >= 3600e3) return '';
  if (ms >= 300e3) return `${Math.floor(ms / 60e3)} min left`;
  const sec = Math.ceil(ms / 1000);
  return `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')} left`;
}

/** Energy once this week's activity is paid, before the twist option. */
export const twistBase = (p) => (p?.options?.[0] ? p.options[0].after - p.options[0].gain : null);
/** His energy right now: at a midweek twist the week's activity is already paid. The card and the top bar agree. */
export const energyNow = (state, screen) => (screen === 'twist' ? twistBase(state.pending) ?? state.energy : state.energy);

function topBar(state, ui, screen, ctx) {
  const reveal = ui.reveal?.kind === 'week' ? state.weeks[ui.reveal.index] : null;
  const now = energyNow(state, screen);
  const shown = reveal ? reveal.energy : now;
  const from = reveal ? reveal.before : now !== state.energy ? state.energy : null;
  const left = screen === 'locked' ? '' : leftText(ctx.me.next_sim?.scheduled_at, nowFor(ctx.me));
  const [a, b] = whereText(state, ui, screen);
  return html`<div class="su-topbar">
    <button type="button" class="su-leave" data-su-leave aria-label="Leave the game. Your picks are saved.">${BACK}<span>Leave</span></button>
    <p class="su-where"><small><span data-su-kick ${left ? 'hidden' : ''}>${a}</span><span class="su-left" data-su-left ${left ? '' : 'hidden'}>${left}</span></small><b>${b}</b></p>
    <span class="su-energy">${icon('bolt')}${pips(shown, state.maxEnergy, from)}<b class="num" aria-hidden="true">${shown}/${state.maxEnergy}</b></span>
  </div>`;
}

function hud(state, ui) {
  return html`<div class="su-hud">${track(state, ui)}</div>`;
}

function startScreen() {
  return html`<div class="su-start">
    <p class="su-lead">Four weeks off. Ten choices. Make them count.</p>
    <ul class="su-how">
      <li>${icon('team', 'su-how-ico')}<span><b>Pick a crew</b>Who you run with changes how your weeks go.</span></li>
      <li>${icon('bolt', 'su-how-ico')}<span><b>Spend energy</b>Work makes you better and wears you out. Rest fills you back up.</span></li>
      <li>${icon('flame', 'su-how-ico')}<span><b>Handle the twist</b>Something always comes up midweek. Your call.</span></li>
    </ul>
    <button type="button" class="btn go su-big" data-su-start>Start my summer</button>
    <p class="su-fine">Skip it and your family plans the whole thing. Weeks you skip go bust.</p>
  </div>`;
}

function ask(kicker, title) {
  return html`<div class="su-q"><p class="su-kick">${kicker}</p><h3 class="su-ask" tabindex="-1">${title}</h3></div>`;
}

function crewLean(crew, kinds) {
  const row = (k, up) => html`<li class="${up ? 'good' : 'bad'}">${icon(KIND_ICON[k] || 'star')}${kinds[k] || k} weeks <span aria-hidden="true">${up ? '▲' : '▼'}</span><span class="sr-only">${up ? 'go better' : 'go worse'}</span></li>`;
  return html`<ul class="su-lean">${Object.keys(crew.great || {}).map((k) => row(k, true))}${Object.keys(crew.bust || {}).map((k) => row(k, false))}</ul>`;
}

function optButton(id, sel, cls, body, label) {
  return html`<button type="button" class="su-card ${cls}${sel === id ? ' sel' : ''}" data-su-opt="${id}" aria-pressed="${sel === id ? 'true' : 'false'}" ${label ? html`aria-label="${label}"` : ''}>${body}</button>`;
}

function crewScreen(state, ui, ctx) {
  const kinds = ctx.summer.kinds;
  return html`${ask('Before week 1', 'Who do you run with this summer?')}
    <div class="su-opts grid-4">${state.pending.options.map((c) => optButton(c.id, ui.sel, 'su-crew', html`
      <span class="su-check" aria-hidden="true"></span>
      <b class="su-name">${c.name}</b><span class="su-blurb">${c.blurb}</span>${crewLean(c, kinds)}${crewBonus(c)}`))}</div>`;
}

/** A crew's end bonus is only paid for a summer he showed up for. What it costs lands either way. */
function crewBonus(c) {
  const good = Object.keys(c.effects || {}).length > Object.keys(hurts(c.effects)).length;
  return good ? html`<span class="su-cond">Bonus only if you play all four weeks</span>` : '';
}

const TIRED_WORDS = 'Out of energy: no great week, and a bust pays nothing good, midweek bonus included.';
const REPEAT_WORDS = 'Same as last week: worse odds, and half the skill points and fans.';

function penalties(o) {
  return html`${o.tired ? html`<span class="su-flag bad">${TIRED_WORDS}</span>` : ''}${o.repeat ? html`<span class="su-flag warn">${REPEAT_WORDS}</span>` : ''}`;
}

function outcome(grade, pct, effects, label, half = false) {
  return html`<span class="su-out g-${grade}"><small>${STAMP[grade]} ${pct}%${half ? html` <span class="su-half">· half pay</span>` : ''}</small>${chips(effects, label) || html`<span class="su-none">Nothing</span>`}</span>`;
}

function trainLine(ctx) {
  const f = focusOf(ctx);
  const names = (focusRatings(ctx) || ['JumpShot', 'Handling']).map(labeler(ctx));
  return html`<p class="su-train">Ratings come from your training focus${f ? html`, <b>${f.name}</b>` : ''}: ${names.join(', ')}.</p>`;
}

function activityScreen(state, ui, ctx) {
  const p = state.pending;
  const label = labeler(ctx);
  const kinds = ctx.summer.kinds;
  const fill = { ...fillOf(ctx), crew: state.crew_name };
  return html`${ask(`Week ${p.week} of 4 · with ${state.crew_name}`, 'What do you do this week?')}
    ${trainLine(ctx)}
    <div class="su-opts grid-3 su-acts">${p.options.map((a) => {
      const sel = ui.sel === a.id;
      const pv = sel ? previewOf(ctx, state, a) : null;
      const tag = a.tired ? html`<span class="su-mini bad">No energy</span>` : a.repeat ? html`<span class="su-mini warn">Repeat</span>` : '';
      return optButton(a.id, ui.sel, `su-act k-${a.kind}${a.tired ? ' warn-bad' : a.repeat ? ' warn' : ''}`, html`
      <span class="su-arow">${icon(KIND_ICON[a.kind] || 'star')}<b class="su-name">${a.name}</b>${costPips(a.energy)}<span class="su-check" aria-hidden="true"></span></span>
      <span class="su-aline"><span class="su-tag">${kinds[a.kind] || a.kind}</span>${tag}<span class="su-blurb${sel ? '' : ' one'}">${filled(a.act?.blurb, fill)}</span></span>
      ${pv ? html`<span class="su-more">${penalties(pv)}${chance(pv.chances, '', false)}
        <span class="su-outs">${pv.tired ? '' : outcome('great', pv.chances[0], pv.pays.great, label, pv.repeat)}${outcome('fine', pv.chances[1], pv.pays.fine, label)}${outcome('bust', pv.chances[2], pv.pays.bust, label)}</span>
        ${cappedNote(pv, ctx)}</span>` : ''}`);
    })}</div>`;
}

const orList = (names) => (names.length > 1 ? `${names.slice(0, -1).join(', ')} or ${names.at(-1)}` : names[0]);

/** Which outcomes would run into his summer rating limit (only ones that can happen). */
function cappedNote(pv, ctx) {
  const label = labeler(ctx);
  const rows = ['great', 'fine', 'bust'].map((g, i) => [g, pv.chances[i] ? Object.keys(pv.capped[g] || {}).map(label) : []]).filter(([, n]) => n.length);
  if (!rows.length) return '';
  return html`<span class="su-flag warn">Summer limit: ${rows.map(([g, n]) => `a ${GRADE[g].toLowerCase()} would not add ${orList(n)}`).join(', and ')}.</span>`;
}

function chance(odds, title = '', key = true) {
  const [g, f, b] = odds;
  return html`<span class="su-chance" role="img" aria-label="${title ? title + '. ' : ''}Chances: great ${g} percent, fine ${f} percent, bust ${b} percent">${title ? html`<small aria-hidden="true">${title}</small>` : ''}
    <span class="su-odds"><i class="g" style="flex-grow:${g}"></i><i class="f" style="flex-grow:${f}"></i><i class="b" style="flex-grow:${b}"></i></span>
    ${key ? html`<span class="su-odds-key" aria-hidden="true"><span class="g">Great ${g}%</span><span class="f">Fine ${f}%</span><span class="b">Bust ${b}%</span></span>` : ''}</span>`;
}

/** What the week's activity did to his tank, said once, so the top row, the options and the action bar agree. */
export function emptyText(p, start) {
  const base = twistBase(p);
  if (base == null || base > 0 || !p.act?.energy) return '';
  const used = start === 0 ? 'You started this week empty.' : `${p.name} uses your last energy.`;
  return p.tired ? `${used} No great week now, and if it busts your pick here pays nothing good.` : used;
}

/** A tired week cannot be great, and a tired bust pays nothing good: the good part of a twist needs a fine week. */
function twistChips(o, p, label) {
  const list = [energyChip(o.gain), ...gainsText(o.effects, label).map((t) => {
    const good = toneOf(t) === 'good';
    return { t: pointsWord(t) + (good && p.tired ? ' if Fine' : ''), tone: good && p.tired ? 'good maybe' : toneOf(t) };
  })].filter(Boolean);
  return list.length ? html`<ul class="su-chips">${list.map((c, i) => html`<li class="${c.tone}" style="--i:${i}">${c.t}</li>`)}</ul>` : '';
}

function twistScreen(state, ui, ctx) {
  const p = state.pending;
  const label = labeler(ctx);
  const empty = emptyText(p, state.energy);
  return html`<div class="su-scene">
      <p class="su-kick">Week ${p.week} · ${p.name} · Midweek</p>
      <p class="su-story">${p.text}</p>
      ${empty ? html`<p class="su-warn${p.tired ? ' bad' : ''}">${empty}</p>` : ''}</div>
    ${ask('Your call', 'What do you do?')}
    <div class="su-opts grid-2">${p.options.map((o) => optButton(o.pick, ui.sel, 'su-twist', html`
      <span class="su-twist-top"><span class="su-letter" aria-hidden="true">${o.pick.toUpperCase()}</span><b class="su-name">${o.label}</b></span>
      ${twistChips(o, p, label)}${wasted(o, state.maxEnergy)}
      ${chance(twistChances(ctx.summer, state, o))}`))}</div>`;
}

function finaleScreen(state, ui, ctx) {
  const p = state.pending;
  const label = labeler(ctx);
  return html`<div class="su-scene finale"><p class="su-kick">The last weekend</p><p class="su-story">${p.text}</p></div>
    ${ask('One more choice', 'How do you spend it?')}
    <div class="su-opts grid-3">${p.options.map((o) => optButton(o.id, ui.sel, 'su-fin', html`
      <span class="su-check" aria-hidden="true"></span>
      <b class="su-name">${o.label}</b>
      ${chips(o.effects, label, [energyChip(o.gain), ...endChips(o.ends, ctx)].filter(Boolean)) || html`<span class="su-blurb">Nothing big. Just a good time.</span>`}${wasted(o, state.maxEnergy)}`))}</div>`;
}

function endChips(ends = [], ctx) {
  return ends.map((e) => ({ t: `${END_WORDS[e.id] || e.id}: ${gainsText(e.effects, labeler(ctx)).join(', ')}`, tone: e.id === 'cooked' ? 'bad' : 'good' }));
}

/** Why an option's energy is not what it says: the tank stops at 0 and at full. The chip shows the real change. */
export function wastedText(o, max) {
  if (o.gain === o.energy) return '';
  if (o.after >= max) return o.energy > 0 ? 'Your tank is already full' : 'Costs nothing. Your tank stays full';
  return o.energy < 0 ? 'No energy left to lose' : 'Not enough to get you off empty';
}

function wasted(o, max) {
  const t = wastedText(o, max);
  return t ? html`<span class="su-flag warn">${t}</span>` : '';
}

function cappedLine(capped, ctx) {
  const names = Object.keys(capped || {}).map(labeler(ctx));
  return names.length ? html`<p class="su-chose">Your body hit its summer limit. No more ${names.join(' or ')} this summer.</p>` : '';
}

/** The good part of a crew's end bonus, which he only gets for playing every week. */
const goodOf = (effects = {}) => Object.fromEntries(Object.entries(effects).filter(([, v]) => typeof v === 'number' && v > 0));

/** A crew bonus he did not get: his crew pays it only for a summer he played every week of. */
export function lostBonus(j, ctx) {
  const crew = (ctx?.summer?.crews || []).find((c) => c.id === j.crew);
  const good = goodOf(crew?.effects);
  if (!Object.keys(good).length) return null;
  return (j.end || []).some((e) => e.id === 'crew' && Object.keys(goodOf(e.effects)).length) ? null : good;
}

/** Time ran out before he finished: what his picks saved and what the sim does with the rest. */
export function savedText(state, ctx, now = nowFor(ctx.me)) {
  const weeks = ctx.summer.weeks || 4;
  const saved = state.weeks.length;
  const timed = ['settling', 'expired'].includes(simState(ctx.me, { kind: 'offseason', needsTime: true }, now));
  const title = !timed ? 'Your summer is on hold.' : saved ? `${saved} ${saved === 1 ? 'week' : 'weeks'} saved.` : state.crew ? 'Your crew is saved.' : 'No summer plan.';
  const lines = [];
  if (!timed) lines.push(ctx.me.sim_running ? 'A sim is running. It opens again once it finishes.' : 'It opens again once the offseason sim has a start time.');
  else {
    const gone = weeks - saved;
    if (gone === weeks) lines.push(`${state.crew ? 'All four weeks go' : 'Your family plans it, and all four weeks go'} bust.`);
    else if (gone) lines.push(`The last ${gone === 1 ? 'week is a' : gone + ' weeks are a'} bust.`);
    const lost = state.crew && gone ? lostBonus({ crew: state.crew }, ctx) : null;
    if (lost) lines.push(`No crew bonus (${gainsText(lost, labeler(ctx)).map(pointsWord).join(', ')}).`);
    if (!gone && !state.finale && finalesFor(ctx.summer, state.band).length) lines.push('No last weekend. Your four weeks count.');
  }
  return { title, lines, saved, weeks, timed };
}

function lockedScreen(state, ctx, focused) {
  const t = savedText(state, ctx);
  const label = labeler(ctx);
  const slots = Array.from({ length: t.weeks }, (_, i) => state.weeks[i] || null);
  return html`<div class="su-saved">
    ${t.timed ? html`<p class="su-kick">Time's up. The sim has your summer.</p>` : ''}
    <h3 class="su-ask" tabindex="-1">${t.title}</h3>
    ${t.timed ? html`<ol class="su-pc-stamps su-saved-stamps" aria-label="The four weeks">${slots.map((w, i) => {
      const g = w ? gradeOf(w) : 'none';
      return html`<li class="g-${g}" style="--r:${TILT[i % 4]}deg"><small>Wk ${i + 1}</small>${icon(GRADE_ICON[w ? g : 'bust'], 'su-pc-ico')}<b>${w ? STAMP[g] : 'Bust'}</b>${w ? '' : html`<span class="sr-only">, not played</span>`}</li>`;
    })}</ol>` : ''}
    ${t.lines.length ? html`<p class="su-saved-lines">${t.lines.join(' ')}</p>` : ''}
    ${t.saved ? html`<div class="su-payoff"><p class="su-kick">What your weeks paid</p>${gainTiles(state.totals, label)}</div>` : ''}
    <p class="su-fine">${t.timed ? 'It all lands when the offseason sim runs.' : 'Your picks so far are saved.'}</p>
    ${focused ? html`<button type="button" class="btn go su-big" data-su-leave>Back to My Player</button>` : ''}
  </div>`;
}

function noBandScreen() {
  return html`<div class="su-start" role="alert"><p class="su-lead">Your summer is not ready yet.</p>
    <p>We could not load your player page, and a pro's summer depends on his age. Reload in a minute.</p>
    <button type="button" class="btn go su-big" data-su-reload>Reload</button></div>`;
}

function energyMove(before, after, max, word = 'Energy') {
  return html`<span class="su-p-energy"><small>${word}</small>${pips(after, max, before)}<b class="num">${before} → ${after}</b></span>`;
}

const END_WORDS = { fresh: 'You start the season fresh', cooked: 'You start the season cooked' };

/** Energy now and after the selected option, the one price the card does not show. Everything else is on the card. */
function price(state, ctx, opt) {
  const kind = state.pending.kind;
  if (kind === 'activity') {
    const pv = previewOf(ctx, state, opt);
    return energyMove(pv.before, pv.after, state.maxEnergy);
  }
  if (kind === 'twist') return energyMove(twistBase(state.pending), opt.after, state.maxEnergy, 'After the week');
  if (kind === 'finale') return energyMove(state.energy, opt.after, state.maxEnergy, 'For the season');
  return '';
}

/** Docks only once he has picked, so nothing covers the choices while he compares them. */
function lockBar(state, ui, ctx) {
  const opt = pickedOf(state, ui);
  if (!opt) return '';
  const word = state.pending.kind === 'crew' ? 'Run with them' : state.pending.kind === 'activity' ? 'Do it' : 'Go with it';
  return html`<div class="su-lock ready">
    ${ui.error ? html`<p class="su-warn bad" role="alert">${ui.error}</p>` : ''}
    <div class="su-lock-row">${price(state, ctx, opt)}
      <span class="su-picked"><small>Your pick</small><b>${opt.name || opt.label}</b></span>
      <button type="button" class="btn go" data-su-lock ${ui.busy ? 'disabled' : ''}>${ui.busy ? 'Saving...' : word}</button>
    </div></div>`;
}

function weekReveal(w, ctx) {
  const g = gradeOf(w);
  const label = labeler(ctx);
  const last = w.week === 4;
  return html`<div class="su-reveal g-${g}">
    <p class="su-kick">Week ${w.week} · ${w.name}</p>
    <div class="su-stamp" aria-hidden="true">${icon(GRADE_ICON[g], 'su-stamp-ico')}<span>${GRADE[g]}</span></div>
    <p class="su-line">${w.text}</p>
    ${w.twist?.label ? html`<p class="su-chose">You picked <b>${w.twist.label}</b></p>` : ''}
    ${chips(w.effects, label, [energyChip(w.energy - (w.before ?? w.energy))].filter(Boolean)) || (w.capped ? '' : html`<p class="su-chose">Nothing to show for it. That happens.</p>`)}
    ${cappedLine(w.capped, ctx)}
    <button type="button" class="btn go su-big" data-su-next>${lockedOf(ctx.me) ? 'See what you saved' : last ? 'On to the last weekend' : `On to week ${w.week + 1}`}</button>
  </div>`;
}

function finaleReveal(state, ctx) {
  const f = state.finale;
  const label = labeler(ctx);
  return html`<div class="su-reveal g-finale">
    <p class="su-kick">The last weekend · ${f.label}</p>
    <div class="su-stamp" aria-hidden="true">${icon('trophy', 'su-stamp-ico')}<span>That's a wrap</span></div>
    ${f.swapped ? html`<p class="su-chose">That pick was not on the list anymore, so you got <b>${f.label}</b>.</p>` : ''}
    <p class="su-line">${f.line}</p>
    ${chips(f.effects, label, [energyChip(state.energy - (state.weeks.at(-1)?.energy ?? state.energy))].filter(Boolean))}
    ${cappedLine(f.capped, ctx)}
    ${(state.end || []).length ? html`<ul class="su-ends">${state.end.map((e) => html`<li class="e-${e.id}">
      <b>${endTitle(e, state)}</b>${endWhy(e, ctx) ? html`<small>${endWhy(e, ctx)}</small>` : ''}<p>${e.text}</p>${chips(e.effects, label)}</li>`)}</ul>` : ''}
    <div class="su-payoff"><p class="su-kick">Your whole summer</p>${gainTiles(state.totals, label)}</div>
    <button type="button" class="btn go su-big" data-su-next>See my summer postcard</button>
  </div>`;
}

const END_TITLE = { fresh: 'Fresh for the season', cooked: 'Cooked for the season', variety: 'A full summer', unplanned: 'Nobody planned it', partial: 'Only part planned' };

function endTitle(e, j) {
  return e.id === 'crew' ? j.crew_name || 'Your crew' : END_TITLE[e.id] || e.id;
}

/** Why an ending happened, in plain words from the content rules. */
export function endWhy(e, ctx) {
  const rules = ctx?.summer?.endings || {};
  if (e.id === 'fresh') return `You ended the summer with ${rules.fresh?.energy ?? 4} or more energy, so you start the season rested.`;
  if (e.id === 'cooked') return rules.cooked?.energy ? `You ended the summer with ${rules.cooked.energy} energy or less, so you start the season worn down.` : 'You ended the summer with no energy left, so you start the season worn down.';
  if (e.id === 'variety') return `Four different weeks${rules.variety?.need ? `, ${(ctx.summer?.kinds?.[rules.variety.need] || rules.variety.need).toLowerCase()} included` : ''}.`;
  if (e.id === 'unplanned' || e.id === 'partial') return 'Weeks you did not pick went to your family. Those weeks went bust.';
  if (e.id === 'lost') return 'Your crew pays this only for a summer you play all four weeks.';
  return '';
}

/** Net gains as big tiles: the number first, then what it is. */
function gainTiles(t = {}, label) {
  const signed = (n) => (n > 0 ? '+' + n : String(n));
  const rows = [...Object.entries(t.ratings || {}).map(([k, v]) => [label(k), v]),
    ['Skill points', t.points], ['Fans', t.fans], ['Mood', t.morale], ["Coach's trust", t.trust]].filter(([, v]) => v);
  if (!rows.length) return html`<p class="su-none">Nothing changed. A quiet summer.</p>`;
  return html`<dl class="su-tiles">${rows.map(([k, v], i) => html`<div class="${v < 0 ? 'bad' : 'good'}" style="--i:${i}"><dd class="num">${signed(v)}</dd><dt>${k}</dt></div>`)}</dl>`;
}

function liveText(state, ui, ctx) {
  const label = labeler(ctx);
  if (ui.reveal?.kind === 'week') {
    const w = state.weeks[ui.reveal.index];
    return `Week ${w.week}: ${GRADE[gradeOf(w)]}. ${w.text} ${gainsText(w.effects, label).join(', ')}`;
  }
  if (ui.reveal?.kind === 'finale') return `${state.finale.label}. ${state.finale.line}`;
  return '';
}

const TILT = [-5, 3, -2, 4];
const END_TAG = { fresh: 'Fresh', cooked: 'Cooked', variety: 'Full summer', unplanned: 'No plan', partial: 'Part planned' };
const STAMP = { great: 'Great', fine: 'Fine', bust: 'Bust', tired: 'Tired' };

/** The one line worth quoting: his best week, else his worst. */
export function memorable(j) {
  const weeks = (j.weeks || []).filter((w) => w.text && !w.away);
  const best = weeks.find((w) => w.grade === 'great');
  const worst = weeks.find((w) => gradeOf(w) === 'tired') || weeks.find((w) => w.grade === 'bust');
  if (best || worst) return { tag: best ? 'Best week' : 'Worst week', week: best || worst, text: (best || worst).text };
  if (j.finale?.line) return { tag: 'The last weekend', text: j.finale.line };
  return weeks[0] ? { tag: 'Week ' + weeks[0].week, week: weeks[0], text: weeks[0].text } : null;
}

function postcard(j, ctx, { who, kicker } = {}) {
  const label = labeler(ctx);
  const p = ctx.me.player;
  const name = who || [p.first_name, p.last_name].filter(Boolean).join(' ');
  const line = memorable(j);
  const lost = lostBonus(j, ctx);
  const tags = [...(j.end || []).filter((e) => END_TAG[e.id]).map((e) => html`<li class="e-${e.id}">${END_TAG[e.id]}</li>`),
    ...(lost ? [html`<li class="e-lost">No crew bonus</li>`] : [])];
  return html`<article class="su-post" aria-labelledby="su-post-name">
    <div class="su-pc-who">
      <span class="su-pc-class">${kicker || 'Summer'} ${j.season || ''}</span>
      <div class="su-pc-stage"><span class="su-pc-av" data-su-sprite></span></div>
      <h3 id="su-post-name">${name}</h3>
      ${j.crew_name ? html`<p class="su-pc-crew">Ran with <b>${j.crew_name}</b></p>` : ''}
      ${tags.length ? html`<ul class="su-pc-ends" aria-label="How it ended">${tags}</ul>` : ''}
    </div>
    <div class="su-pc-what">
      <ol class="su-pc-stamps" aria-label="The four weeks">${(j.weeks || []).map((w, i) => {
        const g = w.away ? 'bust' : gradeOf(w);
        return html`<li class="g-${g}" style="--r:${TILT[i % 4]}deg"><small>Wk ${w.week}</small>${icon(GRADE_ICON[g], 'su-pc-ico')}<b>${STAMP[g]}</b></li>`;
      })}</ol>
      ${line ? html`<blockquote class="su-pc-line"><small>${line.tag}${line.week ? ` · ${line.week.name}` : ''}</small><p>${line.text}</p></blockquote>` : ''}
      <div class="su-pc-gains"><small>Net gains</small>${gainTiles(j.totals || {}, label)}</div>
    </div>
    <p class="su-pc-brand" aria-hidden="true">Cheezeyverse</p>
  </article>`;
}

function diary(j, ctx) {
  const label = labeler(ctx);
  const weeks = (j.weeks || []).map((w) => {
    const g = gradeOf(w);
    return html`<li class="su-jw g-${g}">
      <span class="su-jbadge">${icon(GRADE_ICON[g], 'su-jbadge-ico')}<small>${GRADE[g]}</small></span>
      <div class="su-jtext"><b>Week ${w.week} · ${w.name}</b><p>${w.text}</p>
        ${w.away ? html`<small class="su-jtwist">You were not around, so your family picked this one.</small>` : w.twist?.label ? html`<small class="su-jtwist">Midweek: ${w.twist.label}</small>` : ''}
        ${chips(w.effects, label)}</div></li>`;
  });
  const fin = j.finale ? html`<li class="su-jw g-finale"><span class="su-jbadge">${icon('flame', 'su-jbadge-ico')}<small>Finale</small></span>
    <div class="su-jtext"><b>The last weekend · ${j.finale.label}</b><p>${j.finale.line}</p>${chips(j.finale.effects, label)}</div></li>` : '';
  const ends = (j.end || []).map((e) => html`<li class="su-jw g-end"><span class="su-jbadge">${icon('trophy', 'su-jbadge-ico')}<small>${END_TAG[e.id] || 'Crew'}</small></span>
    <div class="su-jtext"><b>${endTitle(e, j)}</b><p>${e.text}</p>${chips(e.effects, label)}</div></li>`);
  const lost = lostBonus(j, ctx);
  if (lost) ends.push(html`<li class="su-jw g-bust"><span class="su-jbadge">${icon('sweat', 'su-jbadge-ico')}<small>Lost</small></span>
    <div class="su-jtext"><b>No crew bonus</b><p>${endWhy({ id: 'lost' })} You missed out on this.</p>${chips(lost, label)}</div></li>`);
  return html`<details class="su-diary"><summary><span class="su-dsum"><b>Week by week</b><small>Every week, the last weekend and how it ended</small></span></summary>
    <ol class="su-jlist">${weeks}${fin}${ends}</ol></details>`;
}

export function journalCard(j, ctx, { who, foot, kicker } = {}) {
  return html`<div class="su-journal"><div class="su-pc-wrap">${postcard(j, ctx, { who, kicker })}
    <button type="button" class="su-pc-big" data-su-big aria-label="Show the postcard full screen">${ZOOM}<span>Full screen</span></button></div>
    ${foot ? html`<p class="su-fine">${foot}</p>` : ''}${diary(j, ctx)}</div>`;
}

const ZOOM = html`<svg class="su-back" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>`;

/** The postcard alone on the screen, without the page bars, so a screenshot is just the card. */
function bigPostcard(root, ctx) {
  const card = root.querySelector('.su-post');
  if (!card) return;
  const dlg = document.createElement('dialog');
  dlg.className = 'su-pc-full';
  dlg.setAttribute('aria-label', 'Your summer postcard');
  const copy = card.cloneNode(true);
  copy.querySelectorAll('[id]').forEach((el) => el.removeAttribute('id'));
  copy.removeAttribute('aria-labelledby');
  copy.querySelectorAll('[data-su-sprite]').forEach((el) => { el.replaceChildren(); });
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'su-pc-close';
  close.setAttribute('aria-label', 'Close');
  close.textContent = '×';
  dlg.append(copy, close);
  document.body.append(dlg);
  paintSprites(dlg, ctx);
  const opener = document.activeElement;
  dlg.addEventListener('close', () => { dlg.remove(); opener?.focus?.({ preventScroll: true }); });
  dlg.addEventListener('click', (e) => { if (e.target === dlg || e.target.closest('.su-pc-close')) dlg.close(); });
  dlg.showModal();
  close.focus();
}

function journalOf(state) {
  return { season: state.season, crew: state.crew, crew_name: state.crew_name, weeks: state.weeks, finale: state.finale, end: state.end, totals: state.totals };
}

function soFar(state, ui, ctx, screen) {
  const weeks = state.weeks.filter((w, i) => !(ui.reveal?.kind === 'week' && ui.reveal.index === i));
  if (!weeks.length || ['journal', 'reveal', 'start', 'locked'].includes(screen)) return '';
  const label = labeler(ctx);
  return html`<aside class="su-sofar" aria-label="Your summer so far"><h3 class="sub-h">So far</h3>
    <ol>${weeks.map((w) => html`<li class="g-${gradeOf(w)}"><span class="su-sf-top"><b>Week ${w.week} · ${w.name}</b><span class="su-sf-grade">${GRADE[gradeOf(w)]}</span></span>
      <p>${w.text}</p>${chips(w.effects, label)}</li>`)}</ol></aside>`;
}

function stage(state, ui, ctx, screen) {
  if (screen === 'start') return startScreen();
  if (screen === 'locked') return lockedScreen(state, ctx, focusedOf(ui, screen));
  if (screen === 'reveal') return ui.reveal.kind === 'finale' ? finaleReveal(state, ctx) : weekReveal(state.weeks[ui.reveal.index], ctx);
  if (screen === 'journal') return journalCard(journalOf(state), ctx, { foot: 'Locked in. It all lands when the offseason sim runs.' });
  const body = { crew: crewScreen, activity: activityScreen, twist: twistScreen, finale: finaleScreen }[screen](state, ui, ctx);
  return html`${body}${lockBar(state, ui, ctx)}`;
}

/** One line under the title. The page strip already counts down to the sim, so this says where he is instead. */
function headLine(ctx, state, screen) {
  if (lockedOf(ctx.me)) return html`<p class="su-clock">Locked in. It plays out when the offseason sim runs.</p>`;
  if (screen === 'start') return '';
  const [a] = whereText(state, { reveal: null }, screen);
  return html`<p class="su-clock"><span>${a === 'Your Summer' ? 'Before week 1' : a}</span> <b class="num">Energy ${energyNow(state, screen)}/${state.maxEnergy}</b></p>`;
}

function changedNote(ctx) {
  const run = ctx.me.player.summer_run;
  const season = ctx.me.next_sim?.season;
  const moved = carriedFrom(run, season, ctx.me.next_sim?.id) != null
    ? html`<p class="su-fine">The offseason sim got a new date. Your summer carries over as it is.</p>` : '';
  const rules = otherRules(run, season);
  const stale = rules != null ? html`<p class="su-fine">${rules > RULES ? 'The summer got an update. Reload the page to see your picks the way the sim pays them.'
    : 'The summer rules got an update after you started. The sim pays your picks by the new ones.'}</p>`
    : otherBuild(ctx.summerServed || ctx.summer, run, season) ? html`<p class="su-fine">The summer got an update after you started. The sim pays your picks by the new one.</p>` : '';
  const pin = pinnedVersion(ctx.summer, run, season);
  return html`${pin == null ? '' : html`<p class="su-fine">${pinText(ctx.summerPinFailed === pin)}</p>`}${moved}${stale}`;
}

/** He started on an older version: the page loads it to price his picks like the sim, and says so if it cannot. */
export const pinText = (failed) => (failed
  ? 'The summer got an update after you started, and the version you played would not load. Reload in a minute to see your picks the way the sim pays them.'
  : 'The summer got an update after you started. Loading the version you played.');

/** What changed between his picks and the sim, from the journal the engine published. */
function journalNotes(j) {
  const out = [];
  if (j.carried_from != null) out.push('The offseason sim got a new date. Your summer carried over as it was.');
  if (j.content_changed) out.push('The summer got an update and the version you played was gone, so the sim used the new one.');
  if (j.rules_changed) out.push('The summer rules changed after you started and the old ones were gone, so the sim used the new ones.');
  if (j.age_changed) out.push(`The site had your age as ${j.age_changed.saw}. The sim used ${j.age_changed.used}, so some prices moved.`);
  return out.join(' ');
}

/** He started on an older version of the summer: load that one, so the page prices his picks like the sim will. */
function loadPinned(ctx, redraw) {
  const want = pinnedVersion(ctx.summer, ctx.me.player.summer_run, ctx.me.next_sim?.season);
  if (want == null || ctx.summerPinTried === want) return;
  ctx.summerPinTried = want;
  import('../join/data.js?v=e98c5fcd4e').then((m) => m.loadContentFile(`summer-v${want}`)).then((old) => {
    if (old?.version !== want) throw new Error('no such version');
    ctx.summerServed ||= ctx.summer;  // picks still go to the build this page was served with
    ctx.summer = old;
    redraw();
  }).catch(() => { ctx.summerPinFailed = want; redraw(); });
}

const PLAYING = ['crew', 'activity', 'twist', 'finale', 'reveal'];
export const focusedOf = (ui, screen) => Boolean(ui.focus) && (PLAYING.includes(screen) || screen === 'locked');

function head(ctx, state, screen) {
  return html`<header class="su-head"><span class="su-sun" aria-hidden="true"></span>
    <div class="su-title"><p class="su-kick">Offseason mini game</p><h2 id="h-summer">Your Summer</h2></div>
    ${headLine(ctx, state, screen)}</header>`;
}

function resumeCard(state, screen) {
  const [, next] = whereText(state, { reveal: null }, screen);
  return html`<div class="su-resume"><p class="su-lead">Up next: ${next}</p>
    ${state.crew_name ? html`<p class="su-fine">You run with ${state.crew_name}</p>` : ''}
    <button type="button" class="btn go su-big" data-su-resume>${state.step ? 'Continue my summer' : 'Pick my crew'}</button>
    <p class="su-fine">Your picks are saved. Weeks you skip go bust.</p></div>`;
}

function inner(ctx, state, screen) {
  const ui = ctx.su;
  const anim = ui.lastAnim !== `${screen}:${state.step}:${focusedOf(ui, screen)}`;
  if (focusedOf(ui, screen)) {
    return html`<div class="su-in su-play${anim ? ' anim' : ''}">${topBar(state, ui, screen, ctx)}
      ${screen === 'reveal' ? '' : hud(state, ui)}
      <div class="su-body" data-screen="${screen}">
        <div class="su-stage">${stage(state, ui, ctx, screen)}</div>
        ${soFar(state, ui, ctx, screen)}
      </div></div>`;
  }
  if (screen === 'journal') {
    return html`<div class="su-in su-end${anim ? ' anim' : ''}"><h2 id="h-summer" class="sr-only">Your Summer</h2>${changedNote(ctx)}
      <div class="su-body" data-screen="journal">${stage(state, ui, ctx, screen)}</div></div>`;
  }
  const body = PLAYING.includes(screen) ? html`${hud(state, ui)}<div class="su-body" data-screen="resume">${resumeCard(state, screen === 'reveal' ? state.pending?.kind || 'journal' : screen)}</div>`
    : html`<div class="su-body" data-screen="${screen}"><div class="su-stage">${stage(state, ui, ctx, screen)}</div></div>`;
  return html`<div class="su-in${anim ? ' anim' : ''}">${head(ctx, state, screen)}${changedNote(ctx)}${body}</div>`;
}

function ensureUi(ctx) {
  if (ctx.su) return ctx.su;
  ctx.su = { started: false, sel: null, busy: false, error: '', reveal: null, lastAnim: '', focus: false };
  const picks = ctx.me.player.summer_run?.season === ctx.me.next_sim?.season ? ctx.me.player.summer_run.picks?.length || 0 : 0;
  ctx.su.reveal = revealFor(picks, readSeen(ctx));
  ctx.su.focus = Boolean(ctx.su.reveal);
  if (!ctx.su.reveal && picks) writeSeen(ctx, picks);
  return ctx.su;
}

const screenFor = (state, ctx) => screenOf(state, ctx.su, { locked: lockedOf(ctx.me) });

export function summerGame(ctx) {
  if (!ctx.summer || !summerOpen(ctx.me)) return '';
  ensureUi(ctx);
  if (!summerPlayer(ctx.me, ctx.publicPlayer)) return html`<section class="panel su" aria-labelledby="h-summer" id="summer"><div class="su-in">
    <header class="su-head"><span class="su-sun" aria-hidden="true"></span><div class="su-title"><p class="su-kick">Offseason mini game</p><h2 id="h-summer">Your Summer</h2></div></header>
    ${noBandScreen()}</div></section>`;
  const state = stateOf(ctx);
  const screen = screenFor(state, ctx);
  return html`<section class="panel su" aria-labelledby="h-summer" id="summer">${inner(ctx, state, screen)}</section>`;
}

function liveRegion() {
  let el = document.getElementById('su-live');
  if (!el) {
    el = document.createElement('div');
    el.id = 'su-live';
    el.className = 'sr-only';
    el.setAttribute('aria-live', 'polite');
    document.body.append(el);
  }
  return el;
}

const reduced = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

function spriteSpec(p) {
  return { ...(p.avatar || {}), number: p.jersey ?? p.avatar?.number, height_in: p.height_in, build: p.build };
}

function paintSprites(root, ctx) {
  const p = ctx.me.player;
  root.querySelectorAll('[data-su-sprite]').forEach((node) => {
    mountSprite(node, spriteSpec(p), { size: 0, crop: 'full', name: [p.first_name, p.last_name].join(' '), seed: p.public_id || p.id, blink: true, pose: 'stand' });
  });
}

/** Keep the picked card clear of the top row and the action bar. With want (both twist choices), show all of it
 * when it fits, so the other choice's odds stay in view. */
function keepClear(root, want, el = want) {
  if (!el) return;
  const top = root.querySelector('.su-topbar')?.getBoundingClientRect().bottom ?? 0;
  const bar = root.querySelector('.su-lock')?.getBoundingClientRect().top ?? innerHeight;
  const whole = want?.getBoundingClientRect();
  const r = whole && whole.height <= bar - top - 16 ? whole : el.getBoundingClientRect();
  const behavior = reduced() ? 'auto' : 'smooth';
  if (r.top < top + 8) scrollBy({ top: r.top - top - 8, behavior });
  else if (r.bottom > bar - 8) scrollBy({ top: Math.min(r.bottom - bar + 8, r.top - top - 8), behavior });
}

/** Put the section right under the sticky bars (scroll-margin and the page's scroll-padding would add up). */
function toTop(el) {
  const strip = document.querySelector('.me-strip');
  const cs = strip && getComputedStyle(strip);
  const head = document.querySelector('.site-head')?.getBoundingClientRect().bottom || 0;
  const below = cs && cs.position === 'sticky' && cs.display !== 'none' ? Math.max(parseFloat(cs.top) || 0, head) + strip.offsetHeight : head;
  scrollTo({ top: Math.max(0, scrollY + el.getBoundingClientRect().top - below - 8), behavior: 'instant' });
}

let summerLinks = false;

export function wireSummer(app, ctx, api) {
  const root = app.querySelector('#summer.su');
  const html_ = document.documentElement;
  if (!root || root.classList.contains('su-past')) {
    html_.classList.remove('su-focus');
    if (root) {
      paintSprites(root, ctx);
      root.addEventListener('click', (e) => { if (e.target.closest('[data-su-big]')) bigPostcard(root, ctx); });
    }
    return;
  }
  if (!summerPlayer(ctx.me, ctx.publicPlayer)) {
    html_.classList.remove('su-focus');
    root.querySelector('[data-su-reload]')?.addEventListener('click', () => location.reload());
    return;
  }
  const ui = ensureUi(ctx);
  let state = stateOf(ctx);

  const after = (focus) => {
    const screen = screenFor(state, ctx);
    const on = focusedOf(ui, screen);
    if (!on && ui.focus && !PLAYING.includes(screen) && screen !== 'locked') ui.focus = false;
    html_.classList.toggle('su-focus', on);
    ui.lastAnim = `${screen}:${state.step}:${on}`;
    if (screen === 'reveal') writeSeen(ctx, ctx.me.player.summer_run?.picks?.length || 0);
    clearTimeout(ui.lockTimer);
    clearInterval(ui.tick);
    if (!lockedOf(ctx.me) && !state.done) {
      const at = ctx.me.next_sim.scheduled_at;
      const wait = Date.parse(at) - 1500 - nowFor(ctx.me);  // simState closes 1.5 seconds early, like the database's grace
      if (wait > 0 && wait < 2 ** 31) {
        ui.lockTimer = setTimeout(() => {
          if (!root.isConnected) return;
          ui.sel = null;
          ui.error = '';
          draw(focusedOf(ui, 'locked') ? 'new' : null);
        }, wait + 50);
        ctx.timers?.push(ui.lockTimer);
      }
      if (on) {
        ui.tick = setInterval(() => {
          const t = leftText(at, nowFor(ctx.me));
          const left = root.querySelector('[data-su-left]');
          if (!left) return;
          if (left.textContent !== t) left.textContent = t;
          left.hidden = !t;
          left.classList.toggle('soon', Date.parse(at) - nowFor(ctx.me) < 300e3);
          const kick = root.querySelector('[data-su-kick]');
          if (kick) kick.hidden = Boolean(t);
        }, 1000);
        ctx.timers?.push(ui.tick);
      }
    }
    const lock = root.querySelector('.su-lock');
    html_.style.setProperty('--su-lock-h', lock ? Math.ceil(lock.getBoundingClientRect().height) + 'px' : '0px');
    paintSprites(root, ctx);
    if (!focus) return;
    const target = focus === 'opt' ? root.querySelector(`[data-su-opt="${ui.sel}"]`)
      : focus === 'lock' ? root.querySelector('[data-su-lock]')
      : screen === 'reveal' ? root.querySelector('[data-su-next]')
      : screen === 'journal' ? root.querySelector('#su-post-name')
      : root.querySelector('.su-ask') || root.querySelector('.su-big') || root.querySelector('h3');
    if (target && screen === 'journal') target.setAttribute('tabindex', '-1');
    target?.focus({ preventScroll: true });
    const behavior = reduced() ? 'auto' : 'smooth';
    if (focus === 'new' && on) scrollTo({ top: 0, behavior: 'instant' });
    else if (focus === 'new' || focus === 'out') toTop(root);
    else if (focus === 'opt') keepClear(root, screen === 'twist' ? root.querySelector('.su-opts') : target, target);
    if (screen === 'reveal') liveRegion().textContent = liveText(state, ui, ctx);
    if (focus === 'opt' && ui.sel) liveRegion().textContent = pickText(state, ui, ctx);
  };

  const draw = (focus) => {
    state = stateOf(ctx);
    mount(root, inner(ctx, state, screenFor(state, ctx)));
    after(focus);
  };
  loadPinned(ctx, () => { if (root.isConnected) draw(null); });

  const lock = async () => {
    const opt = pickedOf(state, ui);
    if (!opt || ui.busy) return;
    const step = state.step;
    ui.busy = true;
    ui.error = '';
    draw('lock');
    try {
      const run = await api.step(step, keyOf(opt), { summer_age: publishedAge(ctx.me, ctx.publicPlayer), summer_build: buildKey(ctx.summerServed || ctx.summer) });
      if (run && typeof run === 'object') ctx.me.player.summer_run = run;
      else await api.reload();
      const picks = ctx.me.player.summer_run?.picks?.length || 0;
      ui.reveal = revealFor(picks, step);
      writeSeen(ctx, picks);
      ui.sel = null;
      ui.busy = false;
      draw('new');
      api.changed?.();
    } catch (err) {
      ui.busy = false;
      if (/already made/i.test(err?.message || '')) {
        ui.sel = null;
        try { await api.reload(); } catch { /* keep what we have */ }
        draw('new');
        api.changed?.();
      } else {
        ui.error = friendly(err);
        draw('lock');
      }
    }
  };

  const enter = () => {
    ui.started = true;
    ui.focus = true;
    draw('new');
  };

  root.addEventListener('click', (e) => {
    if (ui.busy) return;
    if (e.target.closest('[data-su-start]') || e.target.closest('[data-su-resume]')) return enter();
    if (e.target.closest('[data-su-leave]')) {
      ui.focus = false;
      ui.reveal = null;
      ui.sel = null;
      draw('out');
      root.querySelector('[data-su-resume]')?.focus({ preventScroll: true });
      return;
    }
    if (e.target.closest('[data-su-next]')) {
      ui.reveal = null;
      writeSeen(ctx, ctx.me.player.summer_run?.picks?.length || 0);
      if (state.done) ui.focus = false;
      draw('new');
      return;
    }
    if (e.target.closest('[data-su-lock]')) return lock();
    if (e.target.closest('[data-su-big]')) return bigPostcard(root, ctx);
    const opt = e.target.closest('[data-su-opt]');
    if (opt) {
      ui.sel = opt.dataset.suOpt === ui.sel ? null : opt.dataset.suOpt;
      ui.error = '';
      draw('opt');
    }
  });
  if (!summerLinks) {
    summerLinks = true;
    document.addEventListener('click', (e) => {
      const a = e.target.closest?.('a[href="#summer"]');
      const btn = document.querySelector('#summer [data-su-resume]');
      if (!a || !btn || a.closest('#summer')) return;
      e.preventDefault();
      btn.click();
    });
  }
  after(null);
}

function pickText(state, ui, ctx) {
  const opt = pickedOf(state, ui);
  if (!opt) return '';
  const label = labeler(ctx);
  if (state.pending.kind !== 'activity') return `${opt.name || opt.label} picked. Energy after: ${opt.after ?? state.energy} of ${state.maxEnergy}.`;
  const pv = previewOf(ctx, state, opt);
  const [g, f, b] = pv.chances;
  const best = pv.tired ? TIRED_WORDS : `A great week gets you ${gainsText(pv.pays.great, label).map(pointsWord).join(', ') || 'nothing extra'}.`;
  return `${opt.name} picked. Energy ${pv.before} to ${pv.after}. Great ${g}%, fine ${f}%, bust ${b}%. ${best}${pv.repeat ? ' ' + REPEAT_WORDS : ''}`;
}

export function demoSummerLink(ctx) {
  if (!summerOpen(ctx.me)) return html`<a href="me.html?summer=1">Try the summer mini game</a>`;
  return html`<a href="me.html?summer=1&amp;again=1">Play the summer again</a> · <a href="me.html">Back to the season</a>`;
}

export function summerJournal(ctx) {
  const j = ctx.publicPlayer?.summer;
  if (!j || !Array.isArray(j.weeks) || summerOpen(ctx.me)) return '';
  return html`<section class="panel su su-past" aria-labelledby="h-summer" id="summer">
    <h2 id="h-summer" class="sr-only">Your summer, ${j.season}</h2>
    <div class="su-body">${journalCard(j, ctx, { kicker: 'Last summer', foot: journalNotes(j) })}</div>
  </section>`;
}
