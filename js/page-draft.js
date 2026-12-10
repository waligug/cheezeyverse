import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=ea787556e4';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { createTable } from './lib/table.js?v=3dd900454b';
import { height, oneDecimal, rankMark, ratingLabel, teamHref, teamLink } from './lib/format.js?v=c6f852f87c';
import { mountSprite } from './lib/avatar-slot.js?v=8857675254';
import { meter } from './charts/mini.js?v=cc09425040';

const app = document.getElementById('app');
initShell('draft.html');

let teams = {};
let expandAll = false;
const school = (id) => teamLink(teams, id, teams[id]?.city || id);
const route = (from, to, a, b) => html`<p class="pr-route"><span class="badge lv-${a}">${teamLink(teams, from)}</span> <span aria-hidden="true">&rarr;</span> <span class="badge lv-${b}">${teamLink(teams, to)}</span></p>`;
const pctText = (v) => (v == null ? '-' : (v * 100).toFixed(1) + '%');

function nameOf(r) {
  return r.player_id ? html`<a href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a>` : r.name;
}

function keyLine(r) {
  const s = r.stats;
  return s ? html`<b>${oneDecimal(s.pts)}</b> pts <b>${oneDecimal(s.reb)}</b> reb <b>${oneDecimal(s.ast)}</b> ast` : html`<span class="muted">No stats yet</span>`;
}

function drawer(r, extra) {
  const s = r.stats;
  const c = r.combine;
  const tiles = (list) => html`<dl class="tiles">${list.map(([k, v]) => html`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>`;
  return html`<div class="pr-drawer-inner">
    ${extra || ''}
    ${s ? html`<section><h4>Last season</h4>${tiles([['GP', s.gp], ['PTS', oneDecimal(s.pts)], ['REB', oneDecimal(s.reb)], ['AST', oneDecimal(s.ast)], ['FG%', pctText(s.fg_pct)], ['3P%', pctText(s.tp_pct)]])}</section>` : ''}
    ${c ? html`<section><h4>Combine</h4>${tiles([['Height', height(r.height)], ['Wingspan', height(c.wingspan)], ['Vertical', c.vertical + '"'], ['Sprint', two(c.sprint) + 's'], ['Agility', two(c.lane_agility) + 's'], ['Bench', c.bench + ' reps']])}</section>` : ''}
    ${r.ratings ? html`<section><h4>Ratings snapshot</h4><ul class="snap">${Object.entries(r.ratings).map(([k, v]) => html`<li><span>${ratingLabel(k)}</span>${meter(v, { label: ratingLabel(k), text: String(v) })}<b>${v}</b></li>`)}</ul></section>` : ''}
    ${r.blurb || r.note ? html`<section class="scout"><h4>Scout says</h4><p>${r.blurb || r.note}${r.blurb && r.note ? html` <span class="muted">${r.note}</span>` : ''}</p></section>` : ''}
  </div>`;
}

function row(r, i, { lead, sub, side, cls = '', style = '', extra = '' }) {
  const id = 'pr-' + i;
  return html`<article class="prospect ${cls} ${expandAll ? 'open' : ''}" style="--i:${Math.min(i, 12)};${style}">
    <div class="pr-head">
      ${lead}
      <span class="pr-av" data-av="${i}"></span>
      <div class="pr-id"><span class="pr-name">${nameOf(r)}</span><span class="pr-sub">${sub}</span></div>
      <span class="pr-key">${keyLine(r)}</span>
      ${side || ''}
      <button type="button" class="pr-toggle" aria-expanded="${expandAll}" aria-controls="${id}"><span class="sr-only">More about ${r.name}</span></button>
    </div>
    <div class="pr-drawer" id="${id}" ${expandAll ? '' : 'inert'}>${drawer(r, extra)}</div>
  </article>`;
}

function gradeChip(g) {
  return html`<span class="grade g-${String(g || '').charAt(0)}" title="Scout grade">${g}</span>`;
}

function stars(n) {
  return html`<span class="stars" aria-label="${n} star recruit">${'★'.repeat(n)}<i>${'★'.repeat(5 - n)}</i></span>`;
}

const VIEWS = {
  board: (d) => ({ title: 'Big board', note: 'College players ranked by the scouts.', rows: d.big_board, render: (r, i) => row(r, i, {
    lead: rankMark(r.rank, 'pr-rank'), sub: html`${r.pos} <span class="dotsep"></span> ${height(r.height)} <span class="dotsep"></span> ${school(r.from)}`,
    side: gradeChip(r.grade), cls: 'lv-college' }) }),
  results: (d) => ({ title: 'Draft results, season ' + d.results_season, note: 'Who went where.', rows: d.results, render: (r, i) => row(r, i, {
    lead: html`<span class="pr-pick"><small>R${r.round}</small>${r.pick}</span>`, sub: html`${r.pos} <span class="dotsep"></span> <span>to ${teamLink(teams, r.team)}</span>`,
    side: teams[r.team] ? html`<a class="pr-team" href="${teamHref(r.team, teams[r.team].league)}" style="--c:${teams[r.team].color}" aria-label="${teams[r.team].city} ${teams[r.team].nickname} team page">${teams[r.team].abbrev}</a>` : html`<span class="pr-team" style="--c:var(--ink-3)">${r.team}</span>`, cls: 'lv-pro', style: '--tc:' + (teams[r.team]?.color || 'var(--pro)'),
    extra: route(r.from, r.team, 'college', 'pro') }) }),
  signing: (d) => ({ title: 'Signing day', note: 'Prep seniors picking their college.', rows: d.signing_day, render: (r, i) => row(r, i, {
    lead: html`<span class="pr-rank">${i + 1}</span>`, sub: html`${r.pos} <span class="dotsep"></span> <span>${school(r.from)} to ${school(r.to)}</span>`,
    side: stars(r.stars || 3), cls: 'lv-prep',
    extra: route(r.from, r.to, 'prep', 'college') }) }),
};

function showList(view, data, id) {
  const v = VIEWS[id](data);
  mount(view, html`<div class="list-head"><h2>${v.title}</h2><span class="muted">${v.note}</span></div>
    <div class="pr-list">${v.rows.map(v.render)}</div>`);
  view.querySelectorAll('[data-av]').forEach((node) => {
    const r = v.rows[Number(node.dataset.av)];
    whenNear(node, () => { if (node.isConnected) mountSprite(node, r.avatar || null, { size: 44, crop: 'bust', seed: r.name, name: r.name }); });
  });
}

const two = (v) => (v == null ? '-' : Number(v).toFixed(2));

function showCombine(view, draft) {
  mount(view, html`<div class="list-head"><h2>Combine</h2><span class="muted">Measured at the combine. Tap a header to sort.</span></div>
    <section class="panel flush"><div id="dt"></div></section>`);
  createTable(document.getElementById('dt'), { caption: 'Combine', rows: draft.combine, sortKey: 'rank', sortDir: 'asc', columns: [
    { key: 'name', label: 'Prospect', left: true, render: nameOf }, { key: 'height', label: 'Height', render: (r) => height(r.height) },
    { key: 'wingspan', label: 'Wingspan', render: (r) => height(r.wingspan) }, { key: 'vertical', label: 'Vert (in)' },
    { key: 'sprint', label: 'Sprint (s)', render: (r) => two(r.sprint) }, { key: 'lane_agility', label: 'Agility (s)', render: (r) => two(r.lane_agility) }, { key: 'bench', label: 'Bench' },
  ] });
}

function setOpen(card, open) {
  card.classList.toggle('open', open);
  card.querySelector('.pr-toggle').setAttribute('aria-expanded', open);
  card.querySelector('.pr-drawer').toggleAttribute('inert', !open);
}

runPage(app, async () => {
  const [draft, universe] = await Promise.all([getJson('draft.json'), loadUniverse()]);
  teams = universe.teams;
  mount(app, html`<div class="page-head"><h1>Draft</h1><p>Season ${draft.season}. College players move up to the pros here. Prep seniors sign on signing day.</p></div>
    <div class="draft-bar"><div id="tabs"></div><button type="button" class="btn ghost small" id="expand-all" aria-pressed="false">Expand all</button></div>
    <div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const toggleAll = document.getElementById('expand-all');
  let current = 'board';
  const syncAll = () => {
    toggleAll.textContent = expandAll ? 'Collapse all' : 'Expand all';
    toggleAll.setAttribute('aria-pressed', expandAll);
    toggleAll.hidden = current === 'combine';
  };
  toggleAll.onclick = () => {
    expandAll = !expandAll;
    view.querySelectorAll('.prospect').forEach((card) => setOpen(card, expandAll));
    syncAll();
  };
  view.onclick = (e) => {
    if (e.target.closest('a')) return;
    const head = e.target.closest('.pr-head');
    if (!head) return;
    const card = head.closest('.prospect');
    setOpen(card, !card.classList.contains('open'));
  };
  const start = ['board', 'combine', 'signing', 'results'].includes(param('tab')) ? param('tab') : 'board';
  renderTabs(document.getElementById('tabs'), [
    { id: 'board', label: 'Big board' }, { id: 'combine', label: 'Combine' }, { id: 'signing', label: 'Signing day' }, { id: 'results', label: 'Results' },
  ], start, (id) => {
    current = id;
    setParams({ tab: id === 'board' ? '' : id });
    if (id === 'combine') showCombine(view, draft); else showList(view, draft, id);
    syncAll();
  }, { label: 'Draft sections', panelId: 'view' });
}, { empty: 'No draft board yet because the scouts are still stretching.' });
