import { html } from '../lib/dom.js?v=f1078e2427';
import { ratingLabel } from '../lib/format.js?v=017155518b';
import { BIG_KINDS, closesFor, nodeState } from './rules.js?v=a92b5e133b';
import { iconUrl, nodeIcon } from './ui.js?v=08f9c71f49';
import { simName } from './due.js?v=6b138427d7';

const STYLE = { threes: 'Threes', attack_rim: 'Attack the rim', post_up: 'Post ups', pass_first: 'Pass first',
  crash_boards: 'Crash the boards', gamble_defense: 'Gamble on D', physical: 'Physical' };

/** What a skill does to him, in his own numbers: "+1 Stamina, 50 to 51". */
export function effectText(node, ratings = {}) {
  const fx = node.effects || {};
  const moves = Object.entries(fx.ratings || {}).filter(([, v]) => v);
  if (moves.length) {
    return moves.map(([k, v]) => {
      const now = ratings[k];
      return `${v > 0 ? '+' : ''}${v} ${ratingLabel(k)}${now != null ? `, ${now} to ${now + v}` : ''}`;
    }).join(' · ');
  }
  if (fx.points_per_sim) return `+${fx.points_per_sim} skill point${fx.points_per_sim === 1 ? '' : 's'} every sim`;
  if (fx.training_bonus) return 'Training sticks a little better';
  const pot = Object.keys(fx.potentials || {});
  if (pot.length) return 'Raises your ' + ratingLabel(pot[0].replace(/^Pot/, '').replace('Inside', 'InsideScoring')) + ' ceiling';
  const style = Object.keys(fx.slider_range || {})[0];
  if (style) return 'Opens more ' + (STYLE[style] || style) + ' in How you play';
  return node.text || '';
}

function score(node, ratings) {
  const fx = node.effects || {};
  let s = 0;
  for (const [k, v] of Object.entries(fx.ratings || {})) s += v * Math.max(4, 75 - (ratings[k] ?? 50));
  for (const v of Object.values(fx.potentials || {})) s += v * 2;
  if (fx.points_per_sim) s += 30;
  if (fx.training_bonus) s += 20;
  return (s || 5) / Math.max(1, node.cost);
}

/** The best skills he can take right now. Big picks that close other doors are left to the tree. */
export function bestBuys(me, index, n = 3) {
  const owned = new Set(me.nodes || []);
  const ratings = me.player.ratings || {};
  const open = index.tree.nodes.map((node) => ({ node, st: nodeState(node, me.player, owned, index) }))
    .filter(({ node, st }) => st.state === 'buyable' && !BIG_KINDS.has(node.kind) && !closesFor(node, owned, index).length);
  return open.sort((a, b) => score(b.node, ratings) - score(a.node, ratings) || a.node.id.localeCompare(b.node.id)).slice(0, n)
    .map(({ node, st }) => ({ node, cost: st.cost ?? node.cost, effect: effectText(node, ratings) }));
}

function cheapestLater(me, index) {
  const owned = new Set(me.nodes || []);
  return index.tree.nodes.map((node) => ({ node, st: nodeState(node, me.player, owned, index) }))
    .filter(({ st }) => st.state === 'expensive').sort((a, b) => a.st.cost - b.st.cost)[0] || null;
}

export function spendBlock(ctx) {
  const pts = ctx.me.player.points ?? 0;
  const buys = bestBuys(ctx.me, ctx.index);
  const next = buys.length ? null : cheapestLater(ctx.me, ctx.index);
  return html`<div class="spend" id="spend">
    ${ctx.lastBuy ? html`<p class="spend-done">${ctx.lastBuy}</p>` : ''}
    <div class="spend-head"><span class="spend-bal"><b class="num">${pts}</b> skill points</span>
      <span class="spend-note">${buys.length ? 'Best buys right now.' + (ctx.lastBuy ? '' : ' They kick in at ' + simName(ctx.me) + '.') : 'Nothing you can take right now.'}</span></div>
    ${buys.length ? html`<ul class="spend-list">${buys.map((b) => html`<li><button type="button" class="spend-item" data-node="${b.node.id}">
        <span class="spend-ic"><img src="${iconUrl(nodeIcon(b.node))}" alt="" width="28" height="28"></span>
        <span class="spend-txt"><b>${b.node.name}</b><small>${b.effect}</small></span>
        <span class="spend-cost"><b class="num">${b.cost}</b>skill points</span></button></li>`)}</ul>`
      : next ? html`<p class="spend-later">Next up: <b>${next.node.name}</b> for ${next.st.cost}. You need ${next.st.cost - pts} more.</p>` : ''}
  </div>`;
}

const RANK = { buyable: 0, expensive: 1, locked: 2 };

/** The skill that raises this rating soonest, for the "Boost" links next to weak ratings. */
export function nodeFor(key, me, index) {
  const owned = new Set(me.nodes || []);
  const mine = (n) => (n.path === 'core' || n.path === me.player.path ? 0 : 1);
  return index.tree.nodes.filter((n) => n.effects?.ratings?.[key] > 0)
    .map((node) => ({ node, st: nodeState(node, me.player, owned, index) }))
    .filter(({ st }) => st.state in RANK)
    .sort((a, b) => RANK[a.st.state] - RANK[b.st.state] || mine(a.node) - mine(b.node) || BIG_KINDS.has(a.node.kind) - BIG_KINDS.has(b.node.kind) || a.st.cost - b.st.cost)[0]?.node || null;
}

export function weakLinks(me, index, n = 3) {
  const r = me.player.ratings || {};
  return Object.keys(r).filter((k) => !['3pUsage', 'Fouling'].includes(k)).sort((a, b) => r[a] - r[b])
    .map((k) => ({ key: k, node: nodeFor(k, me, index) })).filter((x) => x.node).slice(0, n);
}
