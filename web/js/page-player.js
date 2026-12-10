import { getJson, loadUniverse, param } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { createTable } from './lib/table.js';
import { height, levelBadge, oneDecimal, pct, pixelLevel, ratingLabel, teamName, LEVELS } from './lib/format.js';
import { mountAvatar } from './lib/avatar-slot.js';

const app = document.getElementById('app');
initShell('players.html');

function careerRow(seasons) {
  const games = seasons.reduce((sum, s) => sum + (s.gp || 0), 0);
  if (!games) return null;
  const avg = (key) => seasons.reduce((sum, s) => sum + s[key] * s.gp, 0) / games;
  const made = (m, a) => seasons.reduce((s, x) => s + x[m] * x.gp, 0) / Math.max(seasons.reduce((s, x) => s + x[a] * x.gp, 0), 1);
  const row = { season: 'Career', level: null, team: null, gp: games, fg_pct: made('fgm', 'fga'), tp_pct: made('tpm', 'tpa'), ft_pct: made('ftm', 'fta') };
  for (const key of ['mpg', 'pts', 'reb', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta']) row[key] = avg(key);
  return row;
}

function ratingCells(player) {
  if (player.ratings_kind === 'grades') {
    return Object.entries(player.grades?.current || {}).map(([k, v]) => html`<div class="rating"><span>${ratingLabel(k)}</span><b>${v}</b></div>`);
  }
  return Object.entries({ ...player.ratings, ...player.tendencies }).map(([k, v]) => html`<div class="rating"><span>${ratingLabel(k)}</span><b>${v}</b></div>`);
}

function statColumns(teams) {
  const d = (key, label, extra = false) => ({ key, label, extra, render: (r) => oneDecimal(r[key]) });
  const p = (key, label, extra = false) => ({ key, label, extra, render: (r) => pct(r[key]) });
  return [
    { key: 'season', label: 'Season', strong: true, render: (r) => (r.level ? html`${r.season} ${levelBadge(r.level)}` : r.season) },
    { key: 'team', label: 'Team', left: true, render: (r) => (r.team ? teams[r.team]?.abbrev || r.team : '') },
    { key: 'gp', label: 'GP' }, d('pts', 'PPG'), d('reb', 'RPG'), d('ast', 'APG'), p('fg_pct', 'FG%'),
    d('mpg', 'MPG', true), d('stl', 'SPG', true), d('blk', 'BPG', true), d('tov', 'TO', true),
    d('fgm', 'FGM', true), d('fga', 'FGA', true), p('tp_pct', '3P%', true), d('tpm', '3PM', true), d('tpa', '3PA', true),
    p('ft_pct', 'FT%', true), d('ftm', 'FTM', true), d('fta', 'FTA', true), d('oreb', 'OREB', true), d('dreb', 'DREB', true),
  ];
}

runPage(app, async () => {
  const id = param('id');
  const player = id ? await getJson('players/' + id + '.json').catch(() => null) : null;
  if (!player) {
    mount(app, html`<div class="panel empty">No player found. <a href="players.html">Browse players</a></div>`);
    return;
  }
  const { teams } = await loadUniverse();
  const team = teams[player.team];
  document.title = player.name + ' - Cheezeyverse';

  mount(app, html`
    <section class="panel player-hero lv-${player.level}" style="--team:${team?.color || 'var(--sky-4)'}">
      <div class="ph-stage"><span id="avatar"></span></div>
      <div class="ph-info">
        <div class="ph-badges">${pixelLevel(player.level)} ${player.friend ? html`<span class="badge friend">Friend</span>` : ''}</div>
        <h1>${player.name}</h1>
        <p class="ph-team">${teamName(teams, player.team)}</p>
        <ul class="ph-facts">
          <li><b>${player.pos}</b><span>Position</span></li>
          <li><b>${height(player.height)}</b><span>${player.weight} lb</span></li>
          <li><b>${player.age}</b><span>Age</span></li>
        </ul>
        <p class="ph-bio">${player.bio} <span class="muted">From ${player.hometown}.</span></p>
      </div>
    </section>
    <div class="grid two player-mid">
      <section class="panel" aria-labelledby="h-path"><h2 id="h-path">Path</h2>
        <div class="path">${player.path.map((step, i) => html`${i ? html`<span class="path-arrow" aria-hidden="true">&rarr;</span>` : ''}
          <div class="path-step lv-${step.level}"><b>${LEVELS[step.level]}</b>${teams[step.team]?.nickname || step.team}<br><span class="muted num">${step.from}${step.to !== step.from ? '-' + step.to : ''}</span></div>`)}</div></section>
      <section class="panel" aria-labelledby="h-awards"><h2 id="h-awards">Awards</h2>
        ${player.awards.length ? html`<ul class="list award-list">${player.awards.map((a) => html`<li>${a.name} <span class="muted">${a.season}</span></li>`)}</ul>` : html`<p class="muted">None yet.</p>`}</section>
    </div>
    <section class="panel flush" aria-labelledby="h-stats"><div class="panel-title"><h2 id="h-stats">Season by season</h2><span class="muted">Per game</span></div><div id="stats"></div></section>
    <section class="panel" aria-labelledby="h-rate"><h2 id="h-rate">Ratings</h2>
      ${(() => { const cells = ratingCells(player); return cells.length ? html`<div class="ratings">${cells}</div>` : html`<p class="muted">No scouting report yet.</p>`; })()}</section>`);

  mountAvatar(document.getElementById('avatar'), player.avatar, { size: 200, color: team?.color, name: player.name });
  const rows = [...player.seasons].sort((a, b) => b.season - a.season);
  createTable(document.getElementById('stats'), {
    caption: player.name + ' season stats', rows, sortKey: 'season', columns: statColumns(teams),
    rowClass: (r) => (r.level ? 'lv-' + r.level : ''), footRow: careerRow(player.seasons),
  });
});
