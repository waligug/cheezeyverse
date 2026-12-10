import { html, raw } from '../lib/dom.js';
import { CHALLENGE_PAY, sliderRange } from './rules.js';
import { FOCUS_ICON, iconUrl, toast } from './ui.js';
import { lockTime } from './clock.js';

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

function challengeCards(ctx, locked) {
  const offers = [...ctx.me.challenge_offers].sort((a, b) => CHALLENGE_PAY[a.tier] - CHALLENGE_PAY[b.tier]);
  if (!offers.length) return html`<p class="muted">No challenges yet. They show up after the next sim is scheduled.</p>`;
  return html`<div class="challenge-list">${offers.map((o) => html`
    <button type="button" class="challenge tier-${o.tier}" data-challenge="${o.challenge_id}" aria-pressed="${ctx.draft.challenge === o.challenge_id}" ${locked ? raw('disabled') : ''}>
      <span class="radio" aria-hidden="true"></span><span class="ch-text"><span class="tier">${o.tier}</span>${o.text}</span><span class="pay num">+${CHALLENGE_PAY[o.tier] || 0}</span>
    </button>`)}</div>`;
}

const POS = (n) => (n + 2) * 25;

function sliderRows(ctx, locked) {
  return ctx.data.sliders.sliders.map((s) => {
    const { lo, hi } = sliderRange(ctx.me.player, s.id);
    const value = Number(ctx.draft.sliders[s.id] || 0);
    const steps = [-2, -1, 0, 1, 2].map((n) => {
      const shut = n < lo || n > hi;
      return html`<button type="button" class="step ${n === 0 ? 'zero' : ''} ${shut ? 'shut' : ''}" data-style="${s.id}" data-step="${n}" style="left:${POS(n)}%"
        aria-pressed="${n === value}" aria-label="${s.name} ${n > 0 ? '+' + n : n}${shut ? ', locked' : ''}" ${shut ? raw('title="Unlock this in the skill tree"') : ''} ${locked ? raw('disabled') : ''}>${shut ? raw(LOCK) : ''}</button>`;
    });
    const a = Math.min(POS(0), POS(value));
    const b = Math.max(POS(0), POS(value));
    return html`<div class="slider-row">
      <div class="slider-top"><span class="sname">${s.name}</span><span class="now num ${value ? 'on' : ''}">${value > 0 ? '+' + value : value}</span></div>
      <div class="track" role="group" aria-label="${s.name}">
        <span class="rail" aria-hidden="true" style="left:${POS(lo)}%;right:${100 - POS(hi)}%"></span>
        <span class="fill" aria-hidden="true" style="left:${a}%;right:${100 - b}%"></span>${steps}
      </div>
      <div class="slider-ends"><small>${s.low}</small><small>${s.high}</small></div>
    </div>`;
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
      <button type="button" class="btn cheddar" id="save-week" ${locked ? raw('disabled') : ''}>${locked ? 'Sim is running' : 'Save my week'}</button>
      <p class="save-msg" id="week-msg" role="status">${locked ? 'You can change things again after the sim.' : ctx.weekSaved ? 'Saved. Locks in at ' + at + '.' : ctx.draft.dirty ? 'Not saved yet.' : ''}</p>
    </div>
  </section>`;
}

export function wireWeek(root, ctx, { redraw, save }) {
  const panel = root.querySelector('#week');
  panel.addEventListener('click', async (e) => {
    const btn = e.target.closest('button');
    if (!btn || btn.disabled) return;
    const d = ctx.draft;
    if (btn.dataset.focus) d.focus = btn.dataset.focus;
    else if (btn.dataset.challenge) d.challenge = d.challenge === btn.dataset.challenge ? null : btn.dataset.challenge;
    else if (btn.dataset.style) {
      if (btn.classList.contains('shut')) return toast('Unlock this in the skill tree.', 'info');
      d.sliders[btn.dataset.style] = Number(btn.dataset.step);
    } else if (btn.id === 'save-week') return save();
    else return;
    d.dirty = true;
    ctx.weekSaved = false;
    redraw(btn);
  });
}
