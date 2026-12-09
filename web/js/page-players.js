import { getJson, loadUniverse, param, setParams } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { LEVELS, levelBadge, teamName } from './lib/format.js';
import { mountAvatar } from './lib/avatar-slot.js';

const app = document.getElementById('app');
initShell('players.html');
const LIMIT = 60;

function card(p, teams) {
  return html`<a class="panel person-row" style="margin:0;text-decoration:none;color:var(--ink)" href="player.html?id=${encodeURIComponent(p.id)}">
    <span data-avatar="${p.id}"></span>
    <div class="grow"><div class="name">${p.name} ${p.friend ? html`<span class="badge friend">Friend</span>` : ''}</div>
    <div class="stat-line">${teamName(teams, p.team)} - ${p.pos}</div>
    <div class="stat-line num">${p.line}</div></div>
    ${levelBadge(p.level)}</a>`;
}

runPage(app, async () => {
  const [{ teams }, index] = await Promise.all([loadUniverse(), getJson('players/index.json')]);
  const all = [...index.players].sort((a, b) => Number(b.friend) - Number(a.friend) || a.name.localeCompare(b.name));
  mount(app, html`
    <div class="page-head"><h1>Players</h1><p>Friends and notable players. Everyone else is in the box scores.</p></div>
    <form class="filters panel" role="search" onsubmit="return false">
      <label class="field grow">Search by name or team<input type="search" id="q" value="${param('q')}" placeholder="Type a name"></label>
      <label class="field">League<select id="level"><option value="">All leagues</option>
        ${Object.entries(LEVELS).map(([k, v]) => html`<option value="${k}" ${param('level') === k ? 'selected' : ''}>${v}</option>`)}</select></label>
      <label class="check"><input type="checkbox" id="friends" ${param('friends') ? 'checked' : ''}> Friends only</label>
    </form>
    <div class="muted" id="count" role="status" style="margin-bottom:var(--s-3)"></div>
    <div class="grid two" id="results"></div>`);

  const draw = () => {
    const q = document.getElementById('q').value.trim().toLowerCase();
    const level = document.getElementById('level').value;
    const friendsOnly = document.getElementById('friends').checked;
    setParams({ q, level, friends: friendsOnly ? '1' : '' });
    const found = all.filter((p) => (!level || p.level === level) && (!friendsOnly || p.friend)
      && (!q || (p.name + ' ' + teamName(teams, p.team)).toLowerCase().includes(q)));
    const shown = found.slice(0, LIMIT);
    document.getElementById('count').textContent = found.length + (found.length === 1 ? ' player' : ' players')
      + (found.length > LIMIT ? ', showing the first ' + LIMIT : '');
    const results = document.getElementById('results');
    mount(results, shown.length ? shown.map((p) => card(p, teams)) : html`<div class="panel empty">Nobody matches. Try fewer letters.</div>`);
    results.querySelectorAll('[data-avatar]').forEach((slot) => {
      const p = index.players.find((x) => x.id === slot.dataset.avatar);
      mountAvatar(slot, p.avatar, { size: 56, color: teams[p.team]?.color });
    });
  };
  app.querySelector('form').addEventListener('input', draw);
  draw();
});
