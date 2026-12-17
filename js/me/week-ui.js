import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { oneDecimal, ratingLabel } from '../lib/format.js?v=017155518b';
import { CHALLENGE_PAY, sliderRange } from './rules.js?v=a92b5e133b';
import { FOCUS_ICON, iconUrl, toast } from './ui.js?v=08f9c71f49';
import { closedText, simAt, simState, whenText } from './due.js?v=6b138427d7';
import { coachView } from './coach-ui.js?v=811da5ae20';
import { weekProgressLine } from './progress-ui.js?v=3c8da02883';

const LOCK = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="2" fill="currentColor"/><path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="2"/></svg>';

export function weekLocked(me) {
  return simState(me) !== 'open';
}

export function carryFocus(me) {
  return me.player.last_focus || null;
}

export function freshDraft(me) {
  return {
    focus: me.week?.training_focus || carryFocus(me),
    challenge: me.week?.challenge_id || null,
    sliders: inRange(me.player, { ...me.player.sliders, ...(me.week?.sliders || {}) }),
    dirty: false,
  };
}

export function isDraftDirty(me, draft) {
  const base = freshDraft(me);
  if ((draft.focus || null) !== (base.focus || null)) return true;
  if ((draft.challenge || null) !== (base.challenge || null)) return true;
  const keys = new Set([...Object.keys(base.sliders || {}), ...Object.keys(draft.sliders || {})]);
  for (const k of keys) {
    if (Number(draft.sliders?.[k] || 0) !== Number(base.sliders?.[k] || 0)) return true;
  }
  return false;
}

function inRange(player, sliders) {
  return Object.fromEntries(Object.entries(sliders).map(([id, v]) => {
    const { lo, hi } = sliderRange(player, id);
    return [id, Math.max(lo, Math.min(hi, Math.round(Number(v)) || 0))];
  }));
}

function focusCards(ctx, locked) {
  return ctx.data.training.focuses.map((f) => html`
    <button type="button" class="focus" data-focus="${f.id}" aria-pressed="${ctx.draft.focus === f.id}" title="${f.blurb}" ${locked ? raw('disabled') : ''}>
      <img src="${iconUrl(FOCUS_ICON[f.id] || 'star')}" alt="" width="28" height="28"><span>${f.name}</span>
    </button>`);
}

const RATING_MAX = 125;
const joinList = (items) => (items.length <= 1 ? items[0] || '' : items.slice(0, -1).join(', ') + ' and ' + items.at(-1));

/** Exact per-sim rating growth for a training focus, matching engine/cv/season/training.py. */
export function focusEffect(ctx, focus) {
  const tr = ctx.data?.training;
  const p = ctx.me?.player;
  if (!tr || !focus || !p) return null;
  const ratings = p.ratings || ctx.publicPlayer?.ratings || {};
  const labelOf = (k) => ctx.data?.creator?.ratings?.find((r) => r.id === k)?.label || ratingLabel(k);
  const ageVal = p.age ?? ctx.publicPlayer?.age ?? null;
  if (ageVal == null) {
    return { ageKnown: false, items: (focus.ratings || []).map((k) => ({ key: k, label: labelOf(k), step: null, capped: Number(ratings[k] ?? 0) >= RATING_MAX })) };
  }
  const level = tr.level_mult?.[p.level] ?? 1.0;
  const ageRule = (tr.age_mult || []).find((a) => ageVal <= a.max_age) || (tr.age_mult || []).at(-1);
  const age = ageRule ? ageRule.mult : 1.0;
  let bonusSum = 0;
  for (const id of ctx.me?.nodes || []) {
    const tb = ctx.index?.byId?.get(id)?.effects?.training_bonus;
    if (tb) bonusSum += (tb[focus.id] || 0) + (tb.all || 0);
  }
  const bonus = 1 + Math.max(0, Math.min(tr.bonus_cap ?? 0.5, bonusSum));
  const moodVal = Math.max(0, Math.min(100, p.mood ?? 50));
  const moodMult = Math.max(0.75, Math.min(1.25, 1 + (moodVal - 50) / 200));
  const items = (focus.ratings || []).map((k) => {
    const cur = ratings[k] ?? 50;
    const capped = cur >= RATING_MAX;
    const rRule = (tr.rating_mult || []).find((r) => cur < r.below) || (tr.rating_mult || []).at(-1);
    const rMult = rRule ? rRule.mult : 1.0;
    const step = capped ? 0 : (focus.per_sim || 0) * level * age * rMult * bonus * moodMult;
    return { key: k, label: labelOf(k), step: Math.round(step * 100) / 100, capped };
  });
  return { ageKnown: true, items };
}

function focusNote(ctx) {
  const f = ctx.data.training.focuses.find((x) => x.id === ctx.draft.focus);
  if (!f) return html`<p class="focus-note muted">Pick one thing to work on this week.</p>`;
  const carry = !ctx.me.week?.training_focus && carryFocus(ctx.me) === f.id;
  const eff = focusEffect(ctx, f);
  let text = html`<b>${f.name}.</b> ${f.blurb}`;
  if (eff?.items?.length) {
    const open = eff.items.filter((x) => !x.capped);
    const capped = eff.items.filter((x) => x.capped);
    const capText = capped.length ? ` At maximum for ${joinList(capped.map((x) => x.label))}.` : '';
    if (!eff.ageKnown) {
      text = html`<b>${f.name}.</b> Trains ${joinList(eff.items.map((x) => x.label))}.${capText}`;
    } else if (!open.length) {
      text = html`<b>${f.name}.</b> At maximum for ${joinList(capped.map((x) => x.label))}.`;
    } else if (open.every((x) => x.step === open[0].step)) {
      text = html`<b>${f.name}</b> adds about ${open[0].step.toFixed(2)} rating points per sim to ${joinList(open.map((x) => x.label))}.${capText}`;
    } else {
      text = html`<b>${f.name}</b> adds about ${joinList(open.map((x) => `${x.step.toFixed(2)} to ${x.label}`))} rating points per sim.${capText}`;
    }
  }
  return html`<p class="focus-note">${text}${carry ? html` <span class="tag">Carried over from last week</span>` : ''}</p>`;
}

const STAT_WORDS = { pts: 'pts', reb: 'reb', ast: 'ast', stl: 'steals', blk: 'blocks', tpm: 'threes', ftm: 'FT', fta: 'FTA', fgm: 'FG', oreb: 'offensive rebounds', dreb: 'defensive rebounds', min: 'min', tov: 'TO', dd: 'double-doubles' };

export function sampleLabel(offers) {
  const c = offers.find((o) => o.stat_check?.avg_peers != null || o.stat_check?.avg_games != null)?.stat_check;
  if (!c) return '';
  if (c.avg_peers) return 'Estimate, includes similar players';
  const n = Number(c.avg_games);
  return n > 0 ? `Your average over ${n} ${n === 1 ? 'game' : 'games'} played` : '';
}

function myNumbers(offers) {
  const seen = new Map();
  for (const o of offers) {
    const c = o.stat_check || {};
    if (c.avg == null || seen.has(c.stat)) continue;
    seen.set(c.stat, `${oneDecimal(c.avg)} ${STAT_WORDS[c.stat] || c.stat}`);
  }
  if (!seen.size) return '';
  const c = offers.find((o) => o.stat_check?.games_next)?.stat_check;
  const g = c && gamesAhead(c);
  const label = sampleLabel(offers);
  return html`<p class="my-numbers">${label ? html`<span>${label}</span>` : ''}${[...seen.values()].map((v) => html`<b>${v}</b>`)}${g ? html`<span class="next-games">${g[0].toUpperCase() + g.slice(1)}</span>` : ''}</p>`;
}

/** The games he has next sim, said only as surely as the engine knows it: fixtures, a playoff minimum or a guess. */
export function gamesAhead(check = {}) {
  const n = Number(check.games_next);
  if (!n) return null;
  const games = n + ' game' + (n === 1 ? '' : 's');
  if (check.games_basis === 'scheduled') return games + ' scheduled this sim';
  if (check.games_basis === 'minimum') return 'at least ' + games + ' this sim';
  return 'about ' + games + ' this sim';
}

/** How the engine scores it: separate games that each pass, or a total added up across the sim. And the room. */
export function gamesNote(check = {}) {
  const ahead = gamesAhead(check);
  if (check.games === 'total') return { text: 'Added up across the sim' + (ahead ? ' · ' + ahead : ''), short: false };
  const need = Number(check.games);
  if (!Number.isInteger(need) || need < 2) return null;
  const text = `Needs ${need} games that each hit it`;
  return { text: ahead ? text + ' · ' + ahead : text, short: need > Number(check.games_next || need) };
}

/** The goal he saved, named where it says Saved, so he knows what he is playing for. */
export function savedGoal(me) {
  const id = me.week?.challenge_id;
  const o = id && (me.challenge_offers || []).find((x) => x.challenge_id === id);
  if (!o) return null;
  return { tier: o.tier[0].toUpperCase() + o.tier.slice(1), text: o.text.replace(/\.?$/, '.'), pay: CHALLENGE_PAY[o.tier] || 0 };
}

export function askLine(ctx) {
  const v = coachView(ctx.publicPlayer?.coach, ctx.publicPlayer?.depth, {
    progressView: ctx.flags?.progress_view_v1 === true,
    ownerTrust: ctx.me?.player?.owner_progress?.trust,
    stalePublic: ctx.recapFresh === false,
    publicTeam: ctx.publicPlayer?.team || null,
  });
  if (!v?.ask) return '';
  return html`<a class="ask-line" id="coach-ask" href="#coach"><span class="ask-k">${v.name} asks</span><span class="ask-t"><b>${v.ask.text}.</b> <small>${v.ask.stakes}</small></span></a>`;
}

function challengeCards(ctx, locked) {
  const offers = [...ctx.me.challenge_offers].sort((a, b) => CHALLENGE_PAY[a.tier] - CHALLENGE_PAY[b.tier]);
  if (!offers.length) return html`<p class="muted">No challenges yet. They show up after the next sim is scheduled.</p>`;
  return html`${myNumbers(offers)}<div class="challenge-list">${offers.map((o) => {
    const pay = CHALLENGE_PAY[o.tier] || 0;
    return html`<button type="button" class="challenge tier-${o.tier}" data-challenge="${o.challenge_id}" aria-pressed="${ctx.draft.challenge === o.challenge_id}" ${locked ? raw('disabled') : ''}>
      <span class="radio" aria-hidden="true"></span><span class="ch-text"><span class="tier">${o.tier}</span>${o.text}${gameTag(o)}</span><span class="pay num">${pay} skill ${pay === 1 ? 'point' : 'points'}</span>
    </button>`;
  })}</div>`;
}

function gameTag(o) {
  const g = gamesNote(o.stat_check);
  return g?.short ? html`<small class="ch-games short">${g.text}</small>` : '';
}

const PLAY_PHRASE = {
  threes: 'threes', attack_rim: 'rim attacks', post_up: 'post ups', pass_first: 'passing',
  crash_boards: 'crashing the boards', gamble_defense: 'gambling on D', physical: 'physical play',
};

export function playSummary(ctx) {
  const more = [];
  const less = [];
  for (const s of ctx.data.sliders.sliders) {
    const v = Number(ctx.draft.sliders[s.id] || 0);
    if (!v) continue;
    const label = PLAY_PHRASE[s.id] || s.name.toLowerCase();
    (v > 0 ? more : less).push(label);
  }
  if (!more.length && !less.length) return 'Balanced (all at 0)';
  return [more.length ? 'More: ' + more.join(', ') + '.' : '', less.length ? 'Less: ' + less.join(', ') + '.' : ''].filter(Boolean).join(' ');
}

const POS = (n) => (n + 2) * 25;
const signed = (n) => (n > 0 ? '+' + n : String(n));

function sliderRows(ctx, locked) {
  return ctx.data.sliders.sliders.map((s) => {
    const { lo, hi } = sliderRange(ctx.me.player, s.id);
    const value = Number(ctx.draft.sliders[s.id] || 0);
    const ticks = [-2, -1, 0, 1, 2].map((n) => {
      const shut = n < lo || n > hi;
      return html`<span class="tick ${n === 0 ? 'zero' : ''} ${shut ? 'shut' : ''}" style="left:${POS(n)}%" ${shut ? raw('title="Unlock this in the skill tree"') : ''}>${shut ? raw(LOCK) : ''}</span>`;
    });
    const a = Math.min(POS(0), POS(value));
    const b = Math.max(POS(0), POS(value));
    return html`<div class="slider-row">
      <div class="slider-top"><span class="sname" id="sl-${s.id}">${s.name}</span><span class="now num ${value ? 'on' : ''}">${signed(value)}</span></div>
      <div class="track ${locked ? 'off' : ''}" role="slider" tabindex="${locked ? '-1' : '0'}" data-slider="${s.id}" data-lo="${lo}" data-hi="${hi}"
        aria-labelledby="sl-${s.id}" aria-valuemin="${lo}" aria-valuemax="${hi}" aria-valuenow="${value}" aria-valuetext="${signed(value)}, ${value < 0 ? s.low : value > 0 ? s.high : 'even'}" ${locked ? raw('aria-disabled="true"') : ''}>
        <span class="rail" aria-hidden="true" style="left:${POS(lo)}%;right:${100 - POS(hi)}%"></span>
        <span class="fill" aria-hidden="true" style="left:${a}%;right:${100 - b}%"></span>${ticks}
        <span class="knob" aria-hidden="true" style="left:${POS(value)}%"></span>
      </div>
      <div class="slider-ends"><small>${s.low}</small><small>${s.high}</small></div>
    </div>`;
  });
}

function paintSlider(track, pos, value) {
  const zero = POS(0);
  track.querySelector('.knob').style.left = pos + '%';
  const fill = track.querySelector('.fill');
  fill.style.left = Math.min(zero, pos) + '%';
  fill.style.right = 100 - Math.max(zero, pos) + '%';
  const now = track.closest('.slider-row').querySelector('.now');
  now.textContent = signed(value);
  now.classList.toggle('on', value !== 0);
}

function wireSliders(panel, ctx, commit) {
  const lockedTip = () => toast('Unlock the next step in the skill tree.', 'info');
  const set = (track, value) => {
    const old = Number(ctx.draft.sliders[track.dataset.slider] || 0);
    if (value === old) return paintSlider(track, POS(value), value);
    ctx.draft.sliders[track.dataset.slider] = value;
    track.classList.remove('dragging');
    paintSlider(track, POS(value), value);
    setTimeout(() => commit(track), 170);
  };
  panel.querySelectorAll('.track[data-slider]:not(.off)').forEach((track) => {
    const lo = Number(track.dataset.lo);
    const hi = Number(track.dataset.hi);
    const at = (e) => {
      const r = track.getBoundingClientRect();
      const pct = Math.max(0, Math.min(100, ((e.clientX - r.left) / r.width) * 100));
      const raw = Math.round(pct / 25) - 2;
      const value = Math.max(lo, Math.min(hi, raw));
      return { pos: Math.max(POS(lo), Math.min(POS(hi), pct)), value, blocked: raw !== value };
    };
    let drag = null;
    track.addEventListener('pointerdown', (e) => {
      if (e.button > 0) return;
      e.preventDefault();
      track.focus({ preventScroll: true });
      track.setPointerCapture(e.pointerId);
      track.classList.add('dragging');
      drag = at(e);
      paintSlider(track, drag.pos, drag.value);
    });
    track.addEventListener('pointermove', (e) => {
      if (!drag) return;
      drag = at(e);
      paintSlider(track, drag.pos, drag.value);
    });
    const end = (e) => {
      if (!drag) return;
      const last = e.type === 'pointercancel' ? null : at(e);
      drag = null;
      track.classList.remove('dragging');
      if (!last) return paintSlider(track, POS(Number(ctx.draft.sliders[track.dataset.slider] || 0)), Number(ctx.draft.sliders[track.dataset.slider] || 0));
      if (last.blocked) lockedTip();
      set(track, last.value);
    };
    track.addEventListener('pointerup', end);
    track.addEventListener('pointercancel', end);
    track.addEventListener('keydown', (e) => {
      const now = Number(ctx.draft.sliders[track.dataset.slider] || 0);
      const keys = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1, Home: lo - now, End: hi - now, PageDown: -1, PageUp: 1 };
      if (!(e.key in keys)) return;
      e.preventDefault();
      const next = now + keys[e.key];
      if (next < lo || next > hi) return next >= -2 && next <= 2 ? lockedTip() : null;
      set(track, next);
    });
  });
}

export function weekSection(ctx) {
  const locked = weekLocked(ctx.me);
  const at = whenText(simAt(ctx.me));
  // The offseason sim has no games, so it has no challenge to play for.
  const noGames = ctx.me.next_sim?.kind === 'offseason';
  const dirty = isDraftDirty(ctx.me, ctx.draft);
  const challengeSaved = Boolean(savedGoal(ctx.me)) && ctx.draft.challenge === ctx.me.week?.challenge_id;
  const isSaved = !locked && !dirty && Boolean(ctx.me.week);
  return html`<section class="panel week" aria-labelledby="h-week" id="week">
    <div class="panel-title"><h2 id="h-week">This week</h2><span class="muted">${locked ? 'Locked' : 'Locks ' + at}</span></div>
    ${noGames ? '' : html`<div class="sub-h-row"><h3 class="sub-h" id="week-challenge">Weekly challenge</h3>${!locked && challengeSaved ? html`<span class="saved-pill">Saved</span>` : ''}</div>
    ${locked || challengeSaved ? '' : html`<p class="ch-lead">Choose one, then save your week.</p>`}`}
    ${askLine(ctx)}
    ${noGames ? '' : challengeCards(ctx, locked)}
    <h3 class="sub-h">Training focus</h3>
    <div class="focus-grid">${focusCards(ctx, locked)}</div>
    ${ctx.flags?.progress_view_v1 === true
      ? weekProgressLine(
          ctx.me.player.owner_progress?.training,
          ctx.draft.focus,
          ctx.data.training.focuses.find((x) => x.id === ctx.draft.focus),
          focusEffect(ctx, ctx.data.training.focuses.find((x) => x.id === ctx.draft.focus)),
          (k) => ctx.data?.creator?.ratings?.find((r) => r.id === k)?.label || ratingLabel(k),
        )
      : focusNote(ctx)}
    <details class="fold play-fold" ${ctx.playOpen ? raw('open') : ''}>
      <summary><span>How you play</span><small>${playSummary(ctx)}</small></summary>
      <p class="slider-help">0 is balanced. + means more of it, − means less. You start with −1 to +1. Skills can unlock −2 and +2. Each step slowly grows matching ratings and drains the opposite ones.</p>
      <div class="slider-list">${sliderRows(ctx, locked)}</div>
    </details>
    <div class="save-row">
      <button type="button" class="btn ${isSaved ? 'ghost saved-btn' : 'go'}" id="save-week" ${locked || isSaved ? raw('disabled') : ''}>${isSaved ? 'Saved' : 'Save my week'}</button>
      ${locked ? html`<p class="muted" id="week-msg" role="status">${closedText(ctx.me, 'paused')}</p>`
        : isSaved ? html`<p class="save-msg" id="week-msg" role="status"></p>`
        : html`<p class="save-msg unsaved" id="week-msg" role="status">${dirty ? 'Unsaved changes.' : 'Not saved for this sim yet.'}</p>`}
    </div>
  </section>`;
}

export function wireWeek(root, ctx, { redraw, save }) {
  const panel = root.querySelector('#week');
  const touched = (from) => {
    ctx.draft.dirty = isDraftDirty(ctx.me, ctx.draft);
    ctx.weekSaved = false;
    redraw(from);
  };
  wireSliders(panel, ctx, touched);
  const fold = panel.querySelector('.play-fold');
  fold?.addEventListener('toggle', () => { ctx.playOpen = fold.open; });
  panel.addEventListener('click', async (e) => {
    const btn = e.target.closest('button');
    if (!btn || btn.disabled) return;
    const d = ctx.draft;
    if (btn.dataset.focus) d.focus = btn.dataset.focus;
    else if (btn.dataset.challenge) d.challenge = d.challenge === btn.dataset.challenge ? null : btn.dataset.challenge;
    else if (btn.id === 'save-week') return save();
    else return;
    touched(btn);
  });
}
