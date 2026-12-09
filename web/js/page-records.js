import { getJson, loadUniverse } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { renderTabs } from './lib/tabs.js';
import { createTable } from './lib/table.js';
import { levelBadge, playerLink } from './lib/format.js';

const app = document.getElementById('app');
initShell('records.html');

function allTime(view, records) {
  mount(view, html`<div class="grid two">${records.all_time.map((c) => html`
    <section class="panel flush"><div class="panel-title"><h3>${c.label}</h3></div><div data-cat="${c.key}"></div></section>`)}</div>`);
  for (const cat of records.all_time) {
    createTable(view.querySelector('[data-cat="' + cat.key + '"]'), {
      caption: cat.label, rows: cat.rows.map((r, i) => ({ ...r, rank: i + 1 })),
      columns: [
        { key: 'name', label: 'Player', sortable: false, render: (r) => html`${r.rank}. ${playerLink(r.player_id, r.name)}` },
        { key: 'span', label: 'Years', sortable: false, left: true },
        { key: 'value', label: 'Total', sortable: false, strong: true, render: (r) => r.value.toLocaleString() },
      ],
    });
  }
}

function seasonRecords(view, records) {
  mount(view, html`<section class="panel flush"><div class="panel-title"><h2>Single game and season bests</h2></div><div id="sr"></div></section>`);
  createTable(document.getElementById('sr'), {
    caption: 'Season records', rows: records.season_records,
    columns: [
      { key: 'label', label: 'Record', sortable: false },
      { key: 'value', label: 'Mark', sortable: false, strong: true },
      { key: 'name', label: 'Player', sortable: false, left: true, render: (r) => playerLink(r.player_id, r.name) },
      { key: 'season', label: 'Season', sortable: false },
      { key: 'league', label: 'League', sortable: false, left: true, render: (r) => levelBadge(r.league) },
    ],
  });
}

function hallOfFame(view, records) {
  mount(view, html`<div class="grid two">${records.hall_of_fame.map((m) => html`
    <section class="panel"><span class="level-badge lv-pro">CLASS ${m.class}</span>
    <h3 style="margin-top:var(--s-2)">${playerLink(m.player_id, m.name)}</h3><p class="muted" style="margin:0">${m.blurb}</p></section>`)}</div>`);
}

runPage(app, async () => {
  const [records] = await Promise.all([getJson('records.json'), loadUniverse()]);
  mount(app, html`<div class="page-head"><h1>Records</h1><p>The best marks across all three leagues.</p></div>
    <div id="tabs"></div><div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const views = { alltime: allTime, season: seasonRecords, hof: hallOfFame };
  renderTabs(document.getElementById('tabs'), [
    { id: 'alltime', label: 'All-time leaders' }, { id: 'season', label: 'Season records' }, { id: 'hof', label: 'Hall of Fame' },
  ], 'alltime', (id) => views[id](view, records), { label: 'Records', panelId: 'view' });
});
