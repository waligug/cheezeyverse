import { html, mount, runPage } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=15ce88bb2e';
import { createTable } from './lib/table.js?v=3dd900454b';
import { dateTime } from './lib/format.js?v=c6f852f87c';
import { initAuth } from './lib/auth.js?v=a1eaae4bca';
import { signIn } from './lib/supabase.js?v=ecf5a7fe9a';
import { fetchAdminStatus, pauseSims, resumeSims, runSimNow } from './lib/api.js?v=f580999086';

const app = document.getElementById('app');
initShell('');

function controls(status) {
  const pill = status.sims_paused ? html`<span class="status-pill paused">Paused</span>` : html`<span class="status-pill">Running</span>`;
  const asked = status.run_now_requested ? html`<p class="muted" style="margin:0">Run requested ${dateTime(status.run_now_requested)}. The runner picks it up on its next check.</p>` : '';
  return html`<div class="panel-title"><h2>Controls</h2>${pill}</div>
    <div class="admin-actions">
      ${status.sims_paused ? html`<button class="btn small green" type="button" data-act="resume">Resume sims</button>`
        : html`<button class="btn small" type="button" data-act="pause">Pause sims</button>`}
      <button class="btn small go" type="button" data-act="run">Run now</button>
    </div>${asked}<p id="msg" class="muted" role="status" style="margin:0"></p>`;
}

function drawLog(sims) {
  createTable(document.getElementById('log'), {
    caption: 'Sim log', rows: sims, sortKey: 'id', sortDir: 'desc',
    columns: [
      { key: 'id', label: 'Sim', strong: true, render: (r) => '#' + r.id },
      { key: 'season', label: 'Season' }, { key: 'day', label: 'Day' },
      { key: 'status', label: 'Status', left: true, render: (r) => String(r.status || '-').replace(/^./, (c) => c.toUpperCase()) }, { key: 'games', label: 'Games', render: (r) => r.games ?? '-' },
      { key: 'started', label: 'Started', extra: true, render: (r) => dateTime(r.started) },
      { key: 'finished', label: 'Finished', extra: true, render: (r) => dateTime(r.finished) },
      { key: 'note', label: 'Note', extra: true, left: true, sortable: false },
    ],
  });
}

runPage(app, async () => {
  const auth = await initAuth();
  if (auth.mode === 'live' && !auth.session) {
    mount(app, html`<section class="panel empty"><h1>Admin</h1><p>Sign in with Discord first.</p><button type="button" class="btn" id="go">Sign in with Discord</button></section>`);
    app.querySelector('#go').addEventListener('click', signIn);
    return;
  }
  let status;
  try {
    status = await fetchAdminStatus();
  } catch (err) {
    mount(app, html`<section class="panel empty" role="alert"><h1>Admin</h1><p>${err.message}</p></section>`);
    return;
  }
  mount(app, html`<div class="page-head"><h1>Admin</h1><p>${status.live ? 'Sim controls. The runner reads these before every sim.' : 'Demo data. Connect Supabase to use the controls.'}</p></div>
    <section class="panel" id="controls">${controls(status)}</section>
    <section class="panel flush"><div class="panel-title"><h2>Sim log</h2></div><div id="log"></div></section>`);
  drawLog(status.sims);
  const actions = { pause: pauseSims, resume: resumeSims, run: runSimNow };
  const done = { pause: 'Paused. No sims until you resume.', resume: 'Back on. The next sim runs on schedule.', run: 'Asked the runner to go now.' };
  app.querySelector('#controls').addEventListener('click', async (event) => {
    const button = event.target.closest('[data-act]');
    if (!button) return;
    const msg = () => document.getElementById('msg');
    if (!status.live) { msg().textContent = 'Not connected. Nothing happened.'; return; }
    button.disabled = true;
    try {
      const next = await actions[button.dataset.act]();
      status = { ...status, sims_paused: next.sims_paused, run_now_requested: next.run_now_requested };
      mount(document.getElementById('controls'), controls(status));
      msg().textContent = done[button.dataset.act];
    } catch (err) {
      msg().textContent = err.message;
      button.disabled = false;
    }
  });
});
