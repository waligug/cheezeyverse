import { html, mount, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { createTable } from './lib/table.js';
import { dateTime } from './lib/format.js';
import { fetchSimLog, pauseSims, resumeSims, runSimNow } from './lib/api.js';

const app = document.getElementById('app');
initShell('');

runPage(app, async () => {
  const log = await fetchSimLog();
  mount(app, html`<div class="page-head"><h1>Admin</h1><p>Sim controls. The buttons are not wired up yet.</p></div>
    <section class="panel"><div class="panel-title"><h2>Controls</h2><span class="status-pill">Running</span></div>
      <div class="admin-actions">
        <button class="btn small" type="button" data-act="pause">Pause sims</button>
        <button class="btn small green" type="button" data-act="resume">Resume sims</button>
        <button class="btn small cheddar" type="button" data-act="run">Run now</button>
      </div><p id="msg" class="muted" role="status" style="margin:0"></p></section>
    <section class="panel flush"><div class="panel-title"><h2>Sim log</h2></div><div id="log"></div></section>`);
  const actions = { pause: pauseSims, resume: resumeSims, run: runSimNow };
  app.querySelector('.admin-actions').addEventListener('click', async (event) => {
    const button = event.target.closest('[data-act]');
    if (!button) return;
    const result = await actions[button.dataset.act]();
    document.getElementById('msg').textContent = result.todo ? 'Not connected yet. Nothing happened.' : 'Done.';
  });
  createTable(document.getElementById('log'), {
    caption: 'Sim log', rows: log.sims, sortKey: 'id', sortDir: 'desc',
    columns: [
      { key: 'id', label: 'Sim', strong: true, render: (r) => '#' + r.id },
      { key: 'season', label: 'Season' }, { key: 'day', label: 'Day' },
      { key: 'status', label: 'Status', left: true }, { key: 'games', label: 'Games' },
      { key: 'started', label: 'Started', extra: true, render: (r) => dateTime(r.started) },
      { key: 'finished', label: 'Finished', extra: true, render: (r) => dateTime(r.finished) },
      { key: 'note', label: 'Note', extra: true, left: true, sortable: false },
    ],
  });
});
