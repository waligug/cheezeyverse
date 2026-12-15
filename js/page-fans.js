import { loadUniverse, param } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=1c847fcb15';
import { mountSprite } from './lib/avatar-slot.js?v=8857675254';
import { lineChart } from './charts/line.js?v=889e4fb822';
import { stackedBars } from './charts/bars.js?v=992c5e3ffe';
import { SOURCES, fanCount, growthPoints, signedCount, sourceRows, thinPoints, topMarks } from './fans/model.js?v=cd59f55090';
import { boardHtml, careerHtml, fullName, heroHtml, kindsHtml, legendHtml, momentsHtml, simDetail } from './fans/view.js?v=1ea5b60630';
import { manageHtml, wireManage } from './fans/manage.js?v=6f165d0c96';
import { dropDeal, live, loadBoard, loadMine, loadPage, pickDeal } from './fans/data.js?v=beacf43547';

const app = document.getElementById('app');
initShell('fans.html');

const DEMO_PLAYER = 'p_3f98e277';
const state = { teams: {}, page: null, board: [], level: 'all', mine: [] };

function growthHtml(log) {
  if (log.length < 2) {
    return html`<section class="panel" aria-labelledby="h-growth"><div class="panel-title"><h2 id="h-growth">Fan growth</h2></div>
      <p class="muted">One sim in the books. The chart starts after the next one.</p></section>`;
  }
  return html`<section class="panel" aria-labelledby="h-growth">
    <div class="panel-title"><h2 id="h-growth">Fan growth</h2><span class="muted">Stars mark big moments</span></div>
    <div id="growth" class="fg-chart"></div><p class="fg-pick" id="growth-pick" aria-live="polite"></p></section>`;
}

function sourcesHtml(log) {
  if (!log.length) return '';
  return html`<section class="panel" aria-labelledby="h-sources">
    <div class="panel-title"><h2 id="h-sources">Where they came from</h2><span class="muted">Last ${Math.min(12, log.length)} sims</span></div>
    <div class="fs-grid"><div><div id="bars" class="fs-chart"></div>${legendHtml(SOURCES.map(([k]) => k).filter((k) => log.some((r) => r.sources?.[k])))}</div>
    <div class="fs-side"><div id="sim-detail" class="fs-detail" aria-live="polite"></div>${careerHtml(log)}</div></div></section>`;
}

function emptyLog() {
  return html`<section class="panel fan-empty"><h2>No fans tracked yet</h2><p>Fans show up after his first sim with the new fan count. Go win a game or two.</p></section>`;
}

function paintCharts(log) {
  const growth = document.getElementById('growth');
  if (growth) {
    const points = topMarks(thinPoints(growthPoints(log), 40), 8);
    const pickNote = document.getElementById('growth-pick');
    lineChart(growth, {
      points, format: (v) => fanCount(v), height: 210, label: 'Total fans after each sim',
      onSelect: (i) => {
        const r = points[i]?.row;
        if (!r) return;
        const why = (r.moments || []).join('. ');
        pickNote.textContent = `${points[i].label}: ${fanCount(r.total)} fans${why ? '. ' + why + '.' : '.'}`;
      },
    });
  }
  const bars = document.getElementById('bars');
  if (bars) {
    const rows = sourceRows(log, 12);
    const keys = SOURCES.map(([k]) => k);
    const detail = document.getElementById('sim-detail');
    stackedBars(bars, {
      rows, keys, height: 220, format: (v) => fanCount(v),
      label: 'Fans gained or lost each sim, split by source. ' + rows.map((r) => `${r.label} ${signedCount(Object.values(r.values).reduce((a, b) => a + b, 0))}`).join(', '),
      onSelect: (i, row) => mount(detail, simDetail(row)),
    });
  }
}

function paintAvatar() {
  const slot = document.getElementById('fan-avatar');
  const p = state.page?.player;
  if (slot && p) mountSprite(slot, p.avatar || null, { size: 96, crop: 'bust', name: fullName(p), seed: p.public_id, extra: p.jersey != null ? { number: p.jersey } : {} });
}

function render() {
  const page = state.page;
  const board = html`<div id="board">${boardHtml(state.board, state.level, page?.player.public_id, state.teams)}</div>`;
  if (!page) {
    mount(app, html`<header class="page-head"><h1>Fans</h1><p class="muted">Who has the loudest crowd in the Cheezeyverse.</p></header>${board}`);
    return;
  }
  const log = page.log || [];
  document.title = `${fullName(page.player)} fans - Cheezeyverse`;
  mount(app, html`${heroHtml(page, state.teams, state.mine)}
    <div id="manage">${manageHtml(page)}</div>
    ${!page.enabled && !page.owner ? html`<p class="fan-note">Fan counts are warming up. Sponsors and milestones switch on soon.</p>` : ''}
    ${log.length ? html`${growthHtml(log)}<div class="grid two">${sourcesHtml(log)}${kindsHtml(page, state.teams)}</div>${momentsHtml(log)}` : html`${emptyLog()}${kindsHtml(page, state.teams)}`}
    ${board}`);
  paintAvatar();
  paintCharts(log);
}

async function refreshPage() {
  state.page = await loadPage(state.page.player.public_id);
  render();
}

function wireBoard() {
  app.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-level]');
    if (!btn) return;
    state.level = btn.dataset.level;
    const rows = (await live()) && state.level !== 'all' ? await loadBoard(state.level).catch(() => state.board) : state.board;
    mount(document.getElementById('board'), boardHtml(rows, state.level, state.page?.player.public_id, state.teams));
    document.querySelector(`[data-level="${state.level}"]`)?.focus();
  });
}

async function pickPlayer() {
  const asked = param('player');
  if (asked) return asked;
  state.mine = await loadMine();
  if (state.mine.length) return state.mine[0].public_id;
  return (await live()) ? null : DEMO_PLAYER;
}

runPage(app, async () => {
  const [{ teams }, board, id] = await Promise.all([loadUniverse({ orEmpty: true }), loadBoard('all'), pickPlayer()]);
  state.teams = teams;
  state.board = Array.isArray(board) ? board : [];
  if (!state.mine.length) state.mine = await loadMine();
  state.page = id ? await loadPage(id) : null;
  if (id && !state.page) {
    mount(app, html`<section class="panel fan-empty"><h1>Player not found</h1><p>That fan page is empty. Maybe the link has a typo.</p><a class="btn" href="fans.html">See the leaderboard</a></section>`);
    return;
  }
  render();
  wireBoard();
  wireManage(app, () => state.page, {
    pick: (offerId) => pickDeal(state.page, offerId),
    drop: (dealId) => dropDeal(state.page, dealId),
    after: refreshPage,
  });
});
