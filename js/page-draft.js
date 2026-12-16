import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=4887853df1';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=f1078e2427';
import { settle } from './stats/availability.js?v=2f8de89c84';
import { failCard, stateCard } from './stats/states.js?v=69f9022e18';
import { initShell } from './lib/shell.js?v=3201227ae6';
import { renderTabs } from './lib/tabs.js?v=c41c697b3b';
import { createTable } from './lib/table.js?v=eebb46bc80';
import { height, oneDecimal, rankMark, ratingLabel, teamHref, teamLink } from './lib/format.js?v=017155518b';
import { mountSprite } from './lib/avatar-slot.js?v=ab74a8b180';
import { meter } from './charts/mini.js?v=8693187410';

const app = document.getElementById('app');
initShell('draft.html');

let teams = {};
let expandAll = false;
const school = (id) => teamLink(teams, id, teams[id]?.city || id);
const route = (from, to, a, b) => html`<p class="pr-route"><span class="badge lv-${a}">${teamLink(teams, from)}</span> <span aria-hidden="true">&rarr;</span> <span class="badge lv-${b}">${teamLink(teams, to)}</span></p>`;
const pctText = (v) => (v == null ? '-' : (v * 100).toFixed(1) + '%');

function nameOf(r) {
  return r.player_id ? html`<a href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a> <span class="pr-friend">★ Friend</span>` : r.name;
}

function keyLine(r) {
  const s = r.stats;
  if (s) return html`<b>${oneDecimal(s.pts)}</b> pts <b>${oneDecimal(s.reb)}</b> reb <b>${oneDecimal(s.ast)}</b> ast`;
  if (r.round) return r.from ? html`From ${school(r.from)}` : 'Round ' + r.round + ', pick ' + r.pick;
  return r.note || (r.to ? 'Signed' : '');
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
  const details = extra || r.stats || r.combine || r.ratings || r.blurb || r.note;
  return html`<article class="prospect ${cls} ${r.player_id ? 'pr-mate' : ''} ${expandAll && details ? 'open' : ''}" style="--i:${Math.min(i, 12)};${style}">
    <div class="pr-head">
      ${lead}
      <span class="pr-av" data-av="${i}"></span>
      <div class="pr-id"><span class="pr-name">${nameOf(r)}</span><span class="pr-sub">${sub}</span></div>
      <span class="pr-key">${keyLine(r)}</span>
      ${side || ''}
      ${details ? html`<button type="button" class="pr-toggle" aria-expanded="${expandAll}" aria-controls="${id}"><span class="sr-only">More about ${r.name}</span></button>` : ''}
    </div>
    <div class="pr-drawer" id="${id}" ${expandAll ? '' : 'inert'}>${drawer(r, extra)}</div>
  </article>`;
}

function gradeChip(g) {
  if (!g) return '';
  return html`<span class="grade g-${String(g || '').charAt(0)}" title="Scout grade">${g}</span>`;
}

function stars(n) {
  return html`<span class="stars" aria-label="${n} star recruit">${'★'.repeat(n)}<i>${'★'.repeat(5 - n)}</i></span>`;
}

const VIEWS = {
  board: (d) => ({ title: 'Big board', note: d.big_board.length + ' College prospects', rows: d.big_board, render: (r, i) => row(r, i, {
    lead: rankMark(r.rank, 'pr-rank'), sub: html`${r.pos} <span class="dotsep"></span> ${height(r.height)} <span class="dotsep"></span> ${school(r.from)}`,
    side: gradeChip(r.grade), cls: 'lv-college' }) }),
  results: (d) => ({ title: 'Draft results', note: 'Final' + (d.results_season ? ' · Class of ' + d.results_season : ''), rows: d.results, render: (r, i) => row(r, i, {
    lead: html`<span class="pr-pick"><small>R${r.round}</small>${r.pick}</span>`, sub: html`${r.pos} <span class="dotsep"></span> <span>to ${teamLink(teams, r.team)}</span>`,
    side: teams[r.team] ? html`<a class="pr-team" href="${teamHref(r.team, teams[r.team].league)}" style="--c:${teams[r.team].color}" aria-label="${teams[r.team].city} ${teams[r.team].nickname} team page">${teams[r.team].abbrev}</a>` : html`<span class="pr-team" style="--c:var(--ink-3)">${r.team}</span>`, cls: 'lv-pro', style: '--tc:' + (teams[r.team]?.color || 'var(--pro)'),
    extra: r.from ? route(r.from, r.team, 'college', 'pro') : '' }) }),
  signing: (d) => ({ title: 'Signing day',
    note: d.showProjection ? 'Projected Prep class. College choices come after the season.' :
      'Final college choices' + (d.signing_season ? ' · Class of ' + d.signing_season : ''),
    rows: d.showProjection ? d.signing_projection : d.signing_day, render: (r, i) => row(r, i, {
    lead: html`<span class="pr-rank">${r.rank || i + 1}</span>`, sub: html`${r.pos} <span class="dotsep"></span> <span>${school(r.from)} ${r.to ? html`to ${school(r.to)}` : ''}</span>`,
    side: r.stars ? stars(r.stars) : gradeChip(r.grade), cls: 'lv-prep',
    extra: r.from && r.to ? route(r.from, r.to, 'prep', 'college') : '' }) }),
};

function emptyTab(view, id, draft) {
  if (draft.unposted) {
    return stateCard(view, { tone: 'wait', badge: 'Not posted yet', title: 'Draft not posted yet',
      text: 'Boards, combine numbers and signings show up here once the scouts publish them. Usually after a nightly sim.',
      actions: [['players.html', 'Meet the players', true]], retry: () => location.reload() });
  }
  const copy = {
    board: ['The scouts are watching', 'College prospects will appear here as soon as the board is ready.'],
    signing: ['No signings yet', 'Look here for Prep seniors and their college choices.'],
    combine: ['The gym is quiet', 'Sprint times, jumps and wingspans will appear once the scouts rank the class.'],
    results: draft.results_season || draft.status === 'done'
      ? ['No picks recorded', 'There are no published picks for this class.']
      : ['No draft has happened yet.', 'First one is after this season.'],
  };
  const [title, text] = copy[id];
  mount(view, html`<section class="panel pr-empty" role="status"><img src="img/logo.svg" width="56" height="56" alt="">
    <h2>${title}</h2><p>${text}</p><a class="btn small" href="players.html">Meet the players</a></section>`);
}

const city = (id) => teams[id]?.city || id;

function friendStatus(r, id, total, projected) {
  if (id === 'results') return 'Round ' + r.round + ', pick ' + r.pick + (r.team ? ' to ' + city(r.team) : '');
  if (id === 'signing' && !projected) return r.to ? 'Signed with ' + city(r.to) : 'Still deciding';
  const rank = r.rank ? '#' + r.rank + ' of ' + total : '';
  if (id === 'combine') return [rank, r.vertical != null ? r.vertical + '" vertical' : ''].filter(Boolean).join(' · ');
  return [rank + (id === 'signing' ? ' projected' : ''), r.grade ? 'Grade ' + r.grade : r.stars ? r.stars + '-star' : ''].filter(Boolean).join(' · ');
}

function shortcuts(rows, id, projected = false) {
  const friends = rows.filter((r) => r.player_id);
  if (!friends.length) return '';
  return html`<div class="pr-jump"><b>${friends.length > 1 ? 'Your friends' : 'Your friend'}</b>${friends.map((r) => html`<button type="button" data-jump="${r.player_id}">
    <span class="pr-jump-name">${r.name} <span aria-hidden="true">↓</span></span><span class="pr-jump-st">${friendStatus(r, id, rows.length, projected)}</span></button>`)}</div>`;
}

function otherClass(data) {
  const other = data.showProjection ? data.signing_day : data.signing_projection;
  const friends = other.filter((r) => r.player_id);
  if (!friends.length) return '';
  const status = (r) => (data.showProjection ? (r.to ? 'Signed with ' + city(r.to) : 'Signed') + ' in ' + data.signing_season
    : [(r.rank ? '#' + r.rank + ' in' : 'In') + ' the ' + data.season + ' class', r.grade ? 'Grade ' + r.grade : ''].filter(Boolean).join(' · '));
  const where = data.showProjection ? data.signing_season + ' signings' : data.season + ' projections';
  return html`<div class="pr-other">${friends.map((r) => html`<p><button type="button" class="btn ghost small" data-class="${data.showProjection ? 'final' : 'next'}">See ${r.name} in ${where}</button>
    <span class="muted">${status(r)}</span></p>`)}</div>`;
}

function showList(view, data, id) {
  const v = VIEWS[id](data);
  const switchClass = id === 'signing' && data.signing_day.length && data.signing_projection.length;
  mount(view, html`<div class="list-head"><h2 class="sr-only">${v.title}</h2><span class="muted">${v.note}</span></div>
    ${switchClass ? html`<div class="seg pr-class" role="group" aria-label="Signing class">
      <button type="button" data-class="final" aria-pressed="${!data.showProjection}">${data.signing_season} signed</button>
      <button type="button" data-class="next" aria-pressed="${data.showProjection}">${data.season} projected</button>
    </div>` : ''}
    ${shortcuts(v.rows, id, data.showProjection) || (switchClass ? otherClass(data) : '')}<div class="pr-list">${v.rows.map(v.render)}</div>`);
  view.querySelectorAll('[data-av]').forEach((node) => {
    const r = v.rows[Number(node.dataset.av)];
    whenNear(node, () => { if (node.isConnected) mountSprite(node, r.avatar || null, { size: 44, crop: 'bust', seed: r.name, name: r.name }); });
  });
}

const two = (v) => (v == null ? '-' : Number(v).toFixed(2));

function showCombine(view, draft) {
  const sorts = [['rank:ascending', 'Board rank'], ['height:descending', 'Tallest'], ['wingspan:descending', 'Longest wingspan'], ['vertical:descending', 'Best vertical'],
    ['sprint:ascending', 'Fastest sprint'], ['lane_agility:ascending', 'Quickest agility'], ['bench:descending', 'Most bench reps']];
  mount(view, html`<div class="list-head"><h2 class="sr-only">Combine</h2><span class="muted">Simulated measurements.</span></div>
    ${shortcuts(draft.combine, 'combine')}
    <label class="pr-sort"><span>Sort by</span><select id="pr-sort">${sorts.map(([v, label]) => html`<option value="${v}">${label}</option>`)}</select></label>
    <section class="panel flush"><div id="dt"></div></section>`);
  view.querySelector('#pr-sort').onchange = (e) => {
    const [key, dir] = e.target.value.split(':');
    const th = () => view.querySelector(`#dt th:has([data-sort="${key}"])`);
    for (let i = 0; i < 2 && th()?.getAttribute('aria-sort') !== dir; i++) th().querySelector('button').click();
  };
  createTable(document.getElementById('dt'), { caption: 'Combine', rows: draft.combine, rowClass: (r) => r.player_id ? 'pr-mate' : '',
    sortKey: 'rank', sortDir: 'asc', columns: [
    { key: 'rank', label: '#', strong: true },
    { key: 'name', label: 'Prospect', left: true, render: nameOf }, { key: 'height', label: 'Height', render: (r) => height(r.height) },
    { key: 'wingspan', label: 'Wingspan', render: (r) => height(r.wingspan) }, { key: 'vertical', label: 'Vert (in)' },
    { key: 'sprint', label: 'Sprint (s)', render: (r) => two(r.sprint) }, { key: 'lane_agility', label: 'Agility (s)', render: (r) => two(r.lane_agility) }, { key: 'bench', label: 'Bench' },
  ] });
}

function setOpen(card, open) {
  if (!card.querySelector('.pr-toggle')) return;
  card.classList.toggle('open', open);
  card.querySelector('.pr-toggle').setAttribute('aria-expanded', open);
  card.querySelector('.pr-drawer').toggleAttribute('inert', !open);
}

async function loadDraft() {
  const [got, universe] = await Promise.all([settle(getJson('draft.json')), loadUniverse({ orEmpty: true })]);
  if (got.error && got.error.status !== 404) {
    mount(app, html`<div class="page-head"><h1>Draft</h1></div><div id="view"></div>`);
    return failCard(document.getElementById('view'), 'The draft board did not load. Your player is safe.', {
      retry: () => runPage(app, loadDraft), links: [['players.html', 'Meet the players']] });
  }
  const draft = { ...got.data, unposted: !!got.error };
  for (const key of ['big_board', 'combine', 'signing_day', 'signing_projection', 'results']) {
    if (!Array.isArray(draft[key])) draft[key] = [];
  }
  draft.showProjection = !draft.signing_day.length;
  const measurements = new Map(draft.combine.map((r) => [r.rank, r]));
  draft.big_board = draft.big_board.map((r) => {
    const c = measurements.get(r.rank);
    return c?.name === r.name ? { ...r, combine: r.combine || c } : r;
  });
  teams = universe.teams;
  const season = draft.season || universe.universe.season;
  const status = { projected: 'Projected, updates after every sim', open: 'Board locked', done: 'Draft complete' };
  const lists = { board: draft.big_board, combine: draft.combine, results: draft.results,
    signing: draft.showProjection ? draft.signing_projection : draft.signing_day };
  mount(app, html`<div class="page-head"><h1>Draft</h1><p>${season ? `Season ${season}` : 'College prospects'}<span id="pr-status" class="status-pill"></span></p></div>
    <div class="draft-bar"><div id="tabs"></div><button type="button" class="btn ghost small" id="expand-all" aria-pressed="false">Expand all</button></div>
    <div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const toggleAll = document.getElementById('expand-all');
  const syncAll = () => {
    toggleAll.textContent = expandAll ? 'Collapse all' : 'Expand all';
    toggleAll.setAttribute('aria-pressed', expandAll);
    toggleAll.hidden = !view.querySelector('.pr-toggle');
  };
  toggleAll.onclick = () => {
    expandAll = !expandAll;
    view.querySelectorAll('.prospect').forEach((card) => setOpen(card, expandAll));
    syncAll();
  };
  view.onclick = (e) => {
    const choice = e.target.closest('[data-class]');
    if (choice) {
      draft.showProjection = choice.dataset.class === 'next';
      showList(view, draft, 'signing');
      view.querySelector('[data-class][aria-pressed="true"]').focus({ preventScroll: true });
      syncAll();
      return;
    }
    const jump = e.target.closest('[data-jump]');
    if (jump) {
      const link = [...view.querySelectorAll('.pr-mate a')].find((a) => a.getAttribute('href') === 'player.html?id=' + encodeURIComponent(jump.dataset.jump));
      const card = link?.closest('.prospect');
      if (card) {
        expandAll = false;
        view.querySelectorAll('.prospect.open').forEach((other) => { if (other !== card) setOpen(other, false); });
        setOpen(card, true);
        syncAll();
      }
      link?.focus({ preventScroll: true });
      (card || link)?.scrollIntoView({ block: 'start', inline: 'nearest' });
      return;
    }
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
    setParams({ tab: id === 'board' ? '' : id });
    const badge = document.getElementById('pr-status');
    badge.textContent = lists[id].length && ['board', 'combine'].includes(id) ? status[draft.status] || '' : '';
    if (!lists[id].length) emptyTab(view, id, draft);
    else if (id === 'combine') showCombine(view, draft);
    else showList(view, draft, id);
    syncAll();
  }, { label: 'Draft sections', panelId: 'view' });
}

runPage(app, loadDraft);
