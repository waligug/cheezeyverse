import { getJson, loadUniverse, param } from './lib/data.js?v=4887853df1';
import { html, mount, runPage } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=3201227ae6';
import { kitFor, mountSprite, warmAvatars } from './lib/avatar-slot.js?v=ab74a8b180';
import { lineChart } from './charts/line.js?v=889e4fb822';
import { stackedBars } from './charts/bars.js?v=992c5e3ffe';
import { SOURCES, crowdBoard, fanCount, momentText, friendsOnly, growthPoints, signedCount, sourceRows, thinPoints, topMarks } from './fans/model.js?v=da44c21b66';
import { boardHtml, careerHtml, fullName, heroHtml, kindsHtml, legendHtml, momentsHtml, simDetail } from './fans/view.js?v=8f66eafdfe';
import { manageHtml, wireManage } from './fans/manage.js?v=47d45da90b';
import { dropDeal, live, loadBoard, loadMine, loadPage, pickDeal } from './fans/data.js?v=9a571152ce';

// The static heading in fans.html paints first. Sign-in and the crowd board load beside the data, not before it.
let showCrowd = null;
const crowdCode = import('./fans/crowd.js?v=cd1b5fc3ea').then((m) => { showCrowd = m.showCrowd; });

const app = document.getElementById('app');
initShell('fans.html');
warmAvatars();

const state = { teams: {}, page: null, board: [], level: 'all', mine: [], logs: new Map(), gameLogs: new Map(), boxes: new Set() };

// Game moments find their game in the player's log; the Box link waits for the league's published box list.
const gameLog = (id) => getJson('players/' + encodeURIComponent(id) + '.json').then((p) => p?.game_log || null).catch(() => null);
const boxLists = new Map();
const boxList = (level) => {
  if (!boxLists.has(level)) boxLists.set(level, getJson(`leagues/${level}/schedule.json`).then((s) => (s?.games || []).filter((g) => g.has_box).map((g) => g.id)).catch(() => []));
  return boxLists.get(level);
};
async function loadGameLogs(ids) {
  const todo = [...new Set(ids)].filter((id) => !state.gameLogs.has(id));
  const got = await Promise.all(todo.map(gameLog));
  todo.forEach((id, i) => state.gameLogs.set(id, got[i]));
  const levels = [...new Set([...state.gameLogs.values()].filter(Boolean).map((l) => l.level))];
  for (const list of await Promise.all(levels.map(boxList))) list.forEach((g) => state.boxes.add(g));
  return got.some(Boolean);
}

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
        const why = (r.moments || []).map(momentText).join('. ');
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
  if (slot && p) mountSprite(slot, p.avatar || null, { size: 96, crop: 'bust', name: fullName(p), seed: p.public_id, extra: kitFor(p, state.teams) });
}

// Back to Fans lands where you left it. The list grows in three passes, so the spot is re-applied after each one until you touch the page.
const SCROLL_KEY = 'cv2.fansScroll' + location.search;
const arrival = performance.getEntriesByType?.('navigation')[0]?.type;
let restoreTo = 0;
try {
  if (arrival === 'back_forward' || arrival === 'reload') restoreTo = Number(sessionStorage.getItem(SCROLL_KEY)) || 0;
  history.scrollRestoration = 'manual';
  addEventListener('pagehide', () => sessionStorage.setItem(SCROLL_KEY, String(Math.round(scrollY))));
} catch { /* private mode: the browser default is fine */ }
const letGo = () => { restoreTo = 0; };
for (const type of ['wheel', 'touchstart', 'keydown', 'pointerdown']) addEventListener(type, letGo, { passive: true, once: true });
const keepSpot = () => { if (restoreTo) scrollTo(0, restoreTo); };

function render() {
  paint();
  keepSpot();
}

function paint() {
  const page = state.page;
  if (!page) return showCrowd(app, state);
  const board = html`<div id="board">${boardHtml(state.board, state.level, page.player.public_id, state.teams)}</div>`;
  const log = page.log || [];
  document.title = `${fullName(page.player)} fans - Cheezeyverse`;
  mount(app, html`${heroHtml(page, state.teams, state.mine)}
    <div id="manage">${manageHtml(page)}</div>
    ${!page.enabled && !page.owner ? html`<p class="fan-note">Fan counts are warming up. Sponsors and milestones switch on soon.</p>` : ''}
    ${log.length ? html`${growthHtml(log)}<div class="grid two">${sourcesHtml(log)}${kindsHtml(page, state.teams)}</div>${momentsHtml(log, state.gameLogs.get(page.player.public_id), state.teams, { boxes: state.boxes, pid: page.player.public_id })}` : html`${emptyLog()}${kindsHtml(page, state.teams)}`}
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
    if (!state.page) {
      render();
      app.querySelector(`[data-level="${state.level}"]`)?.focus({ preventScroll: true });
      return;
    }
    const rows = (await live()) && state.level !== 'all' ? await loadBoard(state.level).catch(() => state.board) : state.board;
    mount(document.getElementById('board'), boardHtml(rows, state.level, state.page?.player.public_id, state.teams));
    document.querySelector(`[data-level="${state.level}"]`)?.focus();
  });
}

async function pickPlayer() {
  state.auth = await import('./lib/auth.js?v=829a35a507').then((m) => m.initAuth());
  state.mine = await loadMine();
  return param('player') || state.mine[0]?.public_id;
}

async function loadHistories() {
  const pending = [...state.board];
  async function worker() {
    while (pending.length) {
      const { public_id } = pending.shift();
      const page = await loadPage(public_id).catch(() => null);
      if (Array.isArray(page?.log)) state.logs.set(public_id, page.log);
    }
  }
  await Promise.all(Array.from({ length: Math.min(4, pending.length) }, worker));
  state.historyPending = false;
  const focused = app.querySelector('[data-level]:focus');
  render();
  if (focused) app.querySelector('[data-level][aria-pressed="true"]')?.focus({ preventScroll: true });
}

runPage(app, async () => {
  const [{ teams }, board, id] = await Promise.all([loadUniverse({ orEmpty: true }), loadBoard('all').catch(() => null), pickPlayer()]);
  state.teams = teams;
  state.unavailable = !Array.isArray(board);
  state.board = friendsOnly(board);
  [state.page] = await Promise.all([id ? loadPage(id) : null, id ? loadGameLogs([id]) : null]);
  if (id && !state.page) {
    mount(app, html`<section class="panel fan-empty"><h1>Player not found</h1><p>That fan page is empty. Maybe the link has a typo.</p><a class="btn" href="fans.html">See the leaderboard</a></section>`);
    return;
  }
  state.historyPending = !id && state.board.some((p) => p.fans > 0);
  if (!state.page) await crowdCode;
  render();
  wireBoard();
  if (state.historyPending) await loadHistories();
  if (!id) {
    const ids = crowdBoard(state.board, state.logs, state.level).moments.map((m) => m.player.public_id);
    if (await loadGameLogs(ids)) render();
  }
  wireManage(app, () => state.page, {
    pick: (offerId) => pickDeal(state.page, offerId),
    drop: (dealId) => dropDeal(state.page, dealId),
    after: refreshPage,
  });
});
