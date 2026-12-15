import { html, raw } from '../lib/dom.js?v=fe694eb2db';
import { dateTime, ratingLabel } from '../lib/format.js?v=33de6c4aba';
import { iconUrl } from './ui.js?v=95d373b988';

function deadline(deal, me) {
  const next = me.next_sim?.seq;
  if (deal.deadline_seq == null || next == null) return 'Answer soon';
  const left = deal.deadline_seq - next;
  if (left <= 0) return 'Answer before the next sim';
  return 'Answer within ' + (left + 1) + ' sims';
}

function filler(me) {
  const words = { name: me.player.first_name, coach: 'Coach', team: 'the other team', rival: 'your rival', city: 'your hometown' };
  return (text) => String(text || '').replace(/\{(\w+)\}/g, (all, k) => words[k] || all);
}

function cardView(deal, me) {
  const f = filler(me);
  const picked = deal.options.find((o) => o.id === deal.answer);
  return html`<article class="choice-card" data-deal="${deal.id}">
    <div class="cc-top"><span class="cc-kicker"><img src="${iconUrl('megaphone')}" alt="" width="20" height="20">Choice card</span><span class="cc-due">${picked ? 'Locked in' : deadline(deal, me)}</span></div>
    <h3>${f(deal.title) || 'Something came up'}</h3>
    <p class="cc-body">${f(deal.body)}</p>
    ${picked
      ? html`<div class="cc-result"><span class="muted">You picked</span><b>${f(picked.label)}</b>${picked.result ? html`<p>${f(picked.result)}</p>` : html`<p>You'll see how it plays out after the sim.</p>`}</div>`
      : html`<div class="cc-options">${deal.options.map((o) => html`<button type="button" class="cc-opt" data-option="${o.id}">${f(o.label)}</button>`)}</div>`}
  </article>`;
}

const SLIDER_WORDS = { threes: 'Threes', attack_rim: 'Attack the rim', post_up: 'Post ups', pass_first: 'Pass first',
  crash_boards: 'Crash the boards', gamble_defense: 'Gamble on D', physical: 'Physical' };

function signed(n) {
  return (n > 0 ? '+' : '') + n;
}

export function outcomeGains(effects = {}) {
  const gains = [];
  if (effects.points) gains.push({ tone: effects.points > 0 ? 'up' : 'down', text: signed(effects.points) + ' points' });
  for (const [k, v] of Object.entries(effects.ratings || {})) if (v) gains.push({ tone: v > 0 ? 'up' : 'down', text: signed(v) + ' ' + ratingLabel(k) });
  if (effects.fans) gains.push({ tone: effects.fans > 0 ? 'fans' : 'down', text: signed(effects.fans) + (Math.abs(effects.fans) === 1 ? ' fan' : ' fans') });
  if (effects.morale) gains.push({ tone: effects.morale > 0 ? 'up' : 'down', text: effects.morale > 0 ? 'Mood up' : 'Mood down' });
  for (const [k, v] of Object.entries(effects.sliders || {})) if (v) gains.push({ tone: 'style', text: (SLIDER_WORDS[k] || k) + (v > 0 ? ' more' : ' less') });
  for (const [k, v] of Object.entries(effects.tendencies || {})) if (v) gains.push({ tone: 'style', text: ratingLabel(k) + (v > 0 ? ' up' : ' down') });
  if (effects.team_move) gains.push({ tone: 'style', text: 'Wants a new team' });
  return gains;
}

function freshOutcomes(me) {
  const since = me.last_sim?.started_at ? new Date(me.last_sim.started_at).getTime() - 3600e3 : Date.now() - 36 * 3600e3;
  return (me.recent_cards || []).filter((d) => d.result && d.resolved_at && new Date(d.resolved_at).getTime() >= since);
}

function outcomeView(deal, me) {
  const f = filler(me);
  const r = deal.result || {};
  const picked = r.label || deal.options?.find((o) => o.id === (r.answer || deal.answer))?.label;
  const gains = outcomeGains(r.effects);
  return html`<article class="choice-card cc-outcome" aria-label="How ${f(deal.title)} played out">
    <div class="cc-top"><span class="cc-kicker"><img src="${iconUrl('star')}" alt="" width="20" height="20">How it played out</span><span class="cc-due">${r.status === 'expired' ? 'No answer, safe pick' : 'Last sim'}</span></div>
    <h3>${f(deal.title) || 'Your choice'}</h3>
    ${picked ? html`<p class="cc-picked"><span class="muted">You picked</span> <b>${f(picked)}</b></p>` : ''}
    ${r.text ? html`<p class="cc-story">${f(r.text)}</p>` : ''}
    ${gains.length ? html`<ul class="cc-gains" aria-label="What changed">${gains.map((g) => html`<li class="g-${g.tone}">${g.text}</li>`)}</ul>` : html`<p class="muted cc-none">Nothing moved this time.</p>`}
    ${r.lesson ? html`<p class="cc-lesson"><img src="${iconUrl('brain')}" alt="" width="18" height="18"><span><b>Take this with you</b>${f(r.lesson)}</span></p>` : ''}
  </article>`;
}

export function outcomesSection(ctx) {
  const done = freshOutcomes(ctx.me);
  if (!done.length) return '';
  return html`<section class="cards-wrap" aria-label="How your cards played out" id="outcomes">${done.map((d) => outcomeView(d, ctx.me))}</section>`;
}

export function cardsSection(ctx) {
  const cards = ctx.me.open_cards || [];
  if (!cards.length) return '';
  return html`<section class="cards-wrap" aria-label="Choice cards" id="cards">${cards.map((d) => cardView(d, ctx.me))}</section>`;
}

export function respecSection(ctx) {
  const until = ctx.me.player.respec_until;
  if (!until || new Date(until) <= new Date()) return '';
  const cost = ctx.data.tree.respec_cost?.[ctx.me.player.level];
  return html`<section class="respec" id="respec" role="region" aria-label="Respec">
    <div><b>Fresh start?</b> You moved up, so you can reset your skill tree until ${dateTime(until)}.
    You get your points back${cost ? raw(' and pay <b>' + cost + '</b> for the reset') : ''}.</div>
    <button type="button" class="btn small" data-respec>Reset my tree</button>
  </section>`;
}

export function declareSection(ctx) {
  if (!ctx.me.declare_open) return '';
  const on = Boolean(ctx.me.player.declare_early);
  return html`<section class="respec declare" id="declare" role="region" aria-label="Draft">
    <div><b>Enter the draft early?</b> ${on ? 'You are in. Seniors always go, and you are going with them. You can still change your mind until the offseason sim runs.' : 'The draft window is open. Go now and pro teams look at you, or stay and play another year in college.'}</div>
    <button type="button" class="btn small ${on ? 'ghost' : 'green'}" data-declare="${on ? 'no' : 'yes'}">${on ? 'Stay in college' : 'Enter the draft'}</button>
  </section>`;
}
