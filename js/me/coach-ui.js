import { html } from '../lib/dom.js?v=f1078e2427';

const WORD = { ask: "Coach's ask", form: 'How you played', practice: 'Practice', drift: 'Time', new_team: 'New coach', summer: 'Summer', card: 'Choice card' };

function leanLine(trust) {
  const base = 'Coach sets the rotation from your ratings. Trust shifts your share of minutes by up to 6% either way.';
  const pct = Math.round(((trust - 50) / 50) * 6 * 10) / 10;
  const fmt = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));
  if (!pct) return `${base} At 50 it changes nothing.`;
  return `${base} At ${trust} it is ${fmt(Math.abs(pct))}% ${pct > 0 ? 'higher' : 'lower'}.`;
}

export function signed(n) {
  return n > 0 ? '+' + n : String(n);
}

export function stakes(ask) {
  const pts = ask.points ?? 3;
  const cap = ask.cap ? ` (practice tops out at ${ask.cap})` : '';
  return `Do it: ${signed(ask.hit ?? 5)} trust${cap} and ${pts} skill point${pts === 1 ? '' : 's'}. Miss it: ${signed(ask.miss ?? -3)} trust.`;
}

export function coachView(coach, depth = null) {
  if (!coach || typeof coach.trust !== 'number') return null;
  const trust = Math.max(0, Math.min(100, Math.round(coach.trust)));
  const rows = (coach.last?.rows || []).map((r) => ({ tag: WORD[String(r.reason || '').split(':')[0]] || 'Coach', text: r.text || '', amount: r.amount || 0,
    tone: r.amount > 0 ? 'up' : r.amount < 0 ? 'down' : 'flat' }));
  const ask = coach.ask?.text ? { text: coach.ask.text, practice: coach.ask.kind === 'practice', stakes: stakes(coach.ask) } : null;
  return { name: coach.name || 'Coach', trust, label: coach.label || '', lean: leanLine(trust), ask, rows,
    net: rows.reduce((sum, r) => sum + r.amount, 0) };
}

export function coachBlock(coach, depth = null) {
  const v = coachView(coach, depth);
  if (!v) return '';
  return html`<div class="coach" id="coach">
    <h3 class="sub-h">${v.name}'s trust</h3>
    <div class="co-head"><span class="co-label">${v.label}</span><span class="co-num"><b class="num">${v.trust}</b> / 100</span></div>
    <div class="co-bar" role="img" aria-label="Trust ${v.trust} out of 100"><i style="width:${v.trust}%"></i></div>
    <p class="co-lean">${v.lean}</p>
    ${v.ask ? html`<p class="co-ask-link"><a href="#coach-ask">See what ${v.name} wants this week</a></p>` : ''}
    ${v.rows.length ? html`<span class="sp-label co-last">Last sim <i class="${v.net > 0 ? 'up' : v.net < 0 ? 'down' : ''}">${signed(v.net)}</i></span>
      <ul class="co-rows">${v.rows.map((r) => html`<li><span class="co-tag">${r.tag}</span><span class="co-text">${r.text}</span><b class="num ${r.tone}">${signed(r.amount)}</b></li>`)}</ul>` : ''}
  </div>`;
}

export function coachSection(coach, depth = null) {
  const block = coachBlock(coach, depth);
  return block ? html`<section class="panel coach-panel" aria-label="Your coach">${block}</section>` : '';
}
