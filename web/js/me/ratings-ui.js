import { html } from '../lib/dom.js';
import { oneDecimal } from '../lib/format.js';

const GROUPS = [
  ['Scoring', ['InsideScoring', 'JumpShot', '3pShot', 'FtShot']],
  ['Playmaking', ['Handling', 'Passing']],
  ['Defense', ['PerimeterDefense', 'PostDefense', 'Stealing', 'Blocking']],
  ['Rebounding', ['OReb', 'DReb']],
  ['Athletic', ['Quickness', 'Jumping', 'Strength', 'Stamina']],
];

function previousRatings(me) {
  if (me.player.ratings_prev) return me.player.ratings_prev;
  const key = 'cv_ratings_seen_' + me.player.id;
  const sim = me.next_sim?.id ?? null;
  let seen = null;
  try { seen = JSON.parse(localStorage.getItem(key)); } catch {}
  if (seen && seen.sim === sim) return seen.prev;
  const prev = seen ? seen.ratings : null;
  localStorage.setItem(key, JSON.stringify({ sim, ratings: me.player.ratings, prev }));
  return prev;
}

export function ratingsSection(ctx) {
  const ratings = ctx.me.player.ratings || ctx.publicPlayer?.ratings;
  if (!ratings || !Object.keys(ratings).length) return '';
  const prev = previousRatings(ctx.me) || {};
  const label = Object.fromEntries(ctx.data.creator.ratings.map((r) => [r.id, r.label]));
  return html`<section class="panel" aria-labelledby="h-ratings">
    <div class="panel-title"><h2 id="h-ratings">Ratings</h2><span class="muted">Change since last sim</span></div>
    <div class="rating-groups">${GROUPS.map(([name, keys]) => html`<div class="rgroup">
      <h3>${name}</h3>
      ${keys.filter((k) => ratings[k] != null).map((k) => {
        const v = Number(ratings[k]);
        const diff = prev[k] != null ? v - Number(prev[k]) : 0;
        const tier = v >= 70 ? 'hi' : v >= 45 ? 'mid' : 'lo';
        return html`<div class="rrow"><span>${label[k] || k}</span><span class="bar ${tier}"><i style="width:${Math.min(100, Math.max(4, v))}%"></i></span>
          <b class="num">${v}</b><span class="delta ${diff > 0 ? 'up' : diff < 0 ? 'down' : ''}">${diff > 0 ? '+' + diff : diff < 0 ? diff : ''}</span></div>`;
      })}
    </div>`)}</div>
  </section>`;
}

function roleOf(pub) {
  if (pub.depth?.role) return pub.depth.role_name || pub.depth.role;
  if (typeof pub.role === 'string') return pub.role;
  const row = pub.current?.gp ? pub.current : (pub.seasons || []).slice(-1)[0];
  if (!row?.gp) return null;
  if (row.gs != null && row.gs / row.gp >= 0.5) return 'Starter';
  const mpg = Number(row.mpg || 0);
  if (mpg >= 26) return 'Starter';
  if (mpg >= 18) return '6th man';
  if (mpg >= 9) return 'Bench';
  return 'Deep bench';
}

function minutesOf(pub) {
  const row = pub.current?.gp ? pub.current : (pub.seasons || []).slice(-1)[0];
  return row?.mpg != null ? oneDecimal(row.mpg) + ' minutes a game' : null;
}

export function roleSection(ctx) {
  const pub = ctx.publicPlayer;
  if (!pub) return '';
  const role = roleOf(pub);
  const minutes = minutesOf(pub);
  const games = pub.recent_games || pub.games || pub.recent || [];
  if (!role && !minutes && !games.length) return '';
  return html`<section class="panel" aria-labelledby="h-role">
    <div class="panel-title"><h2 id="h-role">Your spot</h2>${ctx.mode === 'live' ? html`<a href="player.html?id=${encodeURIComponent(pub.id)}">Public page</a>` : ''}</div>
    ${role ? html`<div class="role-line"><span class="role-pill">${pub.depth?.spot ? pub.depth.spot + ' · ' : ''}${role}</span>${minutes ? html`<span class="muted">${minutes}</span>` : ''}</div>` : ''}
    ${games.length ? html`<h3 class="sub-h">Recent games</h3><div class="game-list">${games.slice(0, 5).map((g) => html`
      <div class="game-row"><span>${g.result ? g.result + ' ' : ''}${g.opp ? 'vs ' + g.opp : g.date || ''}</span><span class="sc">${g.line || ''}</span></div>`)}</div>` : html`<p class="muted">Your games show up here after the sim.</p>`}
  </section>`;
}
