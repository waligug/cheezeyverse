import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=4887853df1';
import { html, loadingMessage, mount, raw, runPage } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=b6cd1e1f26';
import { renderTabs } from './lib/tabs.js?v=c41c697b3b';
import { createTable } from './lib/table.js?v=eebb46bc80';
import { leadersBoard } from './stats/leaders.js?v=59d61b3883';
import { friendRows, friendsInGame, paintFaces, scoreCard } from './stats/game-card.js?v=05e650dc66';
import { emptyCopy, settle } from './stats/availability.js?v=2f8de89c84';
import { failCard, stateCard } from './stats/states.js?v=69f9022e18';
import { friendsOnly, mountFriendToggle, overallTag, withOverallRank } from './lib/friend-filter.js?v=c4db9f2922';
import { LEVELS, oneDecimal, pct, playerLink, rankMark, teamAbbr, teamCell, teamLink, teamName } from './lib/format.js?v=017155518b';

const app = document.getElementById('app');
initShell('leagues.html');

function standingsView(host, standings, teams, mates = new Set()) {
  const leader = standings.teams[0];
  const small = matchMedia('(max-width: 600px)').matches;
  const rows = standings.teams.map((r, i) => ({
    ...r, place: i + 1, gb: ((leader.w - r.w) + (r.l - leader.l)) / 2, diff: r.ppg - r.opp_ppg,
  }));
  return createTable(host, {
    caption: 'Standings', rows, sortKey: 'pct', tools: false, rowClass: (r) => (mates.has(r.team) ? 'mine' : ''),
    columns: [
      { key: 'team', label: 'Team', render: (r) => html`${rankMark(r.place)}${teamCell(teams, r.team)}`, sortValue: (r) => teamName(teams, r.team), strong: true },
      { key: 'w', label: 'W' }, { key: 'l', label: 'L' },
      { key: 'pct', label: 'PCT', extra: small, render: (r) => pct(r.pct) },
      { key: 'gb', label: 'GB', render: (r) => (r.gb ? r.gb.toFixed(1) : '-') },
      { key: 'streak', label: 'Strk' },
      { key: 'division', label: 'Div', extra: true }, { key: 'ppg', label: 'PPG', extra: true, render: (r) => oneDecimal(r.ppg) },
      { key: 'opp_ppg', label: 'Opp', extra: true, render: (r) => oneDecimal(r.opp_ppg) },
      { key: 'diff', label: 'Diff', extra: true, render: (r) => (r.diff > 0 ? '+' : '') + r.diff.toFixed(1) },
      { key: 'last10', label: 'L10', extra: true },
    ],
  });
}

function gameRow(game, league, teams) {
  const final = game.status === 'final';
  const won = (side) => final && game[side + '_score'] > game[(side === 'home' ? 'away' : 'home') + '_score'];
  const side = (s) => (won(s) ? html`<b>${teamLink(teams, game[s])}</b>` : teamLink(teams, game[s]));
  const score = final ? game.away_score + '-' + game.home_score : '';
  return html`<div class="game-row ${game.has_box ? 'has-box' : ''}"><span>${side('away')} <span class="at">at</span> ${side('home')}</span>
    ${game.has_box ? html`<a class="sc num" href="leagues.html?league=${league}&game=${game.id}" aria-label="Box score, ${teamName(teams, game.away)} ${game.away_score}, ${teamName(teams, game.home)} ${game.home_score}">${score}</a>` : html`<span class="sc num">${score}</span>`}</div>`;
}

function scheduleView(host, schedule, league, teams) {
  const all = [...new Set(schedule.games.map((g) => g.day))];
  const open = (d) => schedule.games.some((g) => g.day === d && g.status !== 'final');
  const days = [...all.filter(open).sort((a, b) => a - b), ...all.filter((d) => !open(d)).sort((a, b) => b - a)];
  if (!days.length) return mount(host, html`<div class="panel empty">No games on the schedule yet.</div>`);
  mount(host, html`<div class="panel">${schedule.games.some((g) => g.has_box) ? html`<p class="muted sched-hint">Tap a blue score to open the box score.</p>` : ''}${days.map((day) => html`
    <p class="caption day-label">Day ${day}${open(day) ? ', coming up' : ''}</p>
    <div class="game-list">${schedule.games.filter((g) => g.day === day).map((g) => gameRow(g, league, teams))}</div>`)}</div>`);
}

function leadersView(host, leaders, teams, friends, noList = false) {
  mount(host, html`<div class="ff-bar" id="lv-ff"></div><div id="lv-boards"></div>`);
  const boards = host.querySelector('#lv-boards');
  const isFriend = (r) => friends.has(r.player_id);
  const draw = (only) => {
    const cats = leaders.categories.map((cat) => ({ ...cat, rows: only ? withOverallRank(cat.rows, isFriend) : cat.rows }));
    if (only && !cats.some((c) => c.rows.length)) return mount(boards, html`<div class="panel empty">${noList ? 'Your friend list did not load, so we cannot pick out friends right now. Your player is safe.' : 'None of your friends crack these top lists yet.'}</div>`);
    mount(boards, html`<div class="grid two">${cats.map((cat) => html`
      <section class="panel flush"><div class="panel-title"><h3>${cat.label}</h3><span class="muted">${cat.key.endsWith('_pct') ? 'Percent' : 'Per game'}</span></div>
      <div data-cat="${cat.key}">${cat.rows.length ? '' : html`<p class="ff-empty pad">No friends on this list yet.</p>`}</div></section>`)}</div>`);
    for (const cat of cats) if (cat.rows.length) leaderTable(boards.querySelector('[data-cat="' + cat.key + '"]'), cat, teams, only, isFriend);
  };
  mountFriendToggle(host.querySelector('#lv-ff'), draw);
  draw(friendsOnly());
}

function leaderTable(slot, cat, teams, only, isFriend) {
  createTable(slot, {
    caption: cat.label, rows: cat.rows.map((r, i) => ({ ...r, rank: i + 1 })), sortKey: null,
    rowClass: (r) => (isFriend(r) ? 'mine' : ''),
    columns: [
      { key: 'name', label: 'Player', render: (r) => html`${rankMark(r.rank)}${playerLink(r.player_id, r.name, !only && isFriend(r))}${only ? overallTag(r.overall) : ''}` },
      { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
      { key: 'value', label: ({ pts: 'PTS', reb: 'REB', ast: 'AST', stl: 'STL', blk: 'BLK', tpm: '3PM', fg_pct: 'FG%', ft_pct: 'FT%', tp_pct: '3P%' })[cat.key] || cat.key.toUpperCase(), render: (r) => (cat.key.endsWith('_pct') ? pct(r.value) : oneDecimal(r.value)), strong: true },
    ],
  });
}

function boxTable(host, rows, label) {
  const total = (key) => rows.reduce((sum, r) => sum + (r[key] || 0), 0);
  const foot = { name: 'Team', min: '', pts: total('pts'), reb: total('reb'), ast: total('ast'), stl: total('stl'), blk: total('blk'),
    tov: total('tov'), pf: total('pf'), fg: total('fgm') + '-' + total('fga'), tp: total('tpm') + '-' + total('tpa'), ft: total('ftm') + '-' + total('fta') };
  createTable(host, {
    caption: label, rows, footRow: foot, rowClass: (r) => (r.friend ? 'mine' : ''),
    columns: [
      { key: 'name', label: 'Player', sortable: false, render: (r) => r.player_id !== undefined && r.pos ? html`${r.friend ? html`<span class="sr-only">Friend: </span>` : ''}${playerLink(r.player_id, r.name)} <span class="muted">${r.pos}</span>` : r.name },
      { key: 'min', label: 'Min', sortable: false }, { key: 'pts', label: 'Pts', sortable: false, strong: true },
      { key: 'reb', label: 'Reb', sortable: false }, { key: 'ast', label: 'Ast', sortable: false },
      { key: 'stl', label: 'Stl', sortable: false, extra: true }, { key: 'blk', label: 'Blk', sortable: false, extra: true },
      { key: 'tov', label: 'TO', sortable: false, extra: true }, { key: 'pf', label: 'PF', sortable: false, extra: true },
      { key: 'fg', label: 'FG', sortable: false, extra: true, render: (r) => r.fg || r.fgm + '-' + r.fga },
      { key: 'tp', label: '3P', sortable: false, extra: true, render: (r) => r.tp || r.tpm + '-' + r.tpa },
      { key: 'ft', label: 'FT', sortable: false, extra: true, render: (r) => r.ft || r.ftm + '-' + r.fta },
    ],
  });
}

async function boxView(gameId, league, teams, people = new Map()) {
  const got = await settle(getJson('leagues/' + league + '/games/' + gameId + '.json'));
  const game = got.data;
  if (!game?.box) {
    mount(app, html`<a class="back-link" href="leagues.html?league=${league}&tab=schedule">Back to ${LEVELS[league]} schedule</a><div id="box-state"></div>`);
    const slot = document.getElementById('box-state');
    const sched = [['leagues.html?league=' + league + '&tab=schedule', 'Open the ' + LEVELS[league] + ' schedule', true]];
    if (got.error && got.error.status !== 404) {
      return failCard(slot, 'This box score did not load. Your player is safe.', { retry: () => boxView(gameId, league, teams, people), links: [[sched[0][0], sched[0][1]]] });
    }
    return stateCard(slot, { tone: 'wait', badge: 'No box score', title: 'This box score is not on the site',
      text: 'The final score is still on the schedule, and every saved box score is one tap from there.', actions: sched });
  }
  const crew = friendsInGame(game);
  const sides = crew.length && crew.every((r) => r.side === 'home') ? ['home', 'away'] : ['away', 'home'];
  const quarterRow = (side) => html`<tr><td class="left">${teamAbbr(teams, game[side])}</td>${game.quarters[side].map((q) => html`<td>${q}</td>`)}<td><b>${game[side + '_score']}</b></td></tr>`;
  mount(app, html`
    <a class="back-link" href="leagues.html?league=${league}&tab=schedule">Back to ${LEVELS[league]} schedule</a>
    <section class="panel" aria-label="Final score">
      <p class="caption" style="text-align:center">Day ${game.day}, final</p>
      ${scoreCard(game, teams)}
      <div class="table-wrap quarters"><table class="data"><thead><tr><th class="left">Team</th>${game.quarters.home.map((_, i) => html`<th>${i < 4 ? 'Q' + (i + 1) : 'OT'}</th>`)}<th>T</th></tr></thead>
      <tbody>${quarterRow('away')}${quarterRow('home')}</tbody></table></div>
    </section>
    ${crew.length ? html`<section class="panel box-crew" aria-labelledby="h-box-crew"><div class="panel-title"><h2 id="h-box-crew">Your friends in this game</h2><span class="muted">This game only</span></div>
      ${friendRows(game, crew, teams)}</section>` : ''}
    ${sides.map((side) => html`<section class="panel flush"><div class="panel-title"><h2>${teamLink(teams, game[side])}</h2></div><div id="box-${side}"></div></section>`)}`);
  paintFaces(app, people, teams);
  boxTable(document.getElementById('box-away'), game.box.away, teamName(teams, game.away) + ' box score');
  boxTable(document.getElementById('box-home'), game.box.home, teamName(teams, game.home) + ' box score');
}

runPage(app, async () => {
  const [{ universe, teams }, index] = await Promise.all([loadUniverse(), getJson('players/index.json').catch(() => ({ players: [], failed: true }))]);
  const friends = new Set(index.players.filter((p) => p.friend).map((p) => p.id));
  const mateTeams = (lg) => new Set(index.players.filter((p) => p.friend && p.level === lg).map((p) => p.team));
  const keys = universe.leagues.map((l) => l.key);
  const league = keys.includes(param('league')) ? param('league') : keys[0];
  if (param('game')) return boxView(param('game'), league, teams, new Map(index.players.map((p) => [p.id, p])));

  mount(app, html`<div class="page-head"><h1>Leagues</h1><p>Season ${universe.season}, day ${universe.day}. <a href="stats.html?league=${league}">Player stats and more</a></p></div>
    <div class="page-tabs"><div id="league-tabs"></div><div id="view-tabs"></div></div><div id="view" role="tabpanel" aria-live="polite"></div>`);
  const view = document.getElementById('view');
  let current = { league, tab: ['standings', 'schedule', 'leaders'].includes(param('tab')) ? param('tab') : 'standings' };

  let seq = 0;
  let wide = matchMedia('(min-width: 900px)').matches;
  const show = async () => {
    const token = ++seq;
    const { tab } = current;
    setParams({ league: current.league, tab });
    loadingMessage(view, 'Loading ' + LEVELS[current.league] + ' ' + tab + '...');
    if (tab === 'leaders') {
      const stats = await getJson('leagues/' + current.league + '/stats.json').catch(() => null);
      if (token !== seq) return;
      const only = { 0: false, 1: true }[param('friends')];
      if (stats?.rows?.length) return leadersBoard(view, stats, teams, friends, { only, onAudience: () => setParams({ friends: '' }) });
    }
    const file = { standings: 'standings', schedule: 'schedule', leaders: 'leaders' }[tab];
    const got = await settle(getJson('leagues/' + current.league + '/' + file + '.json'));
    if (token !== seq) return;
    const label = { standings: 'Standings', schedule: 'The schedule', leaders: 'Leaders' }[tab];
    const toStats = [['stats.html?league=' + current.league, 'Your friends\u2019 stats', true]];
    if (got.error && got.error.status !== 404) return failCard(view, label + ' did not load. Your player is safe.', { retry: show, links: toStats });
    const data = got.data;
    const list = data && ({ standings: data.teams, schedule: data.games, leaders: data.categories })[tab];
    if (!Array.isArray(list)) {
      return stateCard(view, { tone: 'wait', badge: 'Not posted yet', title: label + ' not posted yet',
        text: 'This ' + LEVELS[current.league] + ' page is not on the site yet. It usually shows up after a nightly sim.', actions: toStats, retry: show });
    }
    if (!list.length) {
      const [title, text] = emptyCopy(tab === 'leaders' ? 'leaders' : tab, universe);
      return stateCard(view, { badge: 'Nothing yet', title, text, actions: toStats });
    }
    if (tab === 'standings') {
      mount(view, html`<section class="panel flush st-table"><div class="panel-title"><h2>${LEVELS[current.league]} standings</h2>
        <button type="button" class="st-cols" aria-pressed="${wide}"><span class="st-knob" aria-hidden="true"></span>More columns</button></div><div id="st"></div></section>`);
      const table = standingsView(document.getElementById('st'), data, teams, mateTeams(current.league));
      view.querySelector('.st-cols').onclick = (e) => {
        wide = e.currentTarget.getAttribute('aria-pressed') !== 'true';
        e.currentTarget.setAttribute('aria-pressed', String(wide));
        table.setAll(wide);
      };
    } else if (current.tab === 'schedule') scheduleView(view, data, current.league, teams);
    else leadersView(view, data, teams, friends, index.failed);
  };

  const leagueTabs = universe.leagues.map((l) => ({ id: l.key, label: LEVELS[l.key], className: 'lv-' + l.key }));
  const viewTabs = [{ id: 'standings', label: 'Standings' }, { id: 'schedule', label: 'Schedule' }, { id: 'leaders', label: 'Leaders' }];
  renderTabs(document.getElementById('league-tabs'), leagueTabs, current.league, (id) => { current.league = id; show(); }, { label: 'League', panelId: 'view' });
  renderTabs(document.getElementById('view-tabs'), viewTabs, current.tab, (id) => { current.tab = id; show(); }, { label: 'View', panelId: 'view', className: 'sub' });
}, { empty: 'Standings show up after the first night of games, so hang tight.' });
