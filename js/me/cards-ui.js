import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { dateTime, ratingLabel } from '../lib/format.js?v=017155518b';
import { iconUrl } from './ui.js?v=08f9c71f49';
import { oneDecimal } from '../lib/format.js?v=017155518b';
import { cardDue, closedText, pickState, respecShut } from './due.js?v=6b138427d7';
import { statusFacts } from './status-ui.js?v=1b477f7190';

const many = (n, word) => n + ' ' + word + (n === 1 ? '' : 's');

/** Card text with every {slot} filled from his real numbers. A slot nobody can fill swaps in the fallback line. */
export function cardWords(ctx) {
  const { me, publicPlayer: pub, teams } = ctx;
  const w = { name: me.player.first_name, coach: pub?.coach?.name || 'Coach', team: 'the other team', rival: 'your rival', city: pub?.hometown || 'your hometown' };
  let f = null;
  try { f = statusFacts(ctx); } catch { f = null; }
  const g = f?.last;
  if (g) {
    const t = teams?.[g.opp];
    w.opp = t ? t.city + ' ' + t.nickname : g.opp;
    w.team = w.opp;
    if (g.min != null) w.minutes = many(g.min, 'minute');
    if (g.pts != null) Object.assign(w, { points: many(g.pts, 'point'), rebounds: many(g.reb, 'rebound'), assists: many(g.ast, 'assist'),
      line: `${many(g.pts, 'point')}, ${many(g.reb, 'rebound')} and ${many(g.ast, 'assist')}` });
  }
  const mpg = f?.spot?.mpg;
  if (mpg) Object.assign(w, { mpg: oneDecimal(mpg) + ' minutes a game', usual_minutes: many(Math.round(mpg), 'minute') });
  if (f?.spot?.rankText) w.rank = f.spot.rankText;
  if (f?.simMin != null) Object.assign(w, { sim_minutes: many(Math.round(f.simMin), 'minute'), games: many(f.simGames, 'game') });
  return w;
}

export function filler(words) {
  return (text, fallback = '') => {
    const out = String(text || '').replace(/\{(\w+)\}/g, (all, k) => words[k] ?? all);
    return /\{\w+\}/.test(out) ? fallback : out;
  };
}

/** Before the pick: which rating boosts would turn into a mood lift, from the engine's card budget (card_room). */
export function capPreview(budget, options = []) {
  const room = budget?.room;
  const out = { options: {}, note: '' };
  if (!room || typeof room !== 'object') return out;
  let known = false;
  for (const o of options || []) {
    if (o?.effects) known = true;
    const shut = Object.entries(o?.effects?.ratings || {}).filter(([k, v]) => v > 0 && room[k] === false);
    if (shut.length) out.options[o.id] = 'Mood lift instead of ' + shut.map(([k, v]) => signed(v) + ' ' + ratingLabel(k)).join(', ');
  }
  const open = Object.keys(room).filter((k) => room[k] === true);
  const full = Object.keys(room).filter((k) => room[k] === false);
  if (known || !full.length) return out;
  const list = (ks) => ks.map((k) => ratingLabel(k)).join(', ');
  out.note = !open.length ? 'Your card rating boosts are used up this season. A rating on this card turns into a mood lift.'
    : open.length <= full.length ? `Card rating boosts left this season only fit ${list(open)}. Any other rating turns into a mood lift.`
      : `No card rating boosts left this season for ${list(full)}. Those turn into a mood lift.`;
  return out;
}

/** The season's card budget. Pages exported before it had its own field carry it in the coach block. */
export const cardBudget = (pub) => pub?.card_room || pub?.coach?.card_room;

function cardView(deal, ctx) {
  const f = filler(cardWords(ctx));
  const due = cardDue(deal, ctx.me);
  const picked = deal.options.find((o) => o.id === deal.answer);
  const cap = picked ? { options: {}, note: '' } : capPreview(cardBudget(ctx.publicPlayer), deal.options);
  return html`<article class="choice-card" data-deal="${deal.id}">
    <div class="cc-top"><span class="cc-kicker"><img src="${iconUrl('megaphone')}" alt="" width="20" height="20">Choice card</span><span class="cc-due ${due.tonight && !picked ? 'soon' : ''}">${picked ? 'Locked in' : due.state === 'paused' ? 'Paused' : due.text}</span></div>
    <h3 id="card-q-${deal.id}">${f(deal.title, 'Something came up')}</h3>
    <p class="cc-body">${f(deal.body, 'Your last game has people talking, and they want to know how you will handle it.')}</p>
    ${picked
      ? html`<div class="cc-result"><span class="muted">You picked</span><b>${f(picked.label, 'Your answer')}</b>${picked.result && f(picked.result) ? html`<p>${f(picked.result)}</p>` : html`<p>You'll see how it plays out after the sim.</p>`}</div>`
      : due.expired ? html`<p class="cc-safe">Time ran out on this one, so it takes the safe pick. You'll see how it went after the sim.</p>`
      : html`<div class="cc-options" role="group" aria-labelledby="card-q-${deal.id}">${deal.options.map((o, i) => html`<button type="button" class="cc-opt" data-option="${o.id}" ${due.open ? '' : raw('disabled')}>${f(o.label, 'Option ' + 'ABCD'[i])}${cap.options[o.id] ? html` <small class="muted cc-cap">${cap.options[o.id]}</small>` : ''}</button>`)}</div>
        ${cap.note ? html`<p class="cc-safe cc-cap">${cap.note}</p>` : ''}<p class="cc-safe">${due.open ? 'No answer by then takes the safe pick.' : closedText(ctx.me, due.state)}</p>`}
  </article>`;
}

const SLIDER_WORDS = { threes: 'Threes', attack_rim: 'Attack the rim', post_up: 'Post ups', pass_first: 'Pass first',
  crash_boards: 'Crash the boards', gamble_defense: 'Gamble on D', physical: 'Physical' };

function signed(n) {
  return (n > 0 ? '+' : '') + n;
}

export function outcomeGains(effects = {}) {
  const gains = [];
  if (effects.points) gains.push({ tone: effects.points > 0 ? 'up' : 'down', text: signed(effects.points) + ' skill points' });
  for (const [k, v] of Object.entries(effects.ratings || {})) if (v) gains.push({ tone: v > 0 ? 'up' : 'down', text: signed(v) + ' ' + ratingLabel(k) });
  if (effects.fans) gains.push({ tone: effects.fans > 0 ? 'fans' : 'down', text: signed(effects.fans) + (Math.abs(effects.fans) === 1 ? ' fan' : ' fans') });
  const capped = Object.entries(effects.capped || {}).filter(([, v]) => v > 0);
  for (const [k, v] of capped) gains.push({ tone: 'cap', text: ratingLabel(k) + ' hit its season limit. You got ' + signed(v) + ' mood instead.' });
  const mood = (effects.morale || 0) - capped.reduce((sum, [, v]) => sum + v, 0);
  if (mood) gains.push({ tone: mood > 0 ? 'up' : 'down', text: mood > 0 ? 'Mood up' : 'Mood down' });
  if (effects.trust) gains.push({ tone: effects.trust > 0 ? 'up' : 'down', text: signed(effects.trust) + " coach's trust" });
  for (const [k, v] of Object.entries(effects.sliders || {})) if (v) gains.push({ tone: 'style', text: (SLIDER_WORDS[k] || k) + (v > 0 ? ' more' : ' less') });
  for (const [k, v] of Object.entries(effects.tendencies || {})) if (v) gains.push({ tone: 'style', text: ratingLabel(k) + (v > 0 ? ' up' : ' down') });
  if (effects.team_move) gains.push({ tone: 'style', text: 'Wants a new team' });
  return gains;
}

function freshOutcomes(me) {
  const since = me.last_sim?.started_at ? new Date(me.last_sim.started_at).getTime() - 3600e3 : Date.now() - 36 * 3600e3;
  return (me.recent_cards || []).filter((d) => d.result && d.resolved_at && new Date(d.resolved_at).getTime() >= since);
}

function outcomeView(deal, ctx) {
  const f = filler(cardWords(ctx));
  const r = deal.result || {};
  const picked = r.label || deal.options?.find((o) => o.id === (r.answer || deal.answer))?.label;
  const gains = outcomeGains(r.effects);
  return html`<article class="choice-card cc-outcome" aria-label="How ${f(deal.title, 'your card')} played out">
    <div class="cc-top"><span class="cc-kicker"><img src="${iconUrl('star')}" alt="" width="20" height="20">How it played out</span><span class="cc-due">${r.status === 'expired' ? 'No answer, safe pick' : 'Last sim'}</span></div>
    <h3>${f(deal.title) || 'Your choice'}</h3>
    ${picked ? html`<p class="cc-picked"><span class="muted">You picked</span> <b>${f(picked, 'your answer')}</b></p>` : ''}
    ${r.text ? html`<p class="cc-story">${f(r.text)}</p>` : ''}
    ${gains.length ? html`<ul class="cc-gains" aria-label="What changed">${gains.map((g) => html`<li class="g-${g.tone}">${g.text}</li>`)}</ul>` : html`<p class="muted cc-none">Nothing moved this time.</p>`}
    ${r.lesson ? html`<p class="cc-lesson"><img src="${iconUrl('brain')}" alt="" width="18" height="18"><span><b>Take this with you</b>${f(r.lesson)}</span></p>` : ''}
  </article>`;
}

export function outcomesSection(ctx) {
  const done = freshOutcomes(ctx.me);
  if (!done.length) return '';
  return html`<section class="cards-wrap" aria-label="How your cards played out" id="outcomes">${done.map((d) => outcomeView(d, ctx))}</section>`;
}

export function cardsSection(ctx) {
  const cards = ctx.me.open_cards || [];
  if (!cards.length) return '';
  return html`<section class="cards-wrap" aria-label="Choice cards" id="cards">${cards.map((d) => cardView(d, ctx))}</section>`;
}

export function respecSection(ctx) {
  const until = ctx.me.player.respec_until;
  const shut = respecShut(ctx.me);
  if (shut === 'The reset window has closed.') return '';
  const cost = ctx.data.tree.respec_cost?.[ctx.me.player.level];
  return html`<section class="respec" id="respec" role="region" aria-label="Respec">
    <div><b>Fresh start?</b> You moved up, so you can reset your skill tree until ${dateTime(until)}.
    You get your points back${cost ? raw(' and pay <b>' + cost + '</b> for the reset') : ''}.${shut ? html` <span class="muted">${shut}</span>` : ''}</div>
    <button type="button" class="btn small" data-respec ${shut ? raw('disabled') : ''}>Reset my tree</button>
  </section>`;
}

// declare_open is the window when the page loaded. The sim state is read again on every redraw, like the database does.
/** Why the draft call is closed, or ''. It goes through the offseason sim's lock. */
export function declareWhy(me, going = !me.player.declare_early) {
  return closedText(me, me.next_sim?.kind === 'offseason' ? pickState(me) : 'paused')
    || (going && me.can_declare === false ? 'You can enter the draft early from your second college season.' : '');
}

export function declareSection(ctx) {
  const me = ctx.me;
  if (!me.declare_open) return '';
  const on = Boolean(me.player.declare_early);
  const why = declareWhy(me, !on);
  return html`<section class="respec declare" id="declare" role="region" aria-label="Draft">
    <div><b>Enter the draft early?</b> ${on ? 'You are in. Seniors always go, and you are going with them. You can still change your mind until the offseason sim runs.' : why ? '' : 'The draft window is open. Go now and pro teams look at you, or stay and play another year in college.'}${why ? html` <span class="muted">${why}</span>` : ''}</div>
    <button type="button" class="btn small ${on ? 'ghost' : 'green'}" data-declare="${on ? 'no' : 'yes'}" ${why ? raw('disabled') : ''}>${on ? 'Stay in college' : 'Enter the draft'}</button>
  </section>`;
}
