import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=1c847fcb15';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { createTable } from './lib/table.js?v=982039669b';
import { decode, trueShooting } from './stats/calc.js?v=ecbfbfb59a';
import { qualifies, qualifyRules } from './stats/qualify.js?v=cdcf0eab6d';
import { LEVELS, height, oneDecimal, pct, playerLink, teamAbbr, teamCell, teamLink, teamName } from './lib/format.js?v=33de6c4aba';
import { friendsOnly, mountFriendToggle, overallRankOf, overallTag, withOverallRank } from './lib/friend-filter.js?v=0df6534881';

const app = document.getElementById('app');
initShell('stats.html');

const MENU = [
  ['standings', 'Standings'], ['pstand', 'Playoff standings'], ['schedule', 'Schedule'], ['leaders', 'Leaders'],
  ['players', 'Player stats'], ['teams', 'Teams'], ['moves', 'Transactions'], ['draft', 'Draft'],
  ['weekly', 'Awards'], ['awards', 'Season awards'], ['playoffs', 'Playoffs'], ['champs', 'Champs'], ['rosters', 'Rosters'],
];
const PLAYOFF_TEAMS = 8;
const TOP = 25;

const empty = (text) => html`<div class="panel empty">${text}</div>`;
const per = (v, gp) => (gp ? v / gp : 0);
const rate = (a, b) => (b ? a / b : null);
const sign = (v) => (v == null ? '-' : (v > 0 ? '+' : '') + v.toFixed(1));
const head = (title, sub = '') => html`<div class="panel-title"><h2>${title}</h2>${sub ? html`<span class="muted">${sub}</span>` : ''}</div>`;

function rankTable(title, rows, cell, value, emptyText = '') {
  if (!rows.length && emptyText) return html`<section class="idx-board"><h3>${title}</h3><p class="ff-empty">${emptyText}</p></section>`;
  return html`<section class="idx-board"><h3>${title}</h3><div class="table-wrap x"><table class="data idx-rank"><thead><tr><th>#</th><th class="left">${cell.label}</th>${cell.team ? html`<th class="left">Team</th>` : ''}<th>${value.label}</th></tr></thead>
    <tbody>${rows.map((r, i) => html`<tr class="${r.friend ? 'mine' : ''}"><td>${i + 1}</td><td class="left">${cell.render(r)}${overallTag(r.overall)}</td>${cell.team ? html`<td class="left">${cell.team(r)}</td>` : ''}<td class="strong">${value.render(r)}</td></tr>`)}</tbody></table></div></section>`;
}

function standingsTable(rows, teams, marks) {
  const top = rows[0];
  const gb = (r) => ((top.w - r.w) + (r.l - top.l)) / 2;
  const cols = ['W', 'L', 'Pct', 'GB', 'Home', 'Road', 'PF', 'PA', 'Diff', 'Strk', 'L10'];
  return html`<div class="table-wrap x"><table class="data idx-stand"><thead><tr><th>${marks ? 'Seed' : 'Team'}</th>${cols.map((c) => html`<th>${c}</th>`)}</tr></thead>
    <tbody>${rows.map((r, i) => html`<tr class="${marks && i + 1 === PLAYOFF_TEAMS ? 'cutline' : ''}"><td class="strong">${marks ? html`<span class="br-seed">${i + 1}</span> ` : ''}${teamCell(teams, r.team)}</td>
      <td>${r.w}</td><td>${r.l}</td><td>${pct(r.pct)}</td><td>${gb(r) ? gb(r).toFixed(1) : '-'}</td><td>${r.home}</td><td>${r.road}</td>
      <td>${oneDecimal(r.ppg)}</td><td>${oneDecimal(r.opp_ppg)}</td><td>${sign(r.ppg - r.opp_ppg)}</td><td>${r.streak}</td><td>${r.last10}</td></tr>`)}</tbody></table></div>`;
}

function standingsView(host, standings, teams) {
  const rows = standings?.teams || [];
  if (!rows.length) return mount(host, empty('Standings show up after the first night of games.'));
  const divs = [...new Set(rows.map((r) => r.division))].sort();
  mount(host, html`<section class="panel">${head('Standings', 'Season ' + standings.season)}
    ${divs.map((d) => html`<h3 class="idx-sub">Division ${d}</h3>${standingsTable(rows.filter((r) => r.division === d), teams)}`)}</section>`);
}

function playoffStandingsView(host, standings, teams) {
  const rows = [...(standings?.teams || [])].sort((a, b) => b.pct - a.pct || (b.ppg - b.opp_ppg) - (a.ppg - a.opp_ppg));
  if (!rows.length) return mount(host, empty('The playoff race starts after the first night of games.'));
  const locked = standings.playoff_teams?.length;
  mount(host, html`<section class="panel">${head('Playoff standings', locked ? 'Final seeds' : 'If the season ended today')}
    <p class="muted idx-note">Top ${PLAYOFF_TEAMS} make the playoffs.</p>${standingsTable(rows, teams, true)}</section>`);
}

function scheduleView(host, schedule, league, teams) {
  const games = schedule?.games || [];
  if (!games.length) return mount(host, empty('No games on the schedule yet.'));
  const days = [...new Set(games.map((g) => g.day))].sort((a, b) => a - b);
  const score = (g) => (g.status !== 'final' ? '' : g.has_box
    ? html`<a href="leagues.html?league=${league}&game=${g.id}">${g.away_score}-${g.home_score}</a>` : g.away_score + '-' + g.home_score);
  const side = (g, s) => {
    const won = g.status === 'final' && g[s + '_score'] > g[(s === 'home' ? 'away' : 'home') + '_score'];
    return won ? html`<b>${teamLink(teams, g[s])}</b>` : teamLink(teams, g[s]);
  };
  mount(host, html`<section class="panel flush">${head('Schedule', 'Tap a score for the box score')}<div class="table-wrap x"><table class="data idx-sched">
    <thead><tr><th>Day</th><th class="left">Away</th><th>Score</th><th class="left">Home</th></tr></thead>
    <tbody>${days.map((d) => games.filter((g) => g.day === d).map((g, i) => html`<tr class="${i === 0 ? 'day-start' : ''}">
      <td>${i === 0 ? html`<b>${d}</b>` : ''}</td><td class="left">${side(g, 'away')}</td><td>${score(g)}</td><td class="left">${side(g, 'home')}</td></tr>`))}</tbody></table></div></section>`);
}

const LEADER_CATS = [
  ['min', 'Minutes'], ['pts', 'Points'], ['reb', 'Rebounds'], ['ast', 'Assists'], ['stl', 'Steals'], ['blk', 'Blocks'],
  ['tov', 'Turnovers'], ['tpm', '3-pointers made'], ['oreb', 'Offensive rebounds'],
  ['fg', 'FG%', 'fgm', 'fga'], ['tp', '3P%', 'tpm', 'tpa'], ['ft', 'FT%', 'ftm', 'fta'], ['ts', 'True shooting %', null, 'fga'],
];

function leadersView(host, stats, teams) {
  if (!stats?.rows?.length) return mount(host, empty('Leaders show up after the first night of games.'));
  const players = decode(stats);
  const rules = qualifyRules(stats);
  const minGames = rules.games;
  const ranked = LEADER_CATS.map(([key, label, made, att]) => {
    const pool = players.filter((p) => qualifies(p, rules, att));
    const value = (p) => (key === 'ts' ? trueShooting(p) : made ? rate(p[made], p[att]) : per(p[key], p.gp));
    return { label, att, rows: pool.map((p) => ({ ...p, v: value(p) })).filter((p) => p.v != null).sort((a, b) => b.v - a.v) };
  });
  mount(host, html`<section class="panel">${head('League leaders', 'At least ' + minGames + ' games')}<div class="ff-bar" id="ff"></div><div id="boards"></div></section>`);
  const body = host.querySelector('#boards');
  const draw = (only) => {
    const boards = ranked.map(({ label, att, rows }) => ({ label, att, rows: only ? withOverallRank(rows, (p) => p.friend) : rows.slice(0, TOP) }));
    if (only && !boards.some((b) => b.rows.length)) {
      return mount(body, html`<p class="ff-empty">None of your friends have played ${minGames} games yet. Check back soon.</p>`);
    }
    mount(body, html`<p class="ff-note">${only ? 'Ranked among friends, with their league rank next to the name.' : 'Top ' + TOP + ' in each stat.'} Shooting boards also need ${rules.fga} shots, ${rules.tpa} threes or ${rules.fta} free throws.</p>
      <div class="idx-boards">${boards.map((b) => rankTable(b.label, b.rows, { label: 'Player', render: (r) => playerLink(r.id, r.name), team: (r) => teamAbbr(teams, r.team) },
      { label: b.att ? 'Pct' : 'Avg', render: (r) => (b.att ? pct(r.v) : oneDecimal(r.v)) }, only ? 'No friends qualify here yet.' : ''))}</div>`);
  };
  mountFriendToggle(host.querySelector('#ff'), draw);
  draw(friendsOnly());
}

function playersView(host, stats, teams) {
  if (!stats?.rows?.length) return mount(host, empty('Player stats show up after the first night of games.'));
  const rows = decode(stats).map((p) => ({ ...p, fg_pct: rate(p.fgm, p.fga), tp_pct: rate(p.tpm, p.tpa), ft_pct: rate(p.ftm, p.fta), ts: trueShooting(p) }));
  const friends = rows.filter((r) => r.friend);
  mount(host, html`<section class="panel flush"><div class="panel-title"><h2>Player stats</h2>
    <div class="seg" role="radiogroup" aria-label="Per game or totals" id="ps-mode">
      <button type="button" role="radio" data-mode="pg" aria-checked="true">Per game</button>
      <button type="button" role="radio" data-mode="tot" aria-checked="false">Totals</button></div></div><div class="ff-bar" id="ps-ff"></div><div id="ps"></div></section>`);
  const seg = host.querySelector('#ps-mode');
  const view = { mode: 'pg', only: friendsOnly() };
  const draw = () => {
    const { mode, only } = view;
    const slot = host.querySelector('#ps');
    if (only && !friends.length) return mount(slot, html`<p class="ff-empty pad">None of your friends have played in this league yet.</p>`);
    const num = (key) => ({ key, sortValue: (r) => (mode === 'pg' ? per(r[key], r.gp) : r[key]),
      render: (r) => (mode === 'pg' ? oneDecimal(per(r[key], r.gp)) : r[key]) });
    const pc = (key, label) => ({ key, label, render: (r) => (r[key] == null ? '-' : pct(r[key])), extra: true });
    const columns = [
      { key: 'name', label: 'Player', render: (r) => playerLink(r.id, r.name, !only && !!r.friend), strong: true },
      ...(only ? [{ key: 'overall', label: 'Overall', sortable: false, title: 'League rank in the stat you sort by', render: (r, st) => overallCell(r, st, columns, rows) }] : []),
      { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
      { key: 'pos', label: 'Pos', left: true, extra: true },
      { key: 'gp', label: 'GP' }, { key: 'gs', label: 'GS', extra: true },
      { ...num('min'), label: 'Min', extra: true }, { ...num('pts'), label: 'Pts', strong: true },
      { ...num('reb'), label: 'Reb' }, { ...num('ast'), label: 'Ast' },
      { ...num('stl'), label: 'Stl', extra: true }, { ...num('blk'), label: 'Blk', extra: true },
      { ...num('tov'), label: 'TO', extra: true }, { ...num('oreb'), label: 'OReb', extra: true },
      { ...num('tpm'), label: '3PM', extra: true }, { ...num('pf'), label: 'PF', extra: true },
      pc('fg_pct', 'FG%'), pc('tp_pct', '3P%'), pc('ft_pct', 'FT%'), pc('ts', 'TS%'),
    ];
    createTable(slot, { caption: only ? 'Friend stats' : 'Player stats', rows: only ? friends : rows, sortKey: 'pts', rowClass: (r) => (!only && r.friend ? 'mine' : ''), columns });
  };
  seg.onclick = (e) => {
    const b = e.target.closest('[data-mode]');
    if (!b) return;
    seg.querySelectorAll('button').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
    view.mode = b.dataset.mode;
    draw();
  };
  mountFriendToggle(host.querySelector('#ps-ff'), (on) => { view.only = on; draw(); });
  draw();
}

function overallCell(row, state, columns, rows) {
  const sorted = columns.find((c) => c.key === state.sortKey);
  const column = sorted && !sorted.left && sorted !== columns[0] ? sorted : columns.find((c) => c.key === 'pts');
  const read = column.sortValue || ((r) => r[column.key]);
  const rank = overallRankOf(row, rows, read);
  return rank ? '#' + rank : '-';
}

function teamsView(host, leaders, teams) {
  const cats = leaders?.team_categories || [];
  if (!cats.length) return mount(host, empty('Team stats show up after the first night of games.'));
  const rateCat = (c) => /%/.test(c.label);
  mount(host, html`<section class="panel">${head('Team stat leaders', 'Per game')}<div class="idx-boards">${cats.map((c) => rankTable(c.label, c.rows,
    { label: 'Team', render: (r) => teamCell(teams, r.team) },
    { label: rateCat(c) ? 'Pct' : 'Avg', render: (r) => (rateCat(c) && r.value <= 1 ? pct(r.value) : oneDecimal(r.value)) }))}</div></section>`);
}

function movesView(host, data, teams) {
  const rows = data?.transactions || [];
  if (!rows.length) return mount(host, empty('No moves yet this season.'));
  mount(host, html`<section class="panel flush">${head('Transactions', 'Season ' + data.season)}<div id="tx"></div></section>`);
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

function weeklyView(host, awards, teams) {
  const rows = (awards?.weekly || []).flatMap((w) => w.rows);
  if (!rows.length) return mount(host, empty('Player of the week starts after the first week of games.'));
  mount(host, html`<section class="panel flush">${head('Player of the week', 'Season ' + awards.season)}<div id="potw"></div></section>`);
  createTable(host.querySelector('#potw'), {
    caption: 'Player of the week', rows, sortKey: 'date',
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

const AWARD_GROUPS = [['major', 'Season awards'], ['all_league', 'All-League'], ['all_defense', 'All-Defense'], ['all_rookie', 'All-Rookie'], ['contest', 'All-Star contests']];
const TIERS = ['First team', 'Second team', 'Third team'];

function awardsView(host, awards, teams) {
  const list = awards?.season_awards || [];
  if (!list.length) return mount(host, empty('Season awards are handed out when the regular season ends.'));
  const who = (a) => html`${playerLink(a.player_id, a.name)} <span class="muted">${a.pos || ''}</span> ${teamAbbr(teams, a.team)}`;
  const group = ([key, title]) => {
    const rows = list.filter((a) => a.group === key);
    if (!rows.length) return '';
    const tiers = key === 'major' || key === 'contest' ? [null] : [...new Set(rows.map((a) => a.tier))].sort();
    return html`<section class="panel"><div class="panel-title"><h3>${title}</h3><span class="muted">${awards.season}</span></div>
      ${tiers.map((t) => html`${t == null ? '' : html`<p class="caption">${TIERS[t - 1] || 'Team ' + t}</p>`}
      <ul class="aw-list">${rows.filter((a) => t == null || a.tier === t).map((a) => html`<li>${t == null ? html`<span class="aw-name">${a.award}</span>` : ''}<span>${who(a)}</span></li>`)}</ul>`)}</section>`;
  };
  mount(host, html`<div class="grid two">${AWARD_GROUPS.map(group)}</div>`);
}

function playoffsView(host, champs, teams) {
  const po = champs?.playoffs;
  if (!po?.rounds?.length) return mount(host, empty('The bracket fills in when the playoffs start.'));
  const side = (s, won) => html`<div class="br-side ${won ? 'won' : ''}"><span class="br-seed">${s.seed ?? ''}</span>${teamCell(teams, s.team)}<b class="num">${s.wins}</b></div>`;
  mount(host, html`<section class="panel">${head(po.season + ' playoffs')}
    <div class="bracket">${po.rounds.map((r) => html`<div class="br-round"><p class="caption">${r.name}</p>
      ${r.series.map((s) => html`<div class="br-series">${side(s.a, s.a.wins > s.b.wins)}${side(s.b, s.b.wins > s.a.wins)}</div>`)}</div>`)}</div></section>`);
}

function champsView(host, champs, teams) {
  const rows = champs?.champions || [];
  if (!rows.length) return mount(host, empty('No champions yet. The first banner goes up at the end of season one.'));
  mount(host, html`<section class="panel flush">${head('Past champs')}<div id="ch"></div></section>`);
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

const FILES = { standings: 'standings', pstand: 'standings', schedule: 'schedule', leaders: 'stats', players: 'stats', teams: 'leaders',
  moves: 'transactions', weekly: 'awards', awards: 'awards', playoffs: 'champions', champs: 'champions', rosters: 'rosters' };

runPage(app, async () => {
  const { universe, teams } = await loadUniverse();
  const keys = universe.leagues.map((l) => l.key);
  const current = { league: keys.includes(param('league')) ? param('league') : keys[0], view: FILES[param('view')] ? param('view') : 'standings' };
  mount(app, html`<div class="page-head"><h1>Stat index</h1><p>Season ${universe.season}, day ${universe.day}.</p></div>
    <div class="page-tabs"><div id="league-tabs"></div></div><nav class="idx-menu" id="idx-menu" aria-label="Stat index"></nav>
    <div id="view" aria-live="polite"></div>`);
  const view = document.getElementById('view');
  const menu = document.getElementById('idx-menu');
  const link = (id) => (id === 'draft' ? 'draft.html' : 'stats.html?league=' + current.league + '&view=' + id);
  const drawMenu = () => mount(menu, MENU.map(([id, label]) => html`<a href="${link(id)}" data-view="${id === 'draft' ? '' : id}" ${id === current.view ? html`aria-current="page"` : ''}>${label}</a>`));
  let ready = false;

  const show = async () => {
    if (!ready) return;
    setParams({ league: current.league, view: current.view === 'standings' ? '' : current.view });
    drawMenu();
    const on = menu.querySelector('[aria-current]');
    if (on && menu.scrollWidth > menu.clientWidth) menu.scrollLeft = on.offsetLeft - (menu.clientWidth - on.offsetWidth) / 2;
    mount(view, html`<div class="loading">Loading...</div>`);
    const v = current.view;
    const data = await getJson('leagues/' + current.league + '/' + FILES[v] + '.json').catch(() => null);
    ({
      standings: () => standingsView(view, data, teams), pstand: () => playoffStandingsView(view, data, teams),
      schedule: () => scheduleView(view, data, current.league, teams), leaders: () => leadersView(view, data, teams),
      players: () => playersView(view, data, teams), teams: () => teamsView(view, data, teams), moves: () => movesView(view, data, teams),
      weekly: () => weeklyView(view, data, teams), awards: () => awardsView(view, data, teams), playoffs: () => playoffsView(view, data, teams),
      champs: () => champsView(view, data, teams), rosters: () => rostersView(view, data, teams),
    })[v]();
  };

  menu.onclick = (e) => {
    const a = e.target.closest('a[data-view]');
    if (!a || !a.dataset.view || e.metaKey || e.ctrlKey) return;
    e.preventDefault();
    current.view = a.dataset.view;
    show();
  };
  const leagueTabs = universe.leagues.map((l) => ({ id: l.key, label: LEVELS[l.key], className: 'lv-' + l.key }));
  renderTabs(document.getElementById('league-tabs'), leagueTabs, current.league, (id) => { current.league = id; show(); }, { label: 'League', panelId: 'view' });
  ready = true;
  show();
}, { empty: 'The stat index fills in after the first night of games.' });
