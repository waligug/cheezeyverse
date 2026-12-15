import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=1c847fcb15';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { LEVELS, honor, oneDecimal, plural, teamAbbr, teamHref } from './lib/format.js?v=33de6c4aba';
import { mountSprite } from './lib/avatar-slot.js?v=8857675254';
import { friendsOnly, mountFriendToggle } from './lib/friend-filter.js?v=0df6534881';
import { PARTS, TOP, boardRows, defaultLeague, gapText, isFriendRow, leaguesOf, seasonRule, valueText } from './stats/records.js?v=5712d20be7';

const app = document.getElementById('app');
initShell('records.html');

let avatars = {};
let teams = {};
let friendIds = new Set();
const VIEWS = { career: 'career', season: 'season', game: 'game', hof: 'hof' };
const ARCHIVE = 'archive/v1/index.html';

function nameCell(r) {
  if (!r.player_id) return html`<span class="rb-name plain">${r.name}</span>`;
  return html`<a class="rb-name" href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a>`;
}

function paintAvatars(root) {
  root.querySelectorAll('[data-av]').forEach((node) => {
    whenNear(node, () => { if (node.isConnected) mountSprite(node, avatars[node.dataset.av] || null, { size: 64, crop: node.dataset.crop || 'bust', seed: node.dataset.seed || node.dataset.av, name: node.dataset.name || '' }); });
  });
}

function meta(r, part, live = false) {
  if (part === 'career') return html`${r.span} <span class="dotsep"></span> ${plural(r.gp, 'game')}`;
  if (part === 'season') {
    return html`${r.season}${r.team ? html` <span class="dotsep"></span> ${teamAbbr(teams, r.team)}` : ''} <span class="dotsep"></span> ${r.gp} games${live && r.live ? html` <span class="rb-live">So far</span>` : ''}`;
  }
  return html`${r.season} <span class="dotsep"></span> Day ${r.day}${r.opp ? html` vs ${teamAbbr(teams, r.opp)}` : ''}`;
}

function rankLabel(r, ties) {
  return (ties.get(r.rank) > 1 ? 'T' : '') + r.rank;
}

function rowHtml(r, part, top, ties, only, table, live) {
  const friend = isFriendRow(r, friendIds);
  const medal = !only && r.rank <= 3 ? 'medal m' + r.rank : '';
  const width = top > 0 ? Math.max(3, (r.value / top) * 100) : 0;
  return html`<li class="${medal} ${friend ? 'is-friend' : ''}">
    <span class="rb-rank" title="${only ? 'League rank' : ''}">${only ? '#' + r.rank : rankLabel(r, ties)}</span>
    <span class="rb-who">${nameCell(r)}<span class="rb-meta">${meta(r, part, live)}</span>
      ${only && r.rank > TOP ? html`<span class="rb-gap">${gapText(r, table, part)}</span>` : ''}</span>
    <b class="rb-val">${valueText(r.value, part)}</b>
    <span class="rb-bar" style="--w:${width.toFixed(1)}%" aria-hidden="true"></span>
  </li>`;
}

function board(table, part, i, only) {
  const rows = boardRows(table, { friends: only, friendIds });
  const lead = (table.rows || [])[0];
  const top = lead?.value || 0;
  const ties = new Map();
  for (const r of table.rows || []) ties.set(r.rank, (ties.get(r.rank) || 0) + 1);
  const id = 'rb-' + part + '-' + table.key;
  const live = new Set((table.rows || []).map((r) => r.season)).size > 1;
  const rest = only ? rows : rows.slice(1, TOP);
  const tied = only ? 0 : rows.length - TOP;
  let body;
  if (!lead) body = html`<p class="rb-none">${part === 'season' ? 'Nobody has played enough games yet.' : 'Nobody on this board yet.'}</p>`;
  else if (only && !rows.length) body = html`<p class="rb-none">No friends on this board yet. The record is ${valueText(lead.value, part)}.</p>`;
  else {
    body = html`${only ? html`<p class="rb-ref">Record: <b>${valueText(lead.value, part)}</b> by ${nameCell(lead)}</p>` : html`
      <div class="rb-hold ${isFriendRow(lead, friendIds) ? 'is-friend' : ''}">
        <span class="rb-av" data-av="${lead.player_id || ''}" data-seed="${lead.name}" data-name="${lead.name}"></span>
        <span class="rb-hold-who"><span class="rb-crown">${ties.get(1) > 1 ? 'Shared record' : 'Record'}</span>${nameCell(lead)}<span class="rb-meta">${meta(lead, part, live)}</span></span>
        <b class="rb-big">${valueText(lead.value, part)}</b>
      </div>`}
      ${rest.length ? html`<ol class="rb-list">${rest.map((r) => rowHtml(r, part, top, ties, only, table, live))}</ol>` : ''}
      ${tied > 0 ? html`<p class="rb-tied">Plus ${tied} more tied inside the top 10.</p>` : ''}
      ${!only && rest.length > 4 ? html`<button type="button" class="rb-more" aria-expanded="false" data-n="${rest.length + 1}">Show top ${rest.length + 1}</button>` : ''}`;
  }
  return html`<section class="panel rb" style="--i:${i}" aria-labelledby="${id}">
    <div class="rb-head"><h2 id="${id}">${table.label}</h2></div>${body}</section>`;
}

function intro(league, part) {
  const r = league.rules || {};
  const when = r.final ? 'final' : r.played ? r.played + ' of ' + r.length + ' games played' : 'not started';
  const note = {
    career: html`Totals from every v2 season a player spent in the ${LEVELS[league.key] || league.name} league. Older history lives in the <a href="${ARCHIVE}">v1 archive</a>.`,
    season: html`${seasonRule(r)}${r.final ? '' : ' Marks from this season can still move.'}`,
    game: html`Regular-season games only. Each player's best game is listed once.`,
  }[part];
  return html`<div class="rb-intro lv-${league.key}">
    <p class="rb-kicker"><span class="rb-dot"></span><b>${league.name}</b><span>${league.season} season, ${when}</span></p>
    <p class="rb-note">${note}</p></div>`;
}

function leagueView(view, league, part, only, leagues, go) {
  const tables = league[PARTS[part].key] || [];
  if (only && !tables.some((t) => boardRows(t, { friends: true, friendIds }).length)) {
    const elsewhere = leagues.filter((l) => l.key !== league.key && (l[PARTS[part].key] || []).some((t) => boardRows(t, { friends: true, friendIds }).length));
    mount(view, html`${intro(league, part)}<div class="panel empty rb-empty"><p>None of your friends are on the ${LEVELS[league.key] || league.name} boards yet.</p>
      ${elsewhere.length ? html`<p class="rb-go">${elsewhere.map((l) => html`<button type="button" class="btn small ghost" data-go="${l.key}">See ${LEVELS[l.key] || l.name}</button>`)}</p>` : ''}</div>`);
    view.onclick = (e) => { const b = e.target.closest('[data-go]'); if (b) go(b.dataset.go); };
    return;
  }
  mount(view, html`${intro(league, part)}<div class="rb-grid">${tables.map((t, i) => board(t, part, i, only))}</div>`);
  paintAvatars(view);
  view.onclick = (e) => {
    const more = e.target.closest('.rb-more');
    if (!more) return;
    const card = more.closest('.rb');
    const open = card.classList.toggle('all');
    more.setAttribute('aria-expanded', open);
    more.textContent = 'Show top ' + (open ? 5 : more.dataset.n);
  };
}

function teamDots(list) {
  return (list || []).map((id) => {
    const t = teams[id];
    return t ? html`<a class="pl-team" href="${teamHref(id, t.league)}" style="--c:${t.color}" title="${t.city} ${t.nickname}">${t.abbrev}</a>`
      : html`<span class="pl-team" style="--c:var(--ink-3)">${id}</span>`;
  });
}

function plaque(m, i) {
  const c = m.career || {};
  const line = [['PTS', c.pts], ['REB', c.reb], ['AST', c.ast]].filter(([, v]) => v != null);
  const teamNames = (m.teams || []).map((id) => (teams[id] ? html`<a class="tlink" href="${teamHref(id, teams[id].league)}" tabindex="-1">${teams[id].city} ${teams[id].nickname}</a>` : id));
  return html`<article class="plaque" style="--i:${i}">
    <div class="plaque-inner">
      <div class="face front">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <div class="pl-stage"><span class="pl-av" data-av="${m.player_id || 'hof:' + m.name}" data-seed="${m.name}" data-name="${m.name}"></span></div>
        <h3>${m.name}</h3>
        <p class="pl-meta">${[m.pos, m.years].filter(Boolean).join(' · ')}</p>
        ${m.teams?.length ? html`<div class="pl-teams">${teamDots(m.teams)}</div>` : ''}
        ${line.length ? html`<dl class="pl-line">${line.map(([k, v]) => html`<div><dt>${k}</dt><dd>${oneDecimal(v)}</dd></div>`)}</dl>` : ''}
        ${m.honors?.length ? html`<ul class="pl-honors">${m.honors.slice(0, 3).map((h) => html`<li>${honor(h)}</li>`)}</ul>` : ''}
        <button type="button" class="flip" aria-expanded="false">Read the story</button>
      </div>
      <div class="face back" aria-hidden="true">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <p class="pl-quote">${m.blurb}</p>
        ${c.gp ? html`<p class="pl-sum">${m.name} played ${c.gp} games${m.years ? ' from ' + m.years.replace('-', ' to ') : ''}${c.pts != null ? html`, averaging ${oneDecimal(c.pts)} points, ${oneDecimal(c.reb)} rebounds and ${oneDecimal(c.ast)} assists` : ''}.</p>` : ''}
        ${teamNames.length ? html`<ol class="pl-path">${teamNames.map((n, k) => html`<li class="lv-${['prep', 'college', 'pro'][k] || 'pro'}">${n}</li>`)}</ol>` : ''}
        <div class="pl-actions">
          ${m.player_id ? html`<a class="btn small" href="player.html?id=${encodeURIComponent(m.player_id)}" tabindex="-1">Player page</a>` : ''}
          <button type="button" class="flip back-btn" tabindex="-1">Back</button>
        </div>
      </div>
    </div>
  </article>`;
}

function hallOfFame(view, records) {
  const list = [...records.hall_of_fame].sort((a, b) => b.class - a.class);
  if (!list.length) {
    mount(view, html`<div class="panel empty">No one has been inducted yet. The first class is coming.</div>`);
    return;
  }
  mount(view, html`<div class="hof-head"><p><b>${list.length}</b> legends enshrined. Tap a plaque to read their story, then tap anywhere to flip it back.</p></div>
    <div class="hof-grid">${list.map(plaque)}</div>`);
  for (const m of list) if (m.avatar) avatars[m.player_id || 'hof:' + m.name] ||= m.avatar;
  paintAvatars(view);
  view.onclick = (e) => {
    const card = e.target.closest('.plaque');
    if (!card || e.target.closest('a')) return;
    const wasOpen = card.classList.contains('flipped');
    closePlaques(card);
    setFlip(card, !wasOpen);
  };
}

function setFlip(card, open, focus = true) {
  card.classList.toggle('flipped', open);
  card.querySelector('.front .flip').setAttribute('aria-expanded', open);
  card.querySelector('.back').setAttribute('aria-hidden', !open);
  card.querySelector('.front').toggleAttribute('inert', open);
  card.querySelectorAll('.back a, .back button').forEach((el) => { el.tabIndex = open ? 0 : -1; });
  if (focus) (open ? card.querySelector('.back-btn') : card.querySelector('.front .flip')).focus({ preventScroll: true });
}

function closePlaques(except, focus = false) {
  document.querySelectorAll('.plaque.flipped').forEach((card) => { if (card !== except) setFlip(card, false, focus); });
}

document.addEventListener('pointerdown', (e) => {
  if (!e.target.closest('.plaque') && !e.target.closest('.tabs, [role="tablist"]')) closePlaques();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePlaques(null, true);
});

runPage(app, async () => {
  const [records, universe, index] = await Promise.all([getJson('records.json'), loadUniverse(), getJson('players/index.json').catch(() => ({ players: [] }))]);
  teams = universe.teams;
  const players = index.players || [];
  avatars = Object.fromEntries(players.filter((p) => p.avatar).map((p) => [p.id, p.avatar]));
  friendIds = new Set(players.filter((p) => p.friend).map((p) => p.id));
  const leagues = leaguesOf(records);
  const state = { league: defaultLeague(leagues, players, param('league')), tab: VIEWS[param('tab')] || (leagues.length ? 'career' : 'hof') };

  mount(app, html`<div class="page-head"><h1>Records</h1><p>The best marks in each league. Tap a name to open their card.</p></div>
    <div class="page-tabs"><div id="league-tabs"></div><div id="view-tabs"></div></div>
    <div class="ff-bar" id="rec-ff"></div><div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const bar = document.getElementById('rec-ff');
  const leagueTabs = document.getElementById('league-tabs');

  const show = () => {
    const hof = state.tab === 'hof';
    setParams({ league: hof ? '' : state.league, tab: state.tab === 'career' ? '' : state.tab });
    bar.hidden = hof;
    leagueTabs.hidden = hof;
    view.onclick = null;
    const league = leagues.find((l) => l.key === state.league);
    if (hof) return hallOfFame(view, records);
    if (!league) return mount(view, html`<div class="panel empty">Records start after the first night of games.</div>`);
    leagueView(view, league, state.tab, friendsOnly(), leagues, pick);
  };
  const drawLeagues = () => renderTabs(leagueTabs, leagues.map((l) => ({ id: l.key, label: LEVELS[l.key] || l.name, className: 'lv-' + l.key })),
    state.league, (id) => { state.league = id; show(); }, { label: 'League', panelId: 'view' });
  const pick = (key) => { state.league = key; drawLeagues(); leagueTabs.querySelector('[aria-selected="true"]')?.focus(); };

  mountFriendToggle(bar, show);
  if (leagues.length) drawLeagues();
  else leagueTabs.hidden = true;
  const viewTabs = [...(leagues.length ? [{ id: 'career', label: 'Career' }, { id: 'season', label: 'Season' }, { id: 'game', label: 'One game' }] : []),
    { id: 'hof', label: 'Hall of Fame' }];
  renderTabs(document.getElementById('view-tabs'), viewTabs, state.tab, (id) => { state.tab = id; show(); }, { label: 'Record type', panelId: 'view', className: 'sub' });
}, { empty: 'Nobody has set any records yet, which means the first one could be yours.' });
