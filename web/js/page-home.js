import { getJson, loadUniverse } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { startCountdown } from './lib/countdown.js';
import { levelBadge, playerLink, teamName } from './lib/format.js';
import { mountAvatar } from './lib/avatar-slot.js';

const app = document.getElementById('app');
initShell('index.html');

function performerRow(entry, byId, teams) {
  return html`<li><div class="person-row">
    <span data-avatar="${entry.player_id}"></span>
    <div class="grow"><div class="name">${playerLink(entry.player_id, entry.name)}</div>
    <div class="stat-line">${teamName(teams, entry.team)} ${levelBadge(entry.league)}</div></div>
    <div class="num"><b>${entry.line}</b></div></div></li>`;
}

function standingsPanel(league, standings, teams) {
  const top = standings.teams.slice(0, 5);
  return html`<section class="panel" aria-labelledby="st-${league.key}">
    <div class="panel-title"><h2 id="st-${league.key}">${league.name}</h2><a href="leagues.html?league=${league.key}">Full table</a></div>
    <table class="mini-standings"><caption class="sr-only">Top five in ${league.name}</caption><tbody>
    ${top.map((row, i) => html`<tr><td>${i + 1}</td><td>${teamName(teams, row.team)}</td><td class="num">${row.w}-${row.l}</td><td class="num muted">${row.streak}</td></tr>`)}
    </tbody></table></section>`;
}

runPage(app, async () => {
  const [{ universe, teams }, home] = await Promise.all([loadUniverse(), getJson('home.json')]);
  const standings = await Promise.all(universe.leagues.map((l) => getJson('leagues/' + l.key + '/standings.json')));
  const index = await getJson('players/index.json');
  const byId = Object.fromEntries(index.players.map((p) => [p.id, p]));

  mount(app, html`
    <div class="hero page-head">
      <div>
        <h1>Cheezeyverse</h1>
        <p>Season ${universe.season}, day ${universe.day}. Three leagues, one sim a day.</p>
      </div>
      <div class="countdown" aria-live="off"><div class="label">Next sim in</div><div class="clock" id="clock">--:--:--</div></div>
    </div>
    <div class="grid wide-left" style="margin-bottom:var(--s-4)">
      <section class="panel" aria-labelledby="h-news">
        <div class="panel-title"><h2 id="h-news">Last sim</h2><span class="muted">Day ${home.day}</span></div>
        <ul class="list headline-list">${home.headlines.map((h) => html`<li>${levelBadge(h.league)} <span>${h.text}</span></li>`)}</ul>
      </section>
      <section class="panel" aria-labelledby="h-friends">
        <div class="panel-title"><h2 id="h-friends">Friends</h2><a href="players.html?friends=1">All friends</a></div>
        <ul class="list">${home.friends.map((e) => performerRow(e, byId, teams))}</ul>
      </section>
    </div>
    <section class="panel" aria-labelledby="h-top">
      <div class="panel-title"><h2 id="h-top">Top performers</h2></div>
      <ul class="list">${home.top_performers.map((e) => performerRow(e, byId, teams))}</ul>
    </section>
    <h2 style="margin:var(--s-5) 0 var(--s-3)">Standings</h2>
    <div class="grid three">${universe.leagues.map((l, i) => standingsPanel(l, standings[i], teams))}</div>`);

  startCountdown(document.getElementById('clock'), universe.next_sim_at);
  app.querySelectorAll('[data-avatar]').forEach((slot) => {
    const player = byId[slot.dataset.avatar];
    mountAvatar(slot, player?.avatar, { size: 44, color: teams[player?.team]?.color, name: '' });
  });
});
