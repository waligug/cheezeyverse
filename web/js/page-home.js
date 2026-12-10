import { getJson, loadUniverse } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { startCountdown } from './lib/countdown.js';
import { renderTabs } from './lib/tabs.js';
import { LEVELS, levelBadge, oneDecimal, playerLink, teamCell } from './lib/format.js';
import { mountAvatar } from './lib/avatar-slot.js';

const app = document.getElementById('app');
initShell('index.html');
const CATS = [['pts', 'Points'], ['reb', 'Rebounds'], ['ast', 'Assists']];

async function mine() {
  try {
    const [{ loadMine }, { todoList }, { iconUrl }] = await Promise.all([import('./me/mine.js'), import('./me/todo.js'), import('./me/ui.js')]);
    const got = await loadMine();
    return got && { ...got, todos: todoList(got.me, got.index), iconUrl };
  } catch (error) {
    console.warn(error);
    return null;
  }
}

function joinCard() {
  return html`<section class="panel you join-cta" aria-labelledby="h-you">
    <div class="jc-text"><p class="caption">New here?</p><h2 id="h-you">Make your player</h2>
    <p class="muted">Build a kid, sit down with Colby the scout, and he plays in tonight's sim.</p></div>
    <a class="btn cheddar" href="join.html">Make my player</a></section>`;
}

function youCard(got, index, teams) {
  const p = got.me.player;
  const want = (p.first_name + ' ' + p.last_name).toLowerCase();
  const pub = index.players.find((x) => x.id === p.public_id) || index.players.find((x) => x.name.toLowerCase() === want);
  const team = teams[p.team];
  return html`<section class="panel you" aria-labelledby="h-you">
    <div class="you-head">
      <div class="you-avatar" id="you-avatar"></div>
      <div class="grow"><p class="caption">Your player</p><h2 id="h-you">${p.first_name} ${p.last_name}</h2>
        <div class="stat-line">${levelBadge(p.level)} ${team ? team.city + ' ' + team.nickname : 'No team yet'}</div></div>
      <div class="you-points"><b class="num">${p.points ?? 0}</b><span class="caption">points</span></div>
    </div>
    <div class="you-last"><span class="caption">Last sim</span><span class="num">${pub?.line || 'No games yet. Your first line shows up after the sim.'}</span></div>
    ${got.todos.length ? html`<p class="caption you-sub">Before the next sim</p><ul class="todo">${got.todos.map((t) => html`<li><a href="me.html${t.href}">
      <img src="${got.iconUrl(t.icon)}" alt="" width="20" height="20"><span>${t.label}</span></a></li>`)}</ul>`
      : html`<p class="you-done">You're all set for the next sim.</p>`}
    <a class="btn small ghost you-open" href="me.html">Open My Player</a>
  </section>`;
}

function friendRow(e, teams) {
  return html`<li class="friend-row"><span data-avatar="${e.player_id}"></span>
    <div class="grow"><div class="name">${playerLink(e.player_id, e.name)}</div>
    <div class="stat-line">${levelBadge(e.league)} ${teams[e.team]?.nickname || e.team}</div></div>
    <span class="fline num">${e.line}</span></li>`;
}

function leagueCard(league, standings, leaders, teams) {
  const top = standings.teams.slice(0, 4);
  const cats = CATS.map(([key, label]) => [label, leaders?.categories.find((c) => c.key === key)]).filter(([, c]) => c);
  return html`<section class="panel league-card lv-${league.key}" data-league="${league.key}" aria-labelledby="lg-${league.key}">
    <div class="panel-title"><h2 id="lg-${league.key}"><span class="lg-dot"></span>${LEVELS[league.key] || league.name}</h2><a href="leagues.html?league=${league.key}">Full table</a></div>
    <table class="mini"><caption class="sr-only">Top four in ${league.name}</caption>
      <thead><tr><th class="left">Team</th><th>W-L</th><th>Strk</th></tr></thead>
      <tbody>${top.map((row, i) => html`<tr><td class="left"><span class="rk">${i + 1}</span>${teamCell(teams, row.team)}</td><td class="num">${row.w}-${row.l}</td><td class="num muted">${row.streak}</td></tr>`)}</tbody></table>
    ${cats.length ? html`<div class="leaders">${cats.map(([label, cat]) => html`<div class="lead-cat"><p class="caption">${label}</p>
      <ol>${cat.rows.slice(0, 3).map((r) => html`<li><span class="ln">${playerLink(r.player_id, r.name)}</span><span class="lt">${teams[r.team]?.abbrev || r.team}</span><b class="num">${oneDecimal(r.value)}</b></li>`)}</ol></div>`)}</div>` : ''}
  </section>`;
}

runPage(app, async () => {
  const minePending = mine();
  const [{ universe, teams }, home, index] = await Promise.all([loadUniverse(), getJson('home.json'), getJson('players/index.json')]);
  const keys = universe.leagues.map((l) => l.key);
  const [standings, leaders, got] = await Promise.all([
    Promise.all(keys.map((k) => getJson('leagues/' + k + '/standings.json'))),
    Promise.all(keys.map((k) => getJson('leagues/' + k + '/leaders.json').catch(() => null))),
    minePending,
  ]);
  const byId = Object.fromEntries(index.players.map((p) => [p.id, p]));

  mount(app, html`
    <h1 class="sr-only">Cheezeyverse</h1>
    <section class="status-bar glass" aria-label="Season status">
      <span class="sb-day"><b>Day ${universe.day}</b><span class="sep" aria-hidden="true"></span>Season ${universe.season}</span>
      <span class="sb-sim"><span class="caption">Next sim</span><b class="num" id="clock">--:--:--</b></span>
    </section>
    <div class="home-top ${got ? 'has-you' : ''}">
      ${got ? youCard(got, index, teams) : joinCard()}
      <section class="panel friends-panel" aria-labelledby="h-friends">
        <div class="panel-title"><h2 id="h-friends">Friends last sim</h2><a href="players.html?friends=1">All friends</a></div>
        ${home.friends.length ? html`<ul class="list friends">${home.friends.map((e) => friendRow(e, teams))}</ul>` : html`<p class="empty">No friend games yet.</p>`}
      </section>
    <section class="panel news" aria-labelledby="h-news">
      <div class="panel-title"><h2 id="h-news">Headlines</h2><span class="muted">Day ${home.day}</span></div>
      <ul class="list headlines">${home.headlines.map((h) => html`<li>${levelBadge(h.league)}<span>${h.text}</span></li>`)}</ul>
    </section>
    </div>
    <div class="section-row"><h2 class="section-h">Leagues</h2><div id="league-pick"></div></div>
    <div class="league-grid" id="league-grid">${universe.leagues.map((l, i) => leagueCard(l, standings[i], leaders[i], teams))}</div>
`);

  startCountdown(document.getElementById('clock'), universe.next_sim_at);
  const grid = document.getElementById('league-grid');
  renderTabs(document.getElementById('league-pick'), keys.map((k) => ({ id: k, label: LEVELS[k] || k, className: 'lv-' + k })), keys[0],
    (id) => { grid.dataset.show = id; }, { label: 'League', panelId: 'league-grid' });
  app.querySelectorAll('[data-avatar]').forEach((slot) => {
    const player = byId[slot.dataset.avatar];
    mountAvatar(slot, player?.avatar, { size: 40, color: teams[player?.team]?.color, name: '' });
  });
  if (got) {
    const p = got.me.player;
    const { renderAvatar } = await import('./join/avatar.js');
    renderAvatar(document.getElementById('you-avatar'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 72, { crop: 'bust', label: p.first_name + ' ' + p.last_name });
  }
});
