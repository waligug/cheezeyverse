import { html, raw } from '../lib/dom.js?v=fe694eb2db';
import { CHALLENGE_PAY, sliderRange } from './rules.js?v=a92b5e133b';
import { FOCUS_ICON, iconUrl, toast } from './ui.js?v=95d373b988';
import { lockTime } from './clock.js?v=2d46c64bf4';

const LOCK = '<svg viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="7" width="10" height="7" rx="2" fill="currentColor"/><path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="2"/></svg>';

export function weekLocked(me) {
  const sim = me.next_sim;
  if (!sim || sim.status !== 'scheduled') return true;
  return Boolean(sim.scheduled_at && new Date(sim.scheduled_at) <= new Date());
}

export function carryFocus(me) {
  return me.player.last_focus || null;
}

export function freshDraft(me) {
  return {
    focus: me.week?.training_focus || carryFocus(me),
    challenge: me.week?.challenge_id || null,
    sliders: { ...me.player.sliders, ...(me.week?.sliders || {}) },
    dirty: false,
  };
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
  const g = offers.find((o) => o.stat_check?.games_next)?.stat_check.games_next;
  return html`<p class="my-numbers"><span>Your recent games</span>${[...seen.values()].map((v) => html`<b>${v}</b>`)}${g ? html`<span class="next-games">At least ${g} games this sim</span>` : ''}</p>`;
}

function challengeCards(ctx, locked) {
  const offers = [...ctx.me.challenge_offers].sort((a, b) => CHALLENGE_PAY[a.tier] - CHALLENGE_PAY[b.tier]);
  if (!offers.length) return html`<p class="muted">No challenges yet. They show up after the next sim is scheduled.</p>`;
  return html`${myNumbers(offers)}<div class="challenge-list">${offers.map((o) => html`
    <button type="button" class="challenge tier-${o.tier}" data-challenge="${o.challenge_id}" aria-pressed="${ctx.draft.challenge === o.challenge_id}" ${locked ? raw('disabled') : ''}>
      <span class="radio" aria-hidden="true"></span><span class="ch-text"><span class="tier">${o.tier}</span>${o.text}</span><span class="pay num">+${CHALLENGE_PAY[o.tier] || 0}</span>
    </button>`)}</div>`;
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
  const at = lockTime(ctx.me.next_sim?.scheduled_at);
  return html`<section class="panel week" aria-labelledby="h-week" id="week">
    <div class="panel-title"><h2 id="h-week">This week</h2><span class="muted">${locked ? 'Locked for this sim' : 'Locks in at ' + at}</span></div>
    <h3 class="sub-h">Training focus</h3>
    <div class="focus-grid">${focusCards(ctx, locked)}</div>
    ${focusNote(ctx)}
    <h3 class="sub-h">Weekly challenge</h3>
    ${challengeCards(ctx, locked)}
    <h3 class="sub-h">How you play</h3>
    <div class="slider-list">${sliderRows(ctx, locked)}</div>
    <div class="save-row">
      <button type="button" class="btn go" id="save-week" ${locked ? raw('disabled') : ''}>${locked ? 'Sim is running' : 'Save my week'}</button>
      <p class="save-msg" id="week-msg" role="status">${locked ? 'You can change things again after the sim.' : ctx.weekSaved ? 'Saved. Locks in at ' + at + '.' : ctx.draft.dirty ? 'Not saved yet.' : ''}</p>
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
