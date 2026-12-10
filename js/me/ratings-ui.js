import { html } from '../lib/dom.js?v=fe694eb2db';

const GROUPS = [
  ['Scoring', ['InsideScoring', 'JumpShot', '3pShot', 'FtShot']],
  ['Playmaking', ['Handling', 'Passing']],
  ['Defense', ['PerimeterDefense', 'PostDefense', 'Stealing', 'Blocking']],
  ['Rebounding', ['OReb', 'DReb']],
  ['Athletic', ['Quickness', 'Jumping', 'Strength', 'Stamina']],
];

export function previousRatings(me) {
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
