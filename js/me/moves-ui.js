import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { lockLine, moveState } from './due.js?v=6b138427d7';
import { teamFull } from './contracts-ui.js?v=b4795760a3';

const ASK = { prep: 'Ask to transfer', college: 'Enter the portal', pro: 'Request a trade' };
const STATUS = { open: 'Asked', offered: 'Offers in', moved: 'Moved', stayed: 'Stayed', withdrawn: 'Pulled' };
const WORD = { transfer: 'a transfer', portal: 'the portal', trade: 'a trade' };
const DENIED = {
  no_offers: 'Nobody had a spot where you would play more. You stay put.',
  no_deal: 'No team bit this time. You stay put, and you get a fresh ask every season.',
  no_fit: 'The deal fell apart. Money or roster, take your pick.',
  no_pick: 'You never picked a team, so you stayed.',
  no_seat: 'Every team you liked filled up first.',
  too_late: 'You asked too late for offers this year.',
  moved_on: 'You already moved on, so this one closed.',
};

export function moveCost(move) {
  const c = move?.cost || {};
  return { fans: c.fans ?? 30, mood: c.mood ?? 3 };
}

export function costLine(move) {
  const c = moveCost(move);
  return `It costs ${c.fans} fans and ${c.mood} mood. No points.`;
}

export function currentRequest(me) {
  const req = me.move?.request;
  const season = me.next_sim?.season;
  if (!req) return null;
  return season == null || req.season === season ? req : null;
}

// The database takes an ask only before a regular season or playoff sim.
const askSeason = (me) => !me.next_sim?.kind || ['regular', 'playoff'].includes(me.next_sim.kind);

// A finished ask from last season stays up through the first sim of the new one, so he learns why he moved or stayed.
export function lastOutcome(me) {
  const req = me.move?.request;
  const season = me.next_sim?.season;
  if (!req || season == null || req.season !== season - 1 || !['moved', 'stayed', 'withdrawn'].includes(req.status)) return null;
  const last = me.last_sim;
  const early = !last || last.season < season || (last.season === season && (last.kind === 'preseason' || Number(last.number || 0) <= 1));
  return early ? req : null;
}

export function movePending(me) {
  const req = currentRequest(me);
  return req?.status === 'offered' && req.kind !== 'trade' && !req.pick;
}

function meter(watch) {
  const need = watch.need || 3;
  const buried = Math.min(need, watch.buried || 0);
  const pips = Array.from({ length: need }, (_, i) => html`<i class="${i < buried ? 'on' : ''}"></i>`);
  const rank = watch.rank ? `No. ${watch.rank} in minutes` : 'No minutes yet';
  const mpg = watch.mpg != null ? `, ${Number(watch.mpg).toFixed(1)} a game` : '';
  return html`<div class="mv-meter" role="img" aria-label="Outside the rotation ${buried} of ${need} sims">
    <span class="mv-pips">${pips}</span>
    <span class="mv-count"><b>Outside the rotation ${buried} of ${need} sims</b><small>${rank}${mpg}</small></span>
  </div>`;
}

function offerCard(o, ctx, req) {
  const team = ctx.teams?.[o.team] || {};
  const d = o.details || {};
  const trade = req.kind === 'trade';
  const mine = !trade && o.status === 'picked';
  const pals = (d.friends || []).length ? 'Friends here: ' + d.friends.join(', ') : 'No friends here yet';
  const ranks = ['', '1', '2', '3'];
  const dis = lockLine(moveState(ctx.me), ctx.me) ? raw('disabled') : '';
  const action = trade
    ? html`<label class="mv-rank">Rank <select data-move-rank="${o.id}" aria-label="Rank ${teamFull(ctx, o.team)}" ${dis}>${ranks.map((r) => html`<option value="${r}" ${String(o.rank ?? '') === r ? 'selected' : ''}>${r ? r + (r === '1' ? 'st' : r === '2' ? 'nd' : 'rd') : 'No rank'}</option>`)}</select></label>`
    : mine ? html`<span class="oc-done">Your pick</span>`
      : html`<button type="button" class="btn green" data-move-pick="${o.id}" data-team="${teamFull(ctx, o.team)}" ${dis}>Pick</button>`;
  return html`<article class="offer-card ${mine ? 'mine' : ''}" style="--tc:${team.color || 'var(--sky-6)'}">
    <div class="oc-band"><span class="crest" style="--tc:${team.color || 'var(--sky-6)'}" aria-hidden="true">${(team.abbrev || o.team || '').slice(0, 3)}</span>${mine ? html`<span class="oc-flag">Your pick</span>` : ''}</div>
    <div class="oc-body">
      <h3 class="oc-name"><span>${team.city || o.team}</span>${team.nickname || ''}</h3>
      ${d.would_be ? html`<span class="oc-role role-starter">Would be No. ${d.would_be}</span>` : ''}
      <dl class="oc-facts">
        <div><dt>Depth now</dt><dd class="num">${d.now ? 'No. ' + d.now : '?'}</dd></div>
        <div><dt>Depth there</dt><dd class="num">${d.would_be ? 'No. ' + d.would_be : '?'}</dd></div>
      </dl>
      <p class="mv-pals">${pals}</p>
    </div>
    <div class="oc-foot">${action}</div>
  </article>`;
}

function body(ctx, move, req) {
  const p = ctx.me.player;
  const dis = lockLine(moveState(ctx.me), ctx.me) ? raw('disabled') : '';
  if (!req) {
    if (!move.eligible) return html`<p class="mv-note">Three healthy sims under 14 a game, while you sit outside the top 8 in minutes, opens the door. Playing your way in works too.</p>`;
    if (!askSeason(ctx.me)) return html`<p class="mv-note">You can ask during the season. Moves happen in the offseason.</p>`;
    return html`<p class="mv-note">You have been buried long enough to ask out. You get a roster spot somewhere new, not minutes. Those you still earn.</p>
      <div class="mv-ask"><button type="button" class="btn" data-move-ask ${dis}>${ASK[p.level] || 'Ask to move'}</button><small>${costLine(move)} Once a season.</small></div>`;
  }
  const offers = move.offers || [];
  if (req.status === 'open') {
    return html`<p class="mv-note">You asked for ${WORD[req.kind] || 'a move'}. Offers show up after the playoffs and it all happens in the offseason. Keep playing hard. Scouts watch the bench too.</p>
      <div class="mv-ask"><button type="button" class="btn ghost" data-move-withdraw ${dis}>Pull the request</button><small>No refund on the fans or mood.</small></div>`;
  }
  if (req.status === 'offered') {
    const sub = req.kind === 'trade'
      ? 'These teams are interested. Rank the ones you like. In the offseason there is a 60% shot a deal gets done, and your top team that can make it work gets you.'
      : req.pick ? 'Locked in. You can switch until the offseason sim runs.' : 'Pick one before the offseason sim. No pick means you stay and the cost stands.';
    return html`<p class="mv-note">${sub}</p>
      <div class="offer-row">${offers.map((o) => offerCard(o, ctx, req))}</div>
      <div class="mv-ask"><button type="button" class="btn ghost" data-move-withdraw ${dis}>Pull the request</button><small>No refund.</small></div>`;
  }
  return outcome(ctx, req);
}

function outcome(ctx, req, kicker = '') {
  const k = kicker ? html`<b>${kicker}</b> ` : '';
  if (req.status === 'moved') {
    const r = req.result || {};
    return html`<p class="mv-note mv-good">${k}Done. You are on ${teamFull(ctx, r.to || ctx.me.player.team)} now${r.would_be ? html`, projected No. ${r.would_be} on the depth chart` : ''}. The minutes are yours to earn.</p>`;
  }
  if (req.status === 'withdrawn') return html`<p class="mv-note">${k}You pulled your request. You can ask again ${kicker ? 'this' : 'next'} season.</p>`;
  return html`<p class="mv-note">${k}${DENIED[req.result?.reason] || 'No move this time. You stay put.'}</p>`;
}

export function minutesSection(ctx) {
  const move = ctx.me.move;
  if (ctx.me.player.status !== 'active') return '';
  if (move?.failed) {
    return html`<section class="panel minutes" aria-labelledby="h-minutes" id="minutes" role="alert">
    <div class="panel-title"><h2 id="h-minutes">Minutes</h2></div>
    <p class="mv-note">Your minutes and any transfer news did not load.</p>
    <div class="mv-ask"><button type="button" class="btn ghost" data-move-retry>Try again</button></div></section>`;
  }
  if (!move?.enabled) return '';
  const req = currentRequest(ctx.me);
  const past = req ? null : lastOutcome(ctx.me);
  const shut = lockLine(moveState(ctx.me), ctx.me);
  if (!req && !past && !move.eligible && !(move.watch?.buried > 0)) return '';
  return html`<section class="panel minutes" aria-labelledby="h-minutes" id="minutes">
    <div class="panel-title"><h2 id="h-minutes">Minutes</h2><span class="muted">${req ? STATUS[req.status] || 'Asked' : past ? 'Last offseason: ' + STATUS[past.status] : 'This season'}</span></div>
    ${past ? outcome(ctx, past, 'Last offseason.') : ''}
    ${meter(move.watch || {})}
    ${body(ctx, move, req)}
    ${shut && (req ? ['open', 'offered'].includes(req.status) : move.eligible && askSeason(ctx.me)) ? html`<p class="mv-note">${shut}</p>` : ''}
  </section>`;
}

export function rankedOffers(root) {
  return [...root.querySelectorAll('[data-move-rank]')]
    .map((s) => ({ id: Number(s.dataset.moveRank), rank: Number(s.value) || 0 }))
    .filter((r) => r.rank)
    .sort((a, b) => a.rank - b.rank || a.id - b.id)
    .map((r) => r.id);
}
