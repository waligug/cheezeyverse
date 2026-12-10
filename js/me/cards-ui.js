import { html, raw } from '../lib/dom.js?v=fe694eb2db';
import { dateTime } from '../lib/format.js?v=c6f852f87c';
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
