import { html, mount, whenNear } from '../lib/dom.js?v=f1078e2427';
import { oneDecimal, pct, teamAbbr } from '../lib/format.js?v=017155518b';
import { overallRankOf } from '../lib/friend-filter.js?v=c4db9f2922';
import { mountSprite } from '../lib/avatar-slot.js?v=ab74a8b180';

const MAIN = [['pts', 'PTS', 'points'], ['reb', 'REB', 'rebounds'], ['ast', 'AST', 'assists'], ['min', 'MIN', 'minutes']];
const ordinal = (n) => n + (n % 100 >= 11 && n % 100 <= 13 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

export function statValue(row, key, mode) {
  if (!row.gp) return null;
  return mode === 'pg' ? row[key] / row.gp : row[key];
}

/** League rank for each headline stat, among everyone who played. */
export function friendRanks(friend, rows, mode) {
  const played = rows.filter((r) => r.gp > 0);
  return Object.fromEntries(MAIN.map(([key]) => [key, friend.gp ? overallRankOf(friend, played, (r) => statValue(r, key, mode)) : null]));
}

function card(f, i, { rows, mode, teams, total }) {
  const ranks = friendRanks(f, rows, mode);
  const shoot = (made, att, label) => (f[att] ? label + ' ' + pct(f[made] / f[att]) : '');
  const extra = [shoot('fgm', 'fga', 'FG'), shoot('tpm', 'tpa', '3P'), 'STL ' + oneDecimal(statValue(f, 'stl', mode)), 'BLK ' + oneDecimal(statValue(f, 'blk', mode))].filter(Boolean);
  return html`<article class="fc">
    <div class="fc-head"><span class="fc-av" data-fc="${i}"></span>
      <div class="fc-id"><a class="fc-name" href="player.html?id=${encodeURIComponent(f.id)}">${f.name}</a>
      <span class="fc-meta">${teamAbbr(teams, f.team)} <span class="dotsep"></span> ${f.pos} <span class="dotsep"></span> ${f.gp} ${f.gp === 1 ? 'game' : 'games'}</span></div></div>
    ${f.gp ? html`<dl class="fc-stats">${MAIN.map(([key, label, long]) => html`<div class="${ranks[key] && ranks[key] <= 10 ? 'hot' : ''}">
      <dt>${label}</dt><dd><b>${mode === 'pg' ? oneDecimal(statValue(f, key, mode)) : Math.round(f[key]).toLocaleString()}</b>
      <small>${ranks[key] ? html`<span aria-hidden="true">#${ranks[key]}</span><span class="sr-only">${ordinal(ranks[key])} of ${total} in ${long}</span>` : '-'}</small></dd></div>`)}</dl>
      <p class="fc-more">${extra.join('  ·  ')}</p>`
    : html`<p class="fc-wait">No games in this league yet. The first stat line lands after their first game.</p>`}
  </article>`;
}

export function friendCards(host, { rows, friends, mode, teams, avatars = new Map() }) {
  const total = rows.filter((r) => r.gp > 0).length;
  mount(host, html`<div class="fc-grid">${friends.map((f, i) => card(f, i, { rows, mode, teams, total }))}</div>`);
  host.querySelectorAll('[data-fc]').forEach((node) => {
    const f = friends[Number(node.dataset.fc)];
    whenNear(node, () => { if (node.isConnected) mountSprite(node, avatars.get(f.id) || null, { size: 52, crop: 'bust', seed: f.name, name: f.name }); });
  });
}
