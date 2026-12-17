import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=4887853df1';
import { html, loadingMessage, mount, runPage } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=b6cd1e1f26';
import { renderTabs } from './lib/tabs.js?v=c41c697b3b';
import { createTable } from './lib/table.js?v=eebb46bc80';
import { decode, trueShooting } from './stats/calc.js?v=0a6a3202cb';
import { rankPlayers } from './stats/leaders.js?v=59d61b3883';
import { qualifyRules } from './stats/qualify.js?v=cdcf0eab6d';
import { VIEW_FILES, emptyCopy, settle, statusText, viewState } from './stats/availability.js?v=2f8de89c84';
import { failCard, stateCard } from './stats/states.js?v=69f9022e18';
import { friendCards } from './stats/friend-cards.js?v=85d5c265b8';
import { friendRows, friendsInGame, paintFaces, scoreCard } from './stats/game-card.js?v=05e650dc66';
import { LEVELS, height, oneDecimal, pct, playerLink, plural, rankMark, teamAbbr, teamCell, teamLink, teamName } from './lib/format.js?v=017155518b';
import { friendsOnly, mountFriendToggle, overallRankOf } from './lib/friend-filter.js?v=c4db9f2922';

const app = document.getElementById('app');
initShell('stats.html');

const MAIN = [['players', 'Players'], ['leaders', 'Leaders'], ['standings', 'Standings']];
const MORE = [
  ['schedule', 'Schedule'], ['teams', 'Team stats'], ['rosters', 'Rosters'], ['pstand', 'Playoff race'], ['playoffs', 'Playoffs'],
  ['weekly', 'Player of the week'], ['awards', 'Season awards'], ['champs', 'Champions'], ['moves', 'Transactions'],
];
const LABEL = Object.fromEntries([...MAIN, ...MORE]);
const START = 'players';
const PLAYOFF_TEAMS = 8;

const narrow = () => matchMedia('(max-width: 600px)').matches;
const rate = (a, b) => (b ? a / b : null);
const per = (v, gp) => (gp ? v / gp : 0);
const sign = (v) => (v == null ? '-' : (v > 0 ? '+' : '') + v.toFixed(1));
const head = (title, sub = '') => html`<div class="panel-title"><h2>${title}</h2>${sub ? html`<span class="muted">${sub}</span>` : ''}</div>`;
const prefs = { all: matchMedia('(min-width: 900px)').matches };

function rankTable(title, rows, cell, value) {
  return html`<section class="idx-board"><h3>${title}</h3><div class="table-wrap x"><table class="data idx-rank"><thead><tr><th>#</th><th class="left">${cell.label}</th><th>${value.label}</th></tr></thead>
    <tbody>${rows.map((r, i) => html`<tr><td>${i + 1}</td><td class="left">${cell.render(r)}</td><td class="strong">${value.render(r)}</td></tr>`)}</tbody></table></div></section>`;
}

const colsButton = () => html`<button type="button" class="st-cols" aria-pressed="${prefs.all}"><span class="st-knob" aria-hidden="true"></span>More columns</button>`;

function wireCols(host, tables) {
  host.querySelectorAll('.st-cols').forEach((btn) => {
    btn.onclick = () => {
      prefs.all = !prefs.all;
      host.querySelectorAll('.st-cols').forEach((b) => b.setAttribute('aria-pressed', String(prefs.all)));
      tables.forEach((t) => t.setAll(prefs.all));
    };
  });
}

function modeSeg(id) {
  return html`<div class="seg st-mode" role="radiogroup" aria-label="Per game or totals" id="${id}">
    <button type="button" role="radio" data-mode="pg" aria-checked="true">Per game</button>
    <button type="button" role="radio" data-mode="tot" aria-checked="false">Totals</button></div>`;
}

function standTable(slot, rows, teams, { seeds = false, mates = new Map() } = {}) {
  const top = rows[0];
  const small = narrow();
  const list = rows.map((r, i) => ({ ...r, place: i + 1, gb: ((top.w - r.w) + (r.l - top.l)) / 2, diff: r.ppg - r.opp_ppg }));
  return createTable(slot, {
    caption: seeds ? 'Playoff race' : 'Division ' + rows[0].division + ' standings', rows: list, sortKey: null, tools: false, all: prefs.all,
    rowClass: (r) => [mates.has(r.team) ? 'mine' : '', seeds && r.place === PLAYOFF_TEAMS ? 'cutline' : ''].join(' '),
    columns: [
      { key: 'place', label: seeds ? 'Seed' : 'Team', strong: true, sortValue: (r) => -r.place,
        render: (r) => html`${seeds ? html`<span class="br-seed">${r.place}</span> ` : rankMark(r.place)}${teamCell(teams, r.team)}${mates.has(r.team) ? html`<span class="sr-only"> (your friends' team)</span>` : ''}` },
      { key: 'w', label: 'W' }, { key: 'l', label: 'L' },
      { key: 'pct', label: 'Pct', extra: small, render: (r) => pct(r.pct) },
      { key: 'gb', label: 'GB', sortValue: (r) => -r.gb, render: (r) => (r.gb ? r.gb.toFixed(1) : '-') },
      { key: 'streak', label: 'Strk', sortable: false },
      ...(rows[0].home != null ? [{ key: 'home', label: 'Home', extra: true, sortable: false }, { key: 'road', label: 'Road', extra: true, sortable: false }] : []),
      { key: 'ppg', label: 'PF', extra: true, render: (r) => oneDecimal(r.ppg) }, { key: 'opp_ppg', label: 'PA', extra: true, render: (r) => oneDecimal(r.opp_ppg) },
      { key: 'diff', label: 'Diff', extra: true, render: (r) => sign(r.diff) }, { key: 'last10', label: 'L10', extra: true, sortable: false },
    ],
  });
}

function matesLine(rows, teams, mates) {
  const notes = [];
  for (const [team, names] of mates) {
    const div = rows.filter((r) => r.division === rows.find((x) => x.team === team)?.division);
    const place = div.findIndex((r) => r.team === team);
    if (place < 0) continue;
    const r = div[place];
    notes.push(html`<li><b>${teamName(teams, team)}</b> are ${place + 1}${['st', 'nd', 'rd'][place] || 'th'} in Division ${r.division} at ${r.w}-${r.l}. <span class="muted">${names.join(', ')}</span></li>`);
  }
  return notes.length ? html`<ul class="st-mates">${notes}</ul>` : '';
}

function standingsView(host, standings, teams, ctx) {
  const rows = standings.teams;
  const divs = [...new Set(rows.map((r) => r.division))].sort();
  mount(host, html`<section class="panel flush st-table"><div class="panel-title"><h2>Standings</h2>${colsButton()}</div>
    ${matesLine(rows, teams, ctx.mates)}
    ${divs.map((d) => html`<h3 class="idx-sub st-pad">Division ${d}</h3><div data-div="${d}"></div>`)}</section>`);
  wireCols(host, divs.map((d) => standTable(host.querySelector('[data-div="' + d + '"]'), rows.filter((r) => r.division === d), teams, { mates: ctx.mates })));
}

function playoffStandingsView(host, standings, teams, ctx) {
  const rows = [...standings.teams].sort((a, b) => b.pct - a.pct || (b.ppg - b.opp_ppg) - (a.ppg - a.opp_ppg));
  const locked = standings.playoff_teams?.length;
  mount(host, html`<section class="panel flush st-table"><div class="panel-title"><h2>Playoff race</h2>${colsButton()}</div>
    <div class="st-tools"><p class="st-note">${locked ? 'Final seeds.' : 'If the season ended today.'} Top ${PLAYOFF_TEAMS} make it. The dashed line is the cut.</p></div><div id="race"></div></section>`);
  wireCols(host, [standTable(host.querySelector('#race'), rows, teams, { seeds: true, mates: ctx.mates })]);
}

function scheduleView(host, schedule, league, teams, mates = new Map(), people = new Map()) {
  const small = narrow();
  const games = schedule?.games || [];
  const final = (g) => g.status === 'final';
  const ours = (g) => mates.has(g.home) || mates.has(g.away);
  const days = [...new Set(games.map((g) => g.day))];
  const done = days.filter((d) => games.filter((g) => g.day === d).every(final)).sort((a, b) => b - a);
  const open = days.filter((d) => !done.includes(d)).sort((a, b) => a - b);
  const groups = [['Latest results', done.slice(0, 1)], ['Coming up', open], ['Earlier', done.slice(1)]].filter(([, list]) => list.length);
  const boxes = games.some((g) => final(g) && g.has_box);
  const score = (g) => (!final(g) ? '' : g.has_box
    ? html`<a class="sc-box" href="leagues.html?league=${league}&game=${g.id}" aria-label="Box score, ${teamName(teams, g.away)} ${g.away_score}, ${teamName(teams, g.home)} ${g.home_score}">${g.away_score}-${g.home_score}</a>`
    : html`<span class="sc-plain">${g.away_score}-${g.home_score}</span>`);
  const side = (g, s) => {
    const won = final(g) && g[s + '_score'] > g[(s === 'home' ? 'away' : 'home') + '_score'];
    const name = small ? teamLink(teams, g[s], teams[g[s]]?.city || g[s]) : teamLink(teams, g[s]);
    return won ? html`<b>${name}</b>` : name;
  };
  const rows = (d) => games.filter((g) => g.day === d).sort((a, b) => Number(ours(b)) - Number(ours(a)))
    .map((g, i) => html`<tr class="${i === 0 ? 'day-start' : ''} ${ours(g) ? 'mine' : ''}">
      <td>${i === 0 ? html`<b>${d}</b>` : ''}</td><td class="left">${side(g, 'away')}</td><td>${score(g)}</td><td class="left">${side(g, 'home')}</td></tr>`);
  const latest = games.filter((g) => final(g) && ours(g)).sort((a, b) => b.day - a.day || Number(!!b.has_box) - Number(!!a.has_box))[0];
  mount(host, html`${latest ? html`<section class="panel sc-feature" aria-labelledby="sc-f-h">
      <div class="panel-title"><h2 id="sc-f-h">Your friends' latest game</h2><span class="muted">Day ${latest.day}, final</span></div>
      ${scoreCard(latest, teams)}<div id="sc-f-crew"><p class="sc-names">${[latest.away, latest.home].filter((t) => mates.has(t)).map((t) => mates.get(t).join(' and ')).join(' · ')}</p></div>
      ${latest.has_box ? html`<a class="btn small sc-f-box" href="leagues.html?league=${league}&game=${latest.id}">Open the box score</a>` : html`<p class="sc-f-none">No box score was saved for this game.</p>`}
    </section>` : ''}
    <section class="panel flush">${head('Schedule', boxes ? 'Tap a blue score for the box score' : '')}<div class="table-wrap x"><table class="data idx-sched">
    <thead><tr><th>Day</th><th class="left">Away</th><th>Score</th><th class="left">Home</th></tr></thead>
    ${groups.map(([label, list]) => html`<tbody><tr class="sc-group"><th colspan="4" scope="colgroup" class="left">${label}</th></tr>${list.map(rows)}</tbody>`)}</table></div></section>`);
  if (latest?.has_box) {
    getJson('leagues/' + league + '/games/' + latest.id + '.json').then((game) => {
      const crew = friendsInGame(game);
      const slot = host.querySelector('#sc-f-crew');
      if (!crew.length || !slot) return;
      mount(slot, friendRows(game, crew, teams));
      paintFaces(slot, people, teams);
    }).catch(() => {});
  }
}


function playersView(host, stats, teams, ctx) {
  const rows = decode(stats).map((p) => ({ ...p, fg_pct: rate(p.fgm, p.fga), tp_pct: rate(p.tpm, p.tpa), ft_pct: rate(p.ftm, p.fta), ts: trueShooting(p) }));
  const friends = rows.filter((r) => r.friend);
  const played = rows.filter((r) => r.gp > 0).length;
  const view = { mode: 'pg', only: friendsOnly(undefined, friends.length > 0) };
  mount(host, html`<div class="st-ctl"><div id="ps-ff"></div>${modeSeg('ps-mode')}</div><div id="ps"></div>`);
  const slot = host.querySelector('#ps');
  const draw = () => {
    const { mode, only } = view;
    if (only && !friends.length) {
      return stateCard(slot, { title: 'No friends in ' + LEVELS[ctx.league] + ' yet', text: 'None of your friends play in this league right now. Try another league above, or see everyone here.',
        actions: [['players.html', 'Find your friends']] });
    }
    if (only) {
      mount(slot, html`<p class="st-note st-count"><b>${plural(friends.length, 'friend')}</b> <span class="dotsep"></span> ranked among ${plural(played, 'player')}</p>
        <div class="st-split"><div><div id="fc"></div><button type="button" class="btn ghost small st-everyone">See all ${played} players</button></div>
        <aside class="st-ctx" aria-labelledby="st-ctx-h">${leagueContext(rows, friends, stats, teams, ctx)}</aside></div>`);
      friendCards(slot.querySelector('#fc'), { rows, friends, mode, teams, avatars: ctx.avatars });
      ctx.standings?.then((r) => { const box = slot.querySelector('#st-ctx-teams'); if (box && r?.data?.teams) mount(box, teamPlaces(r.data.teams, friends, teams)); });
      slot.querySelector('.st-everyone').onclick = () => host.querySelector('[data-ff="all"]')?.click();
      return;
    }
    const num = (key) => ({ key, sortValue: (r) => (mode === 'pg' ? per(r[key], r.gp) : r[key]),
      render: (r) => (mode === 'pg' ? oneDecimal(per(r[key], r.gp)) : r[key]) });
    const pc = (key, label) => ({ key, label, render: (r) => (r[key] == null ? '-' : pct(r[key])), extra: true });
    const small = narrow();
    const columns = [
      { key: 'name', label: 'Player', render: (r, st) => (!r.friend ? playerLink(r.id, r.name) : html`<span class="sr-only">Friend: </span>${playerLink(r.id, r.name)} <span class="ff-overall">${overallCell(r, st, columns, rows).replace(/^#/, 'No. ')}</span>`), strong: true },
      { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
      { key: 'pos', label: 'Pos', left: true, extra: true },
      { key: 'gp', label: 'GP', extra: small }, { key: 'gs', label: 'GS', extra: true },
      { ...num('min'), label: 'Min', extra: true }, { ...num('pts'), label: 'Pts', strong: true },
      { ...num('reb'), label: 'Reb' }, { ...num('ast'), label: 'Ast' },
      { ...num('stl'), label: 'Stl', extra: true }, { ...num('blk'), label: 'Blk', extra: true },
      { ...num('tov'), label: 'TO', extra: true }, { ...num('oreb'), label: 'OReb', extra: true },
      { ...num('tpm'), label: '3PM', extra: true }, { ...num('pf'), label: 'PF', extra: true },
      pc('fg_pct', 'FG%'), pc('tp_pct', '3P%'), pc('ft_pct', 'FT%'), pc('ts', 'TS%'),
    ];
    mount(slot, html`<section class="panel flush st-table"><div class="st-tools"><p class="st-note">${plural(rows.length, 'player')}</p>${colsButton()}</div><div id="ps-t"></div></section>`);
    const table = createTable(slot.querySelector('#ps-t'), { caption: 'Player stats', rows, sortKey: 'pts', tools: false, all: prefs.all, rowClass: (r) => (r.friend ? 'mine' : ''), pin: (r) => r.friend, columns });
    wireCols(slot, [table]);
  };
  const seg = host.querySelector('#ps-mode');
  seg.onclick = (e) => {
    const b = e.target.closest('[data-mode]');
    if (!b || b.getAttribute('aria-checked') === 'true') return;
    seg.querySelectorAll('button').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
    view.mode = b.dataset.mode;
    draw();
  };
  seg.onkeydown = (e) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(e.key)) return;
    e.preventDefault();
    const other = seg.querySelector('[aria-checked="false"]');
    other?.click();
    other?.focus();
  };
  mountFriendToggle(host.querySelector('#ps-ff'), (on) => { view.only = on; draw(); }, { fallback: friends.length > 0 });
  draw();
}

function leagueContext(rows, friends, stats, teams, ctx) {
  const rules = qualifyRules(stats);
  const tops = [['pts', 'PTS'], ['reb', 'REB'], ['ast', 'AST']].map(([stat, label]) => [label, rankPlayers(rows, { stat, mode: 'pg', qualified: true, rules })[0]]).filter(([, r]) => r);
  const lv = LEVELS[ctx.league];
  return html`<h2 id="st-ctx-h">${lv} at a glance</h2>
    ${tops.length ? html`<p class="st-ctx-sub">League leaders, per game</p><ul class="st-ctx-list">${tops.map(([label, r]) => html`<li class="${r.friend ? 'mine' : ''}"><span class="caption">${label}</span>${playerLink(r.id, r.name)}<b>${oneDecimal(r.value)}</b></li>`)}</ul>
      <a class="chev-link" href="leagues.html?league=${ctx.league}&tab=leaders&friends=0">All ${lv} leaders</a>` : ''}
    <p class="st-ctx-sub">Your friends' teams</p><div id="st-ctx-teams"><ul class="st-ctx-list">${[...new Set(friends.map((f) => f.team))].map((t) => html`<li><span class="st-ctx-team">${teamCell(teams, t)}</span></li>`)}</ul></div>
    <a class="chev-link" href="${ctx.link('standings')}">Standings</a>`;
}

function teamPlaces(table, friends, teams) {
  const sorted = [...table].sort((a, b) => b.pct - a.pct);
  return html`<ul class="st-ctx-list">${[...new Set(friends.map((f) => f.team))].map((t) => {
    const r = sorted.find((x) => x.team === t);
    const div = r ? sorted.filter((x) => x.division === r.division) : [];
    const place = div.indexOf(r) + 1;
    return html`<li><span class="st-ctx-team">${teamCell(teams, t)}</span>${r ? html`<small>${r.w}-${r.l}${place ? ', ' + place + (['st', 'nd', 'rd'][place - 1] || 'th') + ' in Div ' + r.division : ''}</small>` : ''}</li>`;
  })}</ul>`;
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
  const rateCat = (c) => /%/.test(c.label);
  mount(host, html`<section class="panel">${head('Team stat leaders', 'Per game')}<div class="idx-boards">${cats.map((c) => rankTable(c.label, c.rows,
    { label: 'Team', render: (r) => teamCell(teams, r.team) },
    { label: rateCat(c) ? 'Pct' : 'Avg', render: (r) => (rateCat(c) && r.value <= 1 ? pct(r.value) : oneDecimal(r.value)) }))}</div></section>`);
}

function movesView(host, data, teams) {
  const rows = data?.transactions || [];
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
  const side = (s, won) => html`<div class="br-side ${won ? 'won' : ''}"><span class="br-seed">${s.seed ?? ''}</span>${teamCell(teams, s.team)}<b class="num">${s.wins}</b></div>`;
  mount(host, html`<section class="panel">${head(po.season + ' playoffs')}
    <div class="bracket">${po.rounds.map((r) => html`<div class="br-round"><p class="caption">${r.name}</p>
      ${r.series.map((s) => html`<div class="br-series">${side(s.a, s.a.wins > s.b.wins)}${side(s.b, s.b.wins > s.a.wins)}</div>`)}</div>`)}</div></section>`);
}

function champsView(host, champs, teams) {
  const rows = champs?.champions || [];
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


const RENDER = {
  standings: standingsView, pstand: playoffStandingsView, schedule: (h, d, t, ctx) => scheduleView(h, d, ctx.league, t, ctx.mates, ctx.people),
  players: playersView, teams: teamsView, moves: movesView,
  weekly: weeklyView, awards: awardsView, playoffs: playoffsView, champs: champsView, rosters: rostersView,
};

const LEADERS = (league, friends) => 'leagues.html?' + new URLSearchParams({ ...(league ? { league } : {}), tab: 'leaders', ...(friends ? { friends } : {}) });
const moved = param('view') === 'leaders';
if (moved) location.replace(LEADERS(param('league'), param('friends')));

runPage(app, async () => {
  if (moved) return;
  const [{ universe, teams }, index] = await Promise.all([loadUniverse(), getJson('players/index.json').catch(() => ({ players: [] }))]);
  const mine = (index.players || []).filter((p) => p.friend);
  const avatars = new Map(mine.map((p) => [p.id, p.avatar]));
  const friendIds = new Set(mine.map((p) => p.id));
  const keys = universe.leagues.map((l) => l.key);
  const current = { league: keys.includes(param('league')) ? param('league') : keys[0], view: VIEW_FILES[param('view')] ? param('view') : START };
  const known = new Map();
  const fileOf = (league, v) => 'leagues/' + league + '/' + VIEW_FILES[v] + '.json';
  const probe = (league, v) => {
    const key = league + '/' + VIEW_FILES[v];
    if (!known.has(key)) known.set(key, settle(getJson(fileOf(league, v))).then((r) => { if (r.error) known.delete(key); return r; }));
    return known.get(key);
  };

  mount(app, html`<div class="page-head"><h1>Stats</h1><p>Season ${universe.season}, day ${universe.day}. Your friends first.</p></div>
    <div class="page-tabs"><div id="league-tabs"></div></div>
    <div class="st-nav">
      <nav class="st-views" aria-label="Stats views">${MAIN.map(([id, label]) => (id === 'leaders' ? html`<a href="${LEADERS(current.league)}" data-out="leaders">${label}</a>` : html`<a href="stats.html?view=${id}" data-view="${id}">${label}</a>`))}
        <button type="button" class="st-more-btn" aria-expanded="false" aria-controls="st-more"><span class="st-more-label">More</span><span class="st-caret" aria-hidden="true"></span></button></nav>
      <div class="st-more" id="st-more" hidden><p class="st-more-h" id="st-more-h"></p><ul aria-labelledby="st-more-h"></ul></div>
    </div>
    <div id="view" aria-live="polite"></div>`);
  const view = document.getElementById('view');
  const nav = app.querySelector('.st-views');
  const moreBtn = app.querySelector('.st-more-btn');
  const pop = document.getElementById('st-more');
  const link = (id) => 'stats.html?league=' + current.league + (id === START ? '' : '&view=' + id);
  let seq = 0;

  const paintMenu = () => {
    nav.querySelectorAll('a[data-view]').forEach((a) => {
      a.href = link(a.dataset.view);
      a.toggleAttribute('aria-current', a.dataset.view === current.view);
      if (a.dataset.view === current.view) a.setAttribute('aria-current', 'page');
    });
    nav.querySelector('[data-out]').href = LEADERS(current.league);
    const inMore = LABEL[current.view] && !MAIN.some(([id]) => id === current.view);
    moreBtn.classList.toggle('on', !!inMore);
    moreBtn.setAttribute('aria-label', inMore ? 'More tables, showing ' + LABEL[current.view] : 'More tables');
    document.getElementById('st-more-h').textContent = 'More ' + LEVELS[current.league] + ' tables';
    paintList();
  };
  const states = new Map();
  const stateOf = (id) => states.get(current.league + '/' + id) || { state: 'loading', count: 0 };
  const isOff = (id) => ['unpublished', 'empty'].includes(stateOf(id).state);
  const pill = (id) => html`<small class="st-pill is-${stateOf(id).state}">${statusText(id, stateOf(id))}</small>`;
  const paintList = () => {
    const had = pop.contains(document.activeElement) ? document.activeElement.dataset.view : null;
    const live = MORE.filter(([id]) => !isOff(id));
    const off = MORE.filter(([id]) => isOff(id));
    mount(pop.querySelector('ul'), html`${live.map(([id, label]) => html`<li><a class="st-item" href="${link(id)}" data-view="${id}" ${id === current.view ? html`aria-current="page"` : ''}>
      <span>${label}</span>${pill(id)}</a></li>`)}
      <li><a class="st-item" href="draft.html"><span>Draft board</span><small class="st-pill">Own page <span aria-hidden="true">&rarr;</span></small></a></li>
      ${off.length ? html`<li class="st-off-h">Not posted yet</li>${off.map(([id, label]) => html`<li class="st-off"><span class="st-item is-off" ${id === current.view ? html`aria-current="page"` : ''}>${label}</span></li>`)}` : ''}`);
    if (had) (pop.querySelector('[data-view="' + had + '"]') || pop.querySelector('a'))?.focus();
  };
  let checking = null;
  const checkMore = () => {
    const league = current.league;
    if (MORE.every(([id]) => states.has(league + '/' + id))) return;
    if (checking === league) return;
    checking = league;
    Promise.all(MORE.map(([id]) => probe(league, id).then((r) => { states.set(league + '/' + id, viewState(id, r)); })))
      .then(() => { if (checking === league) checking = null; if (league === current.league) paintList(); });
  };
  const setOpen = (open, focus = false) => {
    pop.hidden = !open;
    moreBtn.setAttribute('aria-expanded', String(open));
    if (open) { checkMore(); if (focus) pop.querySelector('a')?.focus(); }
  };

  const show = async () => {
    const token = ++seq;
    const { league, view: v } = current;
    setParams({ league, view: v === START ? '' : v });
    paintMenu();
    loadingMessage(view, 'Loading ' + LEVELS[league] + ' ' + LABEL[v].toLowerCase() + '...');
    const result = await probe(league, v);
    if (token !== seq) return;
    const st = viewState(v, result);
    const toFriends = v === 'players' ? [['players.html', 'Meet the players', true]] : [[link('players'), 'Your friends’ stats', true]];
    if (st.state === 'failed') return failCard(view, LABEL[v] + ' did not load. Your player is safe.', { retry: show, links: v === 'players' ? [] : [[link('players'), 'Your friends’ stats']] });
    if (st.state === 'unpublished') {
      return stateCard(view, { tone: 'wait', badge: 'Not posted yet', title: LABEL[v] + ' not posted yet',
        text: 'This ' + LEVELS[league] + ' table is not on the site yet. It usually shows up after a nightly sim.', actions: toFriends, retry: show });
    }
    if (st.state === 'empty') {
      const [title, text] = emptyCopy(v, universe);
      return stateCard(view, { badge: 'Nothing yet', title, text, actions: toFriends });
    }
    const ctx = { league, avatars, friendIds, mates: new Map(), people: new Map(mine.map((p) => [p.id, p])) };
    if (v === 'standings' || v === 'pstand' || v === 'schedule') {
      const stats = await probe(league, 'players');
      if (token !== seq) return;
      for (const p of stats.data ? decode(stats.data) : []) if (p.friend) ctx.mates.set(p.team, [...(ctx.mates.get(p.team) || []), p.name]);
    }
    if (v === 'players') Object.assign(ctx, { link, standings: probe(league, 'standings') });
    RENDER[v](view, result.data, teams, ctx);
    setTimeout(checkMore, 1200);
  };

  const go = (id) => {
    if (!LABEL[id]) return;
    current.view = id;
    setOpen(false);
    show();
  };
  app.querySelector('.st-nav').onclick = (e) => {
    if (e.target.closest('.st-more-btn')) return setOpen(pop.hidden, e.detail === 0);
    const a = e.target.closest('a[data-view]');
    if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
    e.preventDefault();
    const back = pop.contains(a) ? moreBtn : a;
    go(a.dataset.view);
    back.focus();
  };
  app.querySelector('.st-nav').onkeydown = (e) => {
    if (e.key === 'Escape' && !pop.hidden) { setOpen(false); moreBtn.focus(); }
  };
  document.addEventListener('click', (e) => { if (!pop.hidden && !e.target.closest('.st-nav')) setOpen(false); });
  pop.addEventListener('focusout', (e) => { if (!app.querySelector('.st-nav').contains(e.relatedTarget) && e.relatedTarget) setOpen(false); });
  const leagueTabs = universe.leagues.map((l) => ({ id: l.key, label: LEVELS[l.key], className: 'lv-' + l.key }));
  renderTabs(document.getElementById('league-tabs'), leagueTabs, current.league, (id) => { current.league = id; show(); }, { label: 'League', panelId: 'view', initial: false });
  show();
}, { empty: 'Stats tables fill in after the first night of games.' });
