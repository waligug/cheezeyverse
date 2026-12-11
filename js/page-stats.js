import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=50f97f476d';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { createTable } from './lib/table.js?v=3dd900454b';
import { decode, trueShooting } from './stats/calc.js?v=ecbfbfb59a';
import { LEVELS, height, oneDecimal, pct, playerLink, teamAbbr, teamCell, teamLink, teamName } from './lib/format.js?v=33de6c4aba';

const app = document.getElementById('app');
initShell('stats.html');

const VIEWS = [
  { id: 'players', label: 'Player stats', sub: 'Every player, every column, sortable', file: 'stats' },
  { id: 'teams', label: 'Team stats', sub: 'Offense, defense and shooting by team', file: 'leaders' },
  { id: 'playoffs', label: 'Playoff bracket', sub: 'Every round and series', file: 'champions' },
  { id: 'awards', label: 'Awards', sub: 'MVP, all-league teams, contests, player of the week', file: 'awards' },
  { id: 'champions', label: 'Champions', sub: 'Every title and finals MVP', file: 'champions' },
  { id: 'rosters', label: 'Rosters', sub: 'Every team, every player', file: 'rosters' },
  { id: 'moves', label: 'Transactions', sub: 'Signings, cuts and trades', file: 'transactions' },
];
const LINKS = [
  { label: 'Standings', sub: 'Full table with home, road and last 10', href: (lg) => 'leagues.html?league=' + lg + '&tab=standings' },
  { label: 'Schedule & box scores', sub: 'Every game, tap a score for the box', href: (lg) => 'leagues.html?league=' + lg + '&tab=schedule' },
  { label: 'Leaders', sub: 'Quick look at the top 10', href: (lg) => 'leagues.html?league=' + lg + '&tab=leaders' },
  { label: 'Draft', sub: 'Big board and draft results', href: () => 'draft.html' },
  { label: 'Records', sub: 'All-time leaders and Hall of Fame', href: () => 'records.html' },
];

const empty = (text) => html`<div class="panel empty">${text}</div>`;
const per = (v, gp) => (gp ? v / gp : 0);
const rate = (a, b) => (b ? a / b : null);

function indexView(host, league) {
  const inner = (label, sub) => html`<b>${label}</b><small>${sub}</small>`;
  mount(host, html`<section class="panel"><div class="panel-title"><h2>${LEVELS[league]} index</h2></div>
    <div class="idx-tiles">${VIEWS.map((v) => html`<button type="button" class="idx-tile" data-view="${v.id}">${inner(v.label, v.sub)}</button>`)}
    ${LINKS.map((l) => html`<a class="idx-tile ext" href="${l.href(league)}">${inner(l.label, l.sub)}</a>`)}</div></section>`);
  host.querySelector('.idx-tiles').onclick = (e) => {
    const b = e.target.closest('[data-view]');
    if (b) document.getElementById('tab-view-' + b.dataset.view).click();
  };
}

function playersView(host, stats, teams) {
  if (!stats?.rows?.length) return mount(host, empty('Player stats show up after the first night of games.'));
  const rows = decode(stats).map((p) => ({ ...p, fg_pct: rate(p.fgm, p.fga), tp_pct: rate(p.tpm, p.tpa), ft_pct: rate(p.ftm, p.fta), ts: trueShooting(p) }));
  mount(host, html`<section class="panel flush"><div class="panel-title"><h2>Player stats</h2>
    <div class="seg" role="radiogroup" aria-label="Per game or totals" id="ps-mode">
      <button type="button" role="radio" data-mode="pg" aria-checked="true">Per game</button>
      <button type="button" role="radio" data-mode="tot" aria-checked="false">Totals</button></div></div><div id="ps"></div></section>`);
  const seg = host.querySelector('#ps-mode');
  const draw = (mode) => {
    const num = (key) => ({ key, sortValue: (r) => (mode === 'pg' ? per(r[key], r.gp) : r[key]),
      render: (r) => (mode === 'pg' ? oneDecimal(per(r[key], r.gp)) : r[key]) });
    const pc = (key, label) => ({ key, label, render: (r) => (r[key] == null ? '-' : pct(r[key])), extra: true });
    createTable(host.querySelector('#ps'), {
      caption: 'Player stats', rows, sortKey: 'pts', rowClass: (r) => (r.friend ? 'mine' : ''),
      columns: [
        { key: 'name', label: 'Player', render: (r) => playerLink(r.id, r.name, !!r.friend), strong: true },
        { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
        { key: 'pos', label: 'Pos', left: true, extra: true },
        { key: 'gp', label: 'GP' }, { key: 'gs', label: 'GS', extra: true },
        { ...num('min'), label: 'Min', extra: true }, { ...num('pts'), label: 'Pts', strong: true },
        { ...num('reb'), label: 'Reb' }, { ...num('ast'), label: 'Ast' },
        { ...num('stl'), label: 'Stl', extra: true }, { ...num('blk'), label: 'Blk', extra: true },
        { ...num('tov'), label: 'TO', extra: true }, { ...num('oreb'), label: 'OReb', extra: true },
        { ...num('tpm'), label: '3PM', extra: true }, { ...num('pf'), label: 'PF', extra: true },
        pc('fg_pct', 'FG%'), pc('tp_pct', '3P%'), pc('ft_pct', 'FT%'), pc('ts', 'TS%'),
      ],
    });
  };
  seg.onclick = (e) => {
    const b = e.target.closest('[data-mode]');
    if (!b) return;
    seg.querySelectorAll('button').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
    draw(b.dataset.mode);
  };
  draw('pg');
}

const TEAM_COLS = { Points: 'pts', 'Points Allowed': 'opp', Rebounds: 'reb', Assists: 'ast', Steals: 'stl', Blocks: 'blk', Turnovers: 'tov', 'FG%': 'fg', '3P%': 'tp', 'FT%': 'ft' };

function teamsView(host, leaders, standings, teams) {
  const byTeam = {};
  for (const t of standings?.teams || []) byTeam[t.team] = { team: t.team, w: t.w, l: t.l, pct: t.pct, diff: t.ppg - t.opp_ppg };
  for (const cat of leaders?.team_categories || []) {
    const key = TEAM_COLS[cat.label];
    if (key) for (const r of cat.rows) (byTeam[r.team] ||= { team: r.team })[key] = r.value;
  }
  const rows = Object.values(byTeam);
  if (!rows.length) return mount(host, empty('Team stats show up after the first night of games.'));
  const n = (key, label, extra = false) => ({ key, label, extra, render: (r) => (r[key] == null ? '-' : oneDecimal(r[key])) });
  const p = (key, label) => ({ key, label, extra: true, render: (r) => (r[key] == null ? '-' : r[key] > 1 ? oneDecimal(r[key]) : pct(r[key])) });
  mount(host, html`<section class="panel flush"><div class="panel-title"><h2>Team stats</h2><span class="muted">Per game</span></div><div id="ts"></div></section>`);
  createTable(host.querySelector('#ts'), {
    caption: 'Team stats', rows, sortKey: 'pct',
    columns: [
      { key: 'team', label: 'Team', render: (r) => teamCell(teams, r.team), sortValue: (r) => teamName(teams, r.team), strong: true },
      { key: 'w', label: 'W' }, { key: 'l', label: 'L' }, { key: 'pct', label: 'PCT', render: (r) => (r.pct == null ? '-' : pct(r.pct)), extra: true },
      n('pts', 'Pts'), n('opp', 'Opp'),
      { key: 'diff', label: 'Diff', render: (r) => (r.diff == null ? '-' : (r.diff > 0 ? '+' : '') + r.diff.toFixed(1)) },
      n('reb', 'Reb', true), n('ast', 'Ast', true), n('stl', 'Stl', true), n('blk', 'Blk', true), n('tov', 'TO', true),
      p('fg', 'FG%'), p('tp', '3P%'), p('ft', 'FT%'),
    ],
  });
}

function playoffsView(host, champs, teams) {
  const po = champs?.playoffs;
  if (!po?.rounds?.length) return mount(host, empty('The bracket fills in when the playoffs start.'));
  const side = (s, won) => html`<div class="br-side ${won ? 'won' : ''}"><span class="br-seed">${s.seed ?? ''}</span>${teamCell(teams, s.team)}<b class="num">${s.wins}</b></div>`;
  mount(host, html`<section class="panel"><div class="panel-title"><h2>${po.season} playoffs</h2></div>
    <div class="bracket">${po.rounds.map((r) => html`<div class="br-round"><p class="caption">${r.name}</p>
      ${r.series.map((s) => html`<div class="br-series">${side(s.a, s.a.wins > s.b.wins)}${side(s.b, s.b.wins > s.a.wins)}</div>`)}</div>`)}</div></section>`);
}

const AWARD_GROUPS = [['major', 'Season awards'], ['all_league', 'All-League'], ['all_defense', 'All-Defense'], ['all_rookie', 'All-Rookie'], ['contest', 'All-Star contests']];
const TIERS = ['First team', 'Second team', 'Third team'];

function awardsView(host, awards, teams) {
  const list = awards?.season_awards || [];
  const weekly = (awards?.weekly || []).flatMap((w) => w.rows);
  if (!list.length && !weekly.length) return mount(host, empty('Awards are handed out at the end of the season. Player of the week starts after week one.'));
  const who = (a) => html`${playerLink(a.player_id, a.name)} <span class="muted">${a.pos || ''}</span> ${teamAbbr(teams, a.team)}`;
  const group = ([key, title]) => {
    const rows = list.filter((a) => a.group === key);
    if (!rows.length) return '';
    const tiers = key === 'major' || key === 'contest' ? [null] : [...new Set(rows.map((a) => a.tier))].sort();
    return html`<section class="panel"><div class="panel-title"><h3>${title}</h3><span class="muted">${awards.season}</span></div>
      ${tiers.map((t) => html`${t == null ? '' : html`<p class="caption">${TIERS[t - 1] || 'Team ' + t}</p>`}
      <ul class="aw-list">${rows.filter((a) => t == null || a.tier === t).map((a) => html`<li>${t == null ? html`<span class="aw-name">${a.award}</span>` : ''}<span>${who(a)}</span></li>`)}</ul>`)}</section>`;
  };
  mount(host, html`<div class="grid two">${AWARD_GROUPS.map(group)}</div>
    ${weekly.length ? html`<section class="panel flush"><div class="panel-title"><h3>Player of the week</h3></div><div id="potw"></div></section>` : ''}`);
  if (weekly.length) {
    createTable(host.querySelector('#potw'), {
      caption: 'Player of the week', rows: weekly, sortKey: 'date',
      columns: [
        { key: 'date', label: 'Week of', strong: true },
        { key: 'name', label: 'Player', left: true, render: (r) => playerLink(r.player_id, r.name) },
        { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
        { key: 'ppg', label: 'Pts', render: (r) => oneDecimal(r.ppg) }, { key: 'rpg', label: 'Reb', render: (r) => oneDecimal(r.rpg) },
        { key: 'apg', label: 'Ast', render: (r) => oneDecimal(r.apg) },
        { key: 'spg', label: 'Stl', extra: true, render: (r) => oneDecimal(r.spg) }, { key: 'bpg', label: 'Blk', extra: true, render: (r) => oneDecimal(r.bpg) },
      ],
    });
  }
}

function championsView(host, champs, teams) {
  const rows = champs?.champions || [];
  if (!rows.length) return mount(host, empty('No champions yet. The first banner goes up at the end of season one.'));
  mount(host, html`<section class="panel flush"><div class="panel-title"><h2>Champions</h2></div><div id="ch"></div></section>`);
  createTable(host.querySelector('#ch'), {
    caption: 'Champions', rows, sortKey: 'season',
    columns: [
      { key: 'season', label: 'Season', strong: true },
      { key: 'champion', label: 'Champion', left: true, render: (r) => teamCell(teams, r.champion), sortValue: (r) => teamName(teams, r.champion) },
      { key: 'series', label: 'Series', sortable: false, render: (r) => r.champion_wins + '-' + r.opponent_wins },
      { key: 'opponent', label: 'Runner-up', left: true, render: (r) => teamLink(teams, r.opponent), sortValue: (r) => teamName(teams, r.opponent) },
      { key: 'mvp', label: 'Finals MVP', left: true, render: (r) => (r.mvp ? html`${r.mvp} <span class="muted">${r.mvp_pos || ''}</span>` : '-') },
    ],
  });
}

function rostersView(host, rosters, teams) {
  const list = rosters?.teams || [];
  if (!list.length) return mount(host, empty('Rosters show up once teams are set.'));
  mount(host, html`<div class="grid two">${list.map((t, i) => html`<section class="panel flush">
    <div class="panel-title"><h3>${teamCell(teams, t.team)}</h3><span class="muted">${t.w}-${t.l}</span></div><div data-r="${i}"></div></section>`)}</div>`);
  list.forEach((t, i) => createTable(host.querySelector('[data-r="' + i + '"]'), {
    caption: teamName(teams, t.team) + ' roster', rows: t.players, sortKey: null,
    columns: [
      { key: 'number', label: '#' },
      { key: 'name', label: 'Player', left: true, strong: true, render: (r) => (r.has_page ? playerLink(r.player_id, r.name) : r.name) },
      { key: 'pos', label: 'Pos', left: true }, { key: 'age', label: 'Age', extra: true },
      { key: 'height', label: 'Ht', extra: true, render: (r) => height(r.height) }, { key: 'exp', label: 'Exp', extra: true },
      { key: 'gp', label: 'GP', extra: true }, { key: 'line', label: 'Line', left: true, sortable: false },
    ],
  }));
}

function movesView(host, data, teams) {
  const rows = data?.transactions || [];
  if (!rows.length) return mount(host, empty('No moves yet this season.'));
  mount(host, html`<section class="panel flush"><div class="panel-title"><h2>Transactions</h2><span class="muted">${data.season}</span></div><div id="tx"></div></section>`);
  createTable(host.querySelector('#tx'), {
    caption: 'Transactions', rows, sortKey: 'date',
    columns: [
      { key: 'date', label: 'Date', strong: true },
      { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
      { key: 'kind', label: 'Move', left: true },
      { key: 'text', label: 'Details', left: true, sortable: false },
    ],
  });
}

runPage(app, async () => {
  const { universe, teams } = await loadUniverse();
  const keys = universe.leagues.map((l) => l.key);
  const current = { league: keys.includes(param('league')) ? param('league') : keys[0], view: VIEWS.some((v) => v.id === param('view')) ? param('view') : 'index' };
  mount(app, html`<div class="page-head"><h1>Stat index</h1><p>Every table for every league, season ${universe.season}.</p></div>
    <div class="page-tabs"><div id="league-tabs"></div><div id="view-tabs"></div></div><div id="view" role="tabpanel" aria-live="polite"></div>`);
  const view = document.getElementById('view');
  let ready = false;
  const load = (name) => getJson('leagues/' + current.league + '/' + name + '.json').catch(() => null);

  const show = async () => {
    if (!ready) return;
    setParams({ league: current.league, view: current.view === 'index' ? '' : current.view });
    if (current.view === 'index') return indexView(view, current.league);
    mount(view, html`<div class="loading">Loading...</div>`);
    const v = current.view;
    const data = await load(VIEWS.find((x) => x.id === v).file);
    if (v === 'players') playersView(view, data, teams);
    else if (v === 'teams') teamsView(view, data, await load('standings'), teams);
    else if (v === 'playoffs') playoffsView(view, data, teams);
    else if (v === 'awards') awardsView(view, data, teams);
    else if (v === 'champions') championsView(view, data, teams);
    else if (v === 'rosters') rostersView(view, data, teams);
    else movesView(view, data, teams);
  };

  const viewTabs = [{ id: 'index', label: 'Index' }, ...VIEWS.map((v) => ({ id: v.id, label: v.label }))];
  const leagueTabs = universe.leagues.map((l) => ({ id: l.key, label: LEVELS[l.key], className: 'lv-' + l.key }));
  renderTabs(document.getElementById('league-tabs'), leagueTabs, current.league, (id) => { current.league = id; show(); }, { label: 'League', panelId: 'view' });
  renderTabs(document.getElementById('view-tabs'), viewTabs, current.view, (id) => { current.view = id; show(); }, { label: 'Table', panelId: 'view', className: 'sub' });
  ready = true;
  show();
}, { empty: 'The stat index fills in after the first night of games.' });
