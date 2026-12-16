import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { CHALLENGE_PAY, sliderRange } from './rules.js?v=a92b5e133b';
import { FOCUS_ICON, iconUrl, toast } from './ui.js?v=08f9c71f49';
import { closedText, simAt, simState, whenText } from './due.js?v=6b138427d7';
import { coachView } from './coach-ui.js?v=21e9e1c95d';
import { goalWords } from './todo.js?v=14437b111f';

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

function focusNote(ctx) {
  const f = ctx.data.training.focuses.find((x) => x.id === ctx.draft.focus);
  if (!f) return html`<p class="focus-note muted">Pick one thing to work on this week.</p>`;
  const carry = !ctx.me.week?.training_focus && carryFocus(ctx.me) === f.id;
  return html`<p class="focus-note"><b>${f.name}.</b> ${f.blurb}${carry ? html` <span class="tag">Carried over from last week</span>` : ''}</p>`;
}

const STAT_WORDS = { pts: 'pts', reb: 'reb', ast: 'ast', stl: 'stl', blk: 'blk', tpm: '3s', ftm: 'FT', fta: 'FTA', fgm: 'FG', oreb: 'off reb', dreb: 'def reb', min: 'min', tov: 'TO', dd: 'double-doubles' };

function myNumbers(offers) {
  const seen = new Map();
  for (const o of offers) {
    const c = o.stat_check || {};
    if (c.avg == null || seen.has(c.stat)) continue;
    seen.set(c.stat, `${c.avg} ${STAT_WORDS[c.stat] || c.stat}`);
  }
  if (!seen.size) return '';
  const c = offers.find((o) => o.stat_check?.games_next)?.stat_check;
  const g = c && gamesAhead(c);
  return html`<p class="my-numbers"><span>Your recent games</span>${[...seen.values()].map((v) => html`<b>${v}</b>`)}${g ? html`<span class="next-games">${g[0].toUpperCase() + g.slice(1)}</span>` : ''}</p>`;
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

function askLine(ctx) {
  const v = coachView(ctx.publicPlayer?.coach, ctx.publicPlayer?.depth);
  if (!v?.ask) return '';
  return html`<a class="ask-line" href="#coach"><span class="ask-k">${v.name} asks</span><span class="ask-t"><b>${v.ask.text}.</b> <small>${v.ask.stakes}</small></span></a>`;
}

function challengeCards(ctx, locked) {
  const offers = [...ctx.me.challenge_offers].sort((a, b) => CHALLENGE_PAY[a.tier] - CHALLENGE_PAY[b.tier]);
  if (!offers.length) return html`<p class="muted">No challenges yet. They show up after the next sim is scheduled.</p>`;
  return html`${myNumbers(offers)}<div class="challenge-list">${offers.map((o) => html`
    <button type="button" class="challenge tier-${o.tier}" data-challenge="${o.challenge_id}" aria-pressed="${ctx.draft.challenge === o.challenge_id}" ${locked ? raw('disabled') : ''}>
      <span class="radio" aria-hidden="true"></span><span class="ch-text"><span class="tier">${o.tier}</span>${o.text}${gameTag(o)}</span><span class="pay num">+${CHALLENGE_PAY[o.tier] || 0}</span>
    </button>`)}</div>`;
}

function gameTag(o) {
  const g = gamesNote(o.stat_check);
  // The games this sim are said once above the list; a card repeats them only when it needs more than that.
  return g ? html`<small class="ch-games ${g.short ? 'short' : ''}">${g.short ? g.text : g.text.split(' · ')[0]}</small>` : '';
}

function playSummary(ctx) {
  const on = ctx.data.sliders.sliders.map((s) => [s.name, Number(ctx.draft.sliders[s.id] || 0)]).filter(([, v]) => v);
  return on.length ? on.map(([n, v]) => n + ' ' + signed(v)).join(', ') : 'Everything even';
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

function leadLine(ctx) {
  const goal = !ctx.draft.dirty && savedGoal(ctx.me);
  if (!goal) return html`<p class="ch-lead">Choose one, then save your week.</p>`;
  return html`<p class="ch-lead saved-goal"><span class="sg-k">Saved</span><span><b>${goal.tier}, +${goal.pay}.</b> ${goal.text} You can still switch before the lock.</span></p>`;
}

function savedMsg(ctx, at) {
  const goal = savedGoal(ctx.me);
  const focus = ctx.data.training.focuses.find((f) => f.id === ctx.me.week?.training_focus)?.name;
  const parts = [goal && goalWords(ctx.me), focus && focus + ' focus'].filter(Boolean);
  const noGoal = ctx.me.next_sim?.kind !== 'offseason' && (ctx.me.challenge_offers || []).length && !goal;
  return (parts.length ? 'Saved. ' + parts.join('. ') + '.' : 'Saved.') + (noGoal ? ' No challenge picked.' : '') + ' Locks in ' + at + '.';
}

export function weekSection(ctx) {
  const locked = weekLocked(ctx.me);
  const at = whenText(simAt(ctx.me));
  // The offseason sim has no games, so it has no challenge to play for.
  const noGames = ctx.me.next_sim?.kind === 'offseason';
  return html`<section class="panel week" aria-labelledby="h-week" id="week">
    <div class="panel-title"><h2 id="h-week">This week</h2><span class="muted">${locked ? 'Locked' : 'Locks ' + at}</span></div>
    ${noGames ? '' : html`<h3 class="sub-h" id="week-challenge">Weekly challenge</h3>
    ${locked ? '' : leadLine(ctx)}`}
    ${askLine(ctx)}
    ${noGames ? '' : challengeCards(ctx, locked)}
    <h3 class="sub-h">Training focus</h3>
    <div class="focus-grid">${focusCards(ctx, locked)}</div>
    ${focusNote(ctx)}
    <details class="fold play-fold" ${ctx.playOpen ? raw('open') : ''}>
      <summary><span>How you play</span><small>${playSummary(ctx)}</small></summary>
      <div class="slider-list">${sliderRows(ctx, locked)}</div>
    </details>
    <div class="save-row">
      <button type="button" class="btn go" id="save-week" ${locked ? raw('disabled') : ''}>Save my week</button>
      ${locked ? html`<p class="muted" id="week-msg" role="status">${closedText(ctx.me, 'paused')}</p>` : html`<p class="save-msg" id="week-msg" role="status">${ctx.weekSaved ? savedMsg(ctx, at) : ctx.draft.dirty ? 'Not saved yet.' : ''}</p>`}
    </div>
  </section>`;
}

export function wireWeek(root, ctx, { redraw, save }) {
  const panel = root.querySelector('#week');
  const touched = (from) => {
    ctx.draft.dirty = true;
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
