import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=1c847fcb15';
import { LEVELS, levelBadge, teamName } from './lib/format.js?v=33de6c4aba';
import { mountAvatar } from './lib/avatar-slot.js?v=8857675254';
import { friendsOnly, mountFriendToggle, setFriendsOnly } from './lib/friend-filter.js?v=0df6534881';

const app = document.getElementById('app');
initShell('players.html');
const LIMIT = 60;

function card(p, teams) {
  return html`<a class="player-tile ${p.friend ? 'is-friend' : ''}" href="player.html?id=${encodeURIComponent(p.id)}">
    <span data-avatar="${p.id}"></span>
    <div class="grow"><div class="name">${p.name}</div>
    <div class="stat-line">${p.pos}, ${teamName(teams, p.team)}</div>
    <div class="stat-line num">${p.line}</div></div>
    <div class="side">${levelBadge(p.level)}${p.friend ? html`<span class="badge friend">Friend</span>` : ''}</div></a>`;
}

runPage(app, async () => {
  const [{ teams }, index] = await Promise.all([loadUniverse(), getJson('players/index.json')]);
  const byId = new Map(index.players.map((p) => [p.id, p]));
  const all = [...index.players].sort((a, b) => Number(b.friend) - Number(a.friend) || a.name.localeCompare(b.name));
  if (param('friends')) setFriendsOnly(true);
  mount(app, html`
    <div class="page-head"><h1>Players</h1><p>Friends and notable players. Everyone else is in the box scores.</p></div>
    <div class="ff-bar" id="ff"></div>
    <form class="filters panel" role="search" onsubmit="return false">
      <label class="field grow">Search by name or team<input type="search" id="q" value="${param('q')}" placeholder="Type a name"></label>
      <label class="field">League<select id="level"><option value="">All leagues</option>
        ${Object.entries(LEVELS).map(([k, v]) => html`<option value="${k}" ${param('level') === k ? 'selected' : ''}>${v}</option>`)}</select></label>
    </form>
    <p class="count-line" id="count" role="status"></p>
    <div class="player-grid" id="results"></div>`);

  const draw = () => {
    const q = document.getElementById('q').value.trim().toLowerCase();
    const level = document.getElementById('level').value;
    const only = friendsOnly();
    setParams({ q, level, friends: only ? '1' : '' });
    const found = all.filter((p) => (!level || p.level === level) && (!only || p.friend)
      && (!q || (p.name + ' ' + teamName(teams, p.team)).toLowerCase().includes(q)));
    const shown = found.slice(0, LIMIT);
    document.getElementById('count').textContent = found.length + ' ' + (only ? 'friend' : 'player') + (found.length === 1 ? '' : 's')
      + (found.length > LIMIT ? ', showing the first ' + LIMIT : '');
    const results = document.getElementById('results');
    const none = only && !q && !level ? 'No friends here yet. Invite someone to make a player.' : only ? 'No friends match. Switch to Everyone to search all players.' : 'Nobody matches. Try fewer letters.';
    mount(results, shown.length ? shown.map((p) => card(p, teams)) : html`<div class="panel empty" style="grid-column:1/-1">${none}</div>`);
    results.querySelectorAll('[data-avatar]').forEach((slot) => {
      const p = byId.get(slot.dataset.avatar);
      whenNear(slot, () => { if (slot.isConnected) mountAvatar(slot, p.avatar, { size: 48, color: teams[p.team]?.color }); });
    });
  };
  mountFriendToggle(document.getElementById('ff'), draw);
  let pending = 0;
  app.querySelector('form').addEventListener('input', () => {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(draw);
  });
  draw();
}, { empty: 'Nobody has signed up yet, so make yours and grab the first spot on the list.' });
