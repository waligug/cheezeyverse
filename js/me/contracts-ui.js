import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { lockLine, pickState } from './due.js?v=6b138427d7';
import { money } from '../lib/format.js?v=017155518b';

function crest(team, id) {
  return html`<span class="crest" style="--tc:${team.color || 'var(--pro)'}" aria-hidden="true">${(team.abbrev || id || '').slice(0, 3)}</span>`;
}

export function teamFull(ctx, id) {
  const t = ctx.teams?.[id];
  return t?.city ? t.city + ' ' + t.nickname : id;
}

function offerCard(o, ctx, best, shut = '') {
  const team = ctx.teams?.[o.team] || {};
  const mine = o.status === 'picked';
  const home = o.team === ctx.me.player.team;
  return html`<article class="offer-card deal ${mine ? 'mine' : ''}" style="--tc:${team.color || 'var(--pro)'}">
    <div class="oc-band">${crest(team, o.team)}${mine ? html`<span class="oc-flag">Your pick</span>` : ''}</div>
    <div class="oc-body">
      <p class="oc-div">Pro${home ? ' · Your team' : ''}</p>
      <h3 class="oc-name"><span>${team.city || o.team}</span>${team.nickname || ''}</h3>
      ${o.salary === best ? html`<span class="oc-role role-starter">Top money</span>` : ''}
      <dl class="oc-facts">
        <div><dt>Per year</dt><dd class="num">${money(o.salary)}</dd></div>
        <div><dt>Length</dt><dd class="num">${o.years} ${o.years === 1 ? 'year' : 'years'}</dd></div>
        <div><dt>Total</dt><dd class="num">${money(o.salary * o.years)}</dd></div>
        <div><dt>Starts</dt><dd class="num">${o.season + 1}</dd></div>
      </dl>
    </div>
    <div class="oc-foot">${mine
      ? html`<span class="oc-done">Signing here</span>`
      : html`<button type="button" class="btn ${home ? 'green' : ''}" data-contract="${o.id}" data-team="${teamFull(ctx, o.team)}" ${shut ? raw('disabled') : ''}>${home ? 'Re-sign' : 'Sign here'}</button>`}</div>
  </article>`;
}

/** This season's offers only. An old pick next to a new offer would hide the choice he still has to make. */
export function activeContracts(me) {
  const offers = me.contract_offers || [];
  if (!offers.length) return [];
  const season = me.next_sim?.season ?? Math.max(...offers.map((o) => o.season));
  return offers.filter((o) => o.season === season);
}

export function contractSection(ctx) {
  const offers = activeContracts(ctx.me);
  if (!offers.length || ctx.me.player.level !== 'pro') return '';
  const picked = offers.find((o) => o.status === 'picked');
  const best = Math.max(...offers.map((o) => o.salary));
  const shut = lockLine(pickState(ctx.me), ctx.me);
  return html`<section class="panel college" aria-labelledby="h-deals" id="contracts">
    <div class="panel-title"><h2 id="h-deals">Contract offers</h2><span class="muted">${offers.length} ${offers.length === 1 ? 'team' : 'teams'}</span></div>
    <p class="college-sub">${picked ? html`You're set to sign with <b>${teamFull(ctx, picked.team)}</b>. You can still switch until free agency runs.` : 'Your deal is up. Pick where you sign next. No pick means you take the best money.'}</p>
    ${shut ? html`<p class="college-sub">${shut}</p>` : ''}
    <div class="offer-row">${offers.map((o) => offerCard(o, ctx, best, shut))}</div>
  </section>`;
}
