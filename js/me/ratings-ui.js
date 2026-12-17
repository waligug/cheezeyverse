import { html } from '../lib/dom.js?v=f1078e2427';
import { weakLinks } from './spend-ui.js?v=709882ffed';
import { ratingProgressBlock } from './progress-ui.js?v=3c8da02883';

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
  try { localStorage.setItem(key, JSON.stringify({ sim, ratings: me.player.ratings, prev })); } catch { /* storage blocked */ }
  return prev;
}

const LEFT_GROUPS = [GROUPS[0], GROUPS[2]];
const RIGHT_GROUPS = [GROUPS[1], GROUPS[3], GROUPS[4]];

export function ratingsSection(ctx) {
  const ratings = ctx.me.player.ratings || ctx.publicPlayer?.ratings;
  if (!ratings || !Object.keys(ratings).length) return '';
  const hasSimSnap = Boolean(ctx.me.player.ratings_prev);
  const prevRaw = previousRatings(ctx.me);
  const prev = prevRaw || {};
  const label = Object.fromEntries(ctx.data.creator.ratings.map((r) => [r.id, r.label]));
  const boost = ctx.index && ctx.me.player.ratings ? new Map(weakLinks(ctx.me, ctx.index).map((w) => [w.key, w.node])) : new Map();
  const hasChanges = GROUPS.some(([, keys]) => keys.some((k) => ratings[k] != null && prev[k] != null && Number(ratings[k]) !== Number(prev[k])));
  const sub = hasSimSnap ? (hasChanges ? 'Change since last sim' : 'No rating changes last sim')
    : prevRaw ? 'Change since your last visit' : '';
  const showProgress = ctx.flags?.progress_view_v1 === true;
  const training = showProgress ? ctx.me.player.owner_progress?.training : null;
  const byId = new Map((training?.rows || []).map((r) => [r.id, r]));
  const renderGroup = ([name, keys]) => html`<div class="rgroup">
      <h3>${name}</h3>
      ${keys.filter((k) => ratings[k] != null).map((k) => {
        const v = Number(ratings[k]);
        const diff = prev[k] != null ? v - Number(prev[k]) : 0;
        const tier = v >= 70 ? 'hi' : v >= 45 ? 'mid' : 'lo';
        return html`<div class="rrow"><span>${label[k] || k}</span><span class="bar ${tier}"><i style="width:${Math.min(100, Math.max(4, v))}%"></i></span>
          <b class="num">${v}</b><span class="delta ${diff > 0 ? 'up' : diff < 0 ? 'down' : ''}">${diff > 0 ? '+' + diff : diff < 0 ? diff : ''}</span>
          ${boost.has(k) ? html`<button type="button" class="r-boost" data-boost="${boost.get(k).id}" aria-label="Find a skill that raises ${label[k] || k}">Boost</button>` : ''}</div>
          ${showProgress && byId.has(k) ? ratingProgressBlock(byId.get(k)) : ''}`;
      })}
    </div>`;
  if (!showProgress) {
    return html`<section class="panel ratings-panel" aria-labelledby="h-ratings" id="ratings">
    <div class="panel-title"><h2 id="h-ratings">Ratings</h2>${sub ? html`<span class="muted">${sub}</span>` : ''}</div>
    <div class="rating-groups">${GROUPS.map(renderGroup)}</div>
  </section>`;
  }
  return html`<section class="panel ratings-panel" aria-labelledby="h-ratings" id="ratings">
    <div class="panel-title"><h2 id="h-ratings">Ratings</h2>${sub ? html`<span class="muted">${sub}</span>` : ''}</div>
    ${!byId.size ? html`<p class="pr-week-note muted">Your next practice will show here.</p>` : ''}
    <div class="pr-rating-cols">
      <div class="pr-rating-col">${LEFT_GROUPS.map(renderGroup)}</div>
      <div class="pr-rating-col">${RIGHT_GROUPS.map(renderGroup)}</div>
    </div>
  </section>`;
}
