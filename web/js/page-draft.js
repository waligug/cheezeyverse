import { getJson, loadUniverse } from './lib/data.js';
import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { renderTabs } from './lib/tabs.js';
import { createTable } from './lib/table.js';
import { height, playerLink, teamName } from './lib/format.js';

const app = document.getElementById('app');
initShell('draft.html');

runPage(app, async () => {
  const [draft, { teams }] = await Promise.all([getJson('draft.json'), loadUniverse()]);
  const abbr = (id) => teams[id]?.abbrev || id;
  mount(app, html`<div class="page-head"><h1>Draft</h1><p>Season ${draft.season}. College players move up to the pros here. Prep seniors sign on signing day.</p></div>
    <div id="tabs"></div><div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const name = (r) => playerLink(r.player_id, r.name);

  const tables = {
    board: { title: 'Big board', rows: draft.big_board, key: 'rank', cols: [
      { key: 'rank', label: '#', strong: true }, { key: 'name', label: 'Prospect', left: true, render: name },
      { key: 'pos', label: 'Pos' }, { key: 'height', label: 'Ht', render: (r) => height(r.height) },
      { key: 'from', label: 'School', render: (r) => abbr(r.from) }, { key: 'grade', label: 'Grade' },
      { key: 'note', label: 'Scouting note', extra: true, left: true, sortable: false } ] },
    combine: { title: 'Combine', rows: draft.combine, key: 'rank', cols: [
      { key: 'name', label: 'Prospect', left: true, render: name }, { key: 'height', label: 'Height', render: (r) => height(r.height) },
      { key: 'wingspan', label: 'Wingspan', render: (r) => height(r.wingspan) }, { key: 'vertical', label: 'Vert (in)' },
      { key: 'sprint', label: 'Sprint (s)', extra: true }, { key: 'lane_agility', label: 'Lane agility (s)', extra: true },
      { key: 'bench', label: 'Bench reps', extra: true } ] },
    signing: { title: 'Signing day', rows: draft.signing_day, key: null, cols: [
      { key: 'name', label: 'Player', left: true, render: name }, { key: 'pos', label: 'Pos' },
      { key: 'from', label: 'Prep team', render: (r) => abbr(r.from) }, { key: 'to', label: 'Signed with', render: (r) => teamName(teams, r.to) } ] },
    results: { title: 'Draft results, season ' + draft.results_season, rows: draft.results, key: 'pick', dir: 'asc', cols: [
      { key: 'pick', label: 'Pick', strong: true, render: (r) => r.round + '.' + r.pick }, { key: 'team', label: 'Team', left: true, render: (r) => teamName(teams, r.team) },
      { key: 'name', label: 'Player', left: true, render: name }, { key: 'pos', label: 'Pos' }, { key: 'from', label: 'From', render: (r) => abbr(r.from) } ] },
  };

  const show = (id) => {
    const t = tables[id];
    mount(view, html`<section class="panel flush"><div class="panel-title"><h2>${t.title}</h2></div><div id="dt"></div></section>`);
    createTable(document.getElementById('dt'), { caption: t.title, rows: t.rows, columns: t.cols, sortKey: t.key, sortDir: t.dir || 'asc' });
  };
  renderTabs(document.getElementById('tabs'), [
    { id: 'board', label: 'Big board' }, { id: 'combine', label: 'Combine' }, { id: 'signing', label: 'Signing day' }, { id: 'results', label: 'Results' },
  ], 'board', show, { label: 'Draft sections', panelId: 'view' });
});
