import { getJson, loadUniverse, param } from './lib/data.js?v=4887853df1';
import { html, mount, raw, runPage, whenNear } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=3201227ae6';
import { createTable } from './lib/table.js?v=eebb46bc80';
import { LEVELS, oneDecimal, pct, pixelLevel, playerLink, plural, teamLink } from './lib/format.js?v=017155518b';
import { kitFor, mountAvatar } from './lib/avatar-slot.js?v=ab74a8b180';
import { historyHtml, loadHistory } from './team/history.js?v=2ea3c19c5c';
import { decode } from './stats/calc.js?v=0a6a3202cb';
import { dayFallback } from './stats/recent.js?v=877fb9db92';

const app = document.getElementById('app');
initShell('leagues.html');

const LEAD_STATS = [
  { key: 'pts', label: 'Points' }, { key: 'reb', label: 'Rebounds' }, { key: 'ast', label: 'Assists' },
  { key: 'stl', label: 'Steals' }, { key: 'blk', label: 'Blocks' }, { key: 'tpm', label: 'Threes' },
];
const ORDINAL = (n) => n + (['th', 'st', 'nd', 'rd'][(n % 100 > 10 && n % 100 < 14) ? 0 : n % 10] || 'th');

function findTeam(universe, key, leagueKey) {
  const want = String(key || '').toUpperCase();
  const leagues = [...universe.leagues].sort((a, b) => (b.key === leagueKey) - (a.key === leagueKey));
  for (const league of leagues) {
    const team = league.teams.find((t) => String(t.id).toUpperCase() === want || String(t.abbrev).toUpperCase() === want);
    if (team) return { team, league };
  }
  return null;
}

function inkOn(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return '#ffffff';
  const n = parseInt(m[1], 16);
  const lum = (0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  return lum > 0.62 ? '#0f2a42' : '#ffffff';
}

function crest(team) {
  const ink = inkOn(team.color);
  const shape = 'M32 3 L59 11 V35 C59 52 47 63 32 69 C17 63 5 52 5 35 V11 Z';
  const size = team.abbrev.length > 3 ? 14 : 17;
  return html`<svg class="crest" viewBox="0 0 64 72" role="img" aria-label="${team.city} ${team.nickname} crest">
    <defs><linearGradient id="crest-gloss" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fff" stop-opacity=".6"/><stop offset=".48" stop-color="#fff" stop-opacity=".12"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/></linearGradient></defs>
    <path d="${shape}" fill="${team.color}" stroke="#fff" stroke-width="3" stroke-linejoin="round"/>
    <path d="M32 9 L53 15 V34 C53 48 44 57 32 62 C20 57 11 48 11 34 V15 Z" fill="none" stroke="${ink}" stroke-opacity=".35" stroke-width="1.5"/>
    <path d="${shape}" fill="url(#crest-gloss)"/>
    <text x="32" y="${size === 17 ? 43 : 42}" text-anchor="middle" fill="${ink}" font-family="Baloo 2, Nunito, sans-serif" font-weight="800" font-size="${size}">${team.abbrev}</text>
  </svg>`;
}

function rosterRows(stats, index, teamId, leagueKey, friendIds) {
  const cols = stats?.cols || [];
  const rows = (stats?.rows || []).map((r) => Object.fromEntries(cols.map((c, i) => [c, r[i]]))).filter((r) => r.team === teamId);
  const seen = new Set(rows.map((r) => r.id).filter(Boolean));
  for (const p of index.players) {
    if (p.team === teamId && p.level === leagueKey && !seen.has(p.id)) rows.push({ id: p.id, name: p.name, pos: p.pos, friend: p.friend ? 1 : 0, gp: 0, gs: 0, min: 0 });
  }
  const per = (r, key) => (r.gp ? (r[key] || 0) / r.gp : null);
  const out = rows.map((r) => ({
    ...r, friend: Boolean(r.friend) || friendIds.has(r.id), mpg: per(r, 'min'),
    ppg: per(r, 'pts'), rpg: per(r, 'reb'), apg: per(r, 'ast'), spg: per(r, 'stl'), bpg: per(r, 'blk'), tpg: per(r, 'tov'), tpmg: per(r, 'tpm'),
    fg: r.fga ? r.fgm / r.fga : null, tp: r.tpa ? r.tpm / r.tpa : null, ft: r.fta ? r.ftm / r.fta : null,
  }));
  [...out].sort((a, b) => (b.mpg || 0) - (a.mpg || 0)).forEach((r, i) => { r.depth = r.gp ? i + 1 : null; });
  for (const r of out) {
    const starter = r.gp && r.gs >= r.gp / 2;
    r.role = !r.gp ? 'Not yet' : starter ? 'Starter' : r.depth === 6 ? 'Sixth man' : 'Bench';
  }
  return out;
}

function hero(team, league, standing, place, divPlace, roster) {
  const rec = standing ? standing.w + '-' + standing.l : '0-0';
  const streak = standing?.streak || '-';
  const rank = place ? (place <= 3 ? html`<span class="orb o${place}" style="--o:34px"><b>${place}</b></span>` : html`<b>${ORDINAL(place)}</b>`) : html`<b>-</b>`;
  const facts = [
    [html`<b>${rec}</b>`, 'Record'], [rank, 'In ' + LEVELS[league.key]],
    [html`<b class="${streak.startsWith('W') ? 'hot' : streak.startsWith('L') ? 'cold' : ''}">${streak}</b>`, 'Streak'],
    [html`<b>${standing?.last10 || '-'}</b>`, 'Last 10'],
  ];
  const diff = standing ? standing.ppg - standing.opp_ppg : null;
  return html`<section class="thero lv-${league.key}" style="--team:${team.color}" aria-label="${team.city} ${team.nickname}">
    <div class="th-crest">${crest(team)}</div>
    <div class="th-body">
      <div class="ph-badges">${pixelLevel(league.key)}${team.division ? html`<span class="th-div">Division ${team.division}${divPlace ? ', ' + ORDINAL(divPlace) : ''}</span>` : ''}</div>
      <h1><span class="th-city">${team.city}</span> ${team.nickname}</h1>
      <p class="th-sub">${team.arena ? html`Home court: ${team.arena}` : ''}${team.arena && roster.length ? html`<span class="dotsep"></span>` : ''}${roster.length ? plural(roster.length, 'player') : ''}</p>
    </div>
    <ul class="ph-facts th-facts">${facts.map(([v, l]) => html`<li>${v}<span>${l}</span></li>`)}</ul>
    ${standing ? html`<p class="th-line">Scores <b>${oneDecimal(standing.ppg)}</b> a game, gives up <b>${oneDecimal(standing.opp_ppg)}</b>. <span class="${diff >= 0 ? 'hot' : 'cold'}">${diff >= 0 ? '+' : ''}${diff.toFixed(1)}</span> a night.</p>` : ''}
  </section>`;
}

function elsewhere(index, teamId, league, teams) {
  const mates = index.players.filter((p) => p.friend && p.team !== teamId);
  const here = mates.filter((p) => p.level === league.key);
  const list = (here.length ? here : mates).slice(0, 6);
  return html`<section class="panel crew none" aria-labelledby="h-crew">
    <div class="panel-title"><h2 id="h-crew">None of your friends play here</h2></div>
    ${list.length ? html`<p class="crew-where">${here.length ? 'In ' + LEVELS[league.key] + ', your friends play for:' : 'Your friends play in other leagues:'}</p>
      <ul class="crew-go">${list.map((p) => html`<li><a href="player.html?id=${encodeURIComponent(p.id)}"><b>${p.name}</b><small>${teams[p.team] ? teams[p.team].city + ' ' + teams[p.team].nickname : p.team}${here.length ? '' : ', ' + LEVELS[p.level]}</small></a></li>`)}</ul>` : ''}
    <a class="btn ghost small" href="players.html">Find my player</a>
  </section>`;
}

const CHEV = '<svg class="ico plr-go" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';

// Same friend row as the Players page: who, last night, then the season.
function crewStrip(crew, team, teams) {
  if (!crew.length) return '';
  const avg = (p) => html`Season <b class="num">${oneDecimal(p.ppg)}</b> pts <b class="num">${oneDecimal(p.rpg)}</b> reb <b class="num">${oneDecimal(p.apg)}</b> ast`;
  return html`<section class="panel crew" aria-labelledby="h-crew">
    <div class="panel-title"><h2 id="h-crew">Your friends on this team</h2><span class="muted">${plural(crew.length, 'friend')}</span></div>
    <ul class="crew-list">${crew.map(({ last: { g, text } = {}, ...p }) => html`<li><a class="plr is-friend" href="player.html?id=${encodeURIComponent(p.id)}" style="--team:${team.color}">
      <span class="plr-av" data-crew="${p.id}"></span>
      <span class="plr-main"><span class="plr-top"><b class="plr-name">${p.name}</b></span>
        <span class="plr-sub">${[p.pos, p.role && p.role !== 'Not yet' ? p.role : '', p.mpg != null ? oneDecimal(p.mpg) + ' min a game' : ''].filter(Boolean).join(' · ')}</span>
        ${g ? html`<span class="plr-game"><i class="plr-res ${g.tm > g.op ? 'w' : 'l'}">${g.tm > g.op ? 'W' : 'L'} ${g.tm}-${g.op}</i><span class="plr-rest">${g.home ? 'vs' : 'at'} ${teams[g.opp]?.abbrev || g.opp} · ${g.min} min</span></span>
          <span class="plr-line"><b class="num">${g.pts}</b> pts <b class="num">${g.reb}</b> reb <b class="num">${g.ast}</b> ast</span>`
        : text ? html`<span class="plr-game"><i class="plr-res">Last game</i><span class="plr-rest">${text}</span></span>` : ''}
        ${p.ppg != null ? html`<span class="plr-avg">${avg(p)}</span>` : ''}</span>${raw(CHEV)}</a></li>`)}</ul>
  </section>`;
}

function section(id, title, note, open = false) {
  return html`<details class="panel flush disclose deep" id="${id}" ${open ? 'open' : ''}><summary><span><b>${title}</b><span class="muted">${note}</span></span></summary><div class="deep-body" id="${id}-body"></div></details>`;
}

function rosterTable(host, roster) {
  const n = (key) => (r) => (r[key] == null ? '-' : oneDecimal(r[key]));
  const p = (key) => (r) => (r[key] == null ? '-' : pct(r[key]));
  createTable(host, {
    caption: 'Roster', rows: roster, sortKey: 'mpg',
    rowClass: (r) => (r.friend ? 'mine' : ''),
    columns: [
      { key: 'name', label: 'Player', render: (r) => (r.friend ? html`<span class="sr-only">Friend: </span>${playerLink(r.id, r.name)}` : playerLink(r.id, r.name)), sortValue: (r) => r.name },
      { key: 'pos', label: 'Pos', left: true },
      { key: 'role', label: 'Role', left: true, extra: true, sortValue: (r) => -(r.depth || 99), render: (r) => html`<span class="role ${r.role === 'Starter' ? 'is-start' : ''}" title="${r.depth ? 'No. ' + r.depth + ' in minutes' : ''}">${r.role}</span>` },
      { key: 'mpg', label: 'MIN', render: n('mpg') },
      { key: 'ppg', label: 'PTS', render: n('ppg'), strong: true }, { key: 'rpg', label: 'REB', render: n('rpg') }, { key: 'apg', label: 'AST', render: n('apg') },
      { key: 'gp', label: 'GP', extra: true }, { key: 'gs', label: 'GS', extra: true },
      { key: 'spg', label: 'STL', extra: true, render: n('spg') }, { key: 'bpg', label: 'BLK', extra: true, render: n('bpg') },
      { key: 'tpg', label: 'TO', extra: true, render: n('tpg') }, { key: 'fg', label: 'FG%', extra: true, render: p('fg') },
      { key: 'tp', label: '3P%', extra: true, render: p('tp') }, { key: 'ft', label: 'FT%', extra: true, render: p('ft') },
    ],
  });
}

function gameLine(g, teamId, teams, league, first = false) {
  const home = g.home === teamId;
  const opp = home ? g.away : g.home;
  const final = g.status === 'final';
  const us = home ? g.home_score : g.away_score;
  const them = home ? g.away_score : g.home_score;
  const won = final && us > them;
  const res = final ? (won ? 'W ' : 'L ') + us + '-' + them : first ? 'Up next' : '';
  const resCls = 'tg-res ' + (final ? (won ? 'w' : 'l') : 'up');
  return html`<li class="tg-row">
    <span class="tg-day">Day ${g.day}</span>
    <span class="tg-opp"><span class="tg-at">${home ? 'vs' : 'at'}</span><i class="team-dot" style="background:${teams[opp]?.color || '#999'}"></i>${teamLink(teams, opp, teams[opp]?.nickname)}</span>
    ${g.has_box ? html`<a class="${resCls}" href="leagues.html?league=${league}&game=${encodeURIComponent(g.id)}" aria-label="${res}, box score">${res}<span class="tg-box">Box</span></a>` : html`<span class="${resCls}">${res}</span>`}
  </li>`;
}

function scheduleHtml(schedule, teamId, teams, league) {
  const games = (schedule?.games || []).filter((g) => g.home === teamId || g.away === teamId);
  if (!games.length) return html`<p class="muted">No games on the schedule yet.</p>`;
  const done = games.filter((g) => g.status === 'final').sort((a, b) => b.day - a.day);
  const next = games.filter((g) => g.status !== 'final').sort((a, b) => a.day - b.day);
  const split = (list) => {
    const w = list.filter((g) => (g.home === teamId ? g.home_score > g.away_score : g.away_score > g.home_score)).length;
    return w + '-' + (list.length - w);
  };
  const home = done.filter((g) => g.home === teamId);
  const away = done.filter((g) => g.away === teamId);
  return html`${done.length ? html`<p class="adv-sub">Recent results<span class="dotsep"></span>Home ${split(home)}<span class="dotsep"></span>Away ${split(away)}</p>
      <ul class="tg-list">${done.map((g) => gameLine(g, teamId, teams, league))}</ul>` : ''}
    ${next.length ? html`<p class="adv-sub tg-next">Coming up</p><ul class="tg-list">${next.map((g, i) => gameLine(g, teamId, teams, league, i === 0))}</ul>` : ''}
    ${done.some((g) => g.has_box) ? html`<p class="chart-hint">Tap a result marked Box to open the box score.</p>` : ''}`;
}

function leadersHtml(roster, leagueLeaders, teamId, teamGames) {
  const minGp = Math.max(1, Math.ceil((teamGames || 0) * 0.25));
  const pool = roster.filter((r) => r.gp >= minGp);
  const tiles = pool.length ? LEAD_STATS.map((s) => {
    const key = { pts: 'ppg', reb: 'rpg', ast: 'apg', stl: 'spg', blk: 'bpg', tpm: 'tpmg' }[s.key];
    const sorted = [...pool].sort((a, b) => (b[key] || 0) - (a[key] || 0));
    return { label: s.label, top: sorted[0], value: sorted[0][key], next: sorted[1], nextValue: sorted[1]?.[key] };
  }) : (leagueLeaders?.categories || []).map((c) => {
    const rows = c.rows.filter((r) => r.team === teamId);
    return rows.length ? { label: c.label, top: { id: rows[0].player_id, name: rows[0].name }, value: rows[0].value, next: rows[1] && { id: rows[1].player_id, name: rows[1].name }, nextValue: rows[1]?.value } : null;
  }).filter(Boolean);
  if (!tiles.length) return html`<p class="muted">No stats yet. Leaders show up after the first games.</p>`;
  const shooters = pool.filter((r) => r.fga >= 3 * r.gp).sort((a, b) => b.fg - a.fg);
  if (shooters.length) tiles.push({ label: 'FG%', top: shooters[0], value: shooters[0].fg, pct: true, next: shooters[1], nextValue: shooters[1]?.fg });
  return html`<p class="adv-sub">Per game${pool.length ? ', ' + minGp + '+ games played' : ''}</p>
    <ul class="tl-grid">${tiles.map((t) => html`<li class="tl-tile ${t.top.friend ? 'is-friend' : ''}">
      <span class="adv-label">${t.label}</span><b class="tl-val">${t.pct ? pct(t.value) : oneDecimal(t.value)}</b>
      <span class="tl-who">${playerLink(t.top.id, t.top.name)}${t.top.friend ? html` <span class="badge friend">Friend</span>` : ''}</span>
      ${t.next ? html`<small class="tl-next">Next: ${playerLink(t.next.id, t.next.name)} ${t.pct ? pct(t.nextValue) : oneDecimal(t.nextValue)}</small>` : ''}</li>`)}</ul>`;
}

function notFound(key) {
  mount(app, html`<div class="panel empty">No team called ${key || 'that'} in the Cheezeyverse. <a href="leagues.html">See every league</a></div>`);
}

runPage(app, async () => {
  const key = param('team');
  const [{ universe, teams }, index] = await Promise.all([loadUniverse(), getJson('players/index.json').catch(() => ({ players: [], failed: true }))]);
  const found = findTeam(universe, key, param('league'));
  if (!found) return notFound(key);
  const { team, league } = found;
  const lk = league.key;
  document.title = team.city + ' ' + team.nickname + ' - Cheezeyverse';
  const [standings, stats, schedule, leaders] = await Promise.all(['standings', 'stats', 'schedule', 'leaders'].map((f) => getJson('leagues/' + lk + '/' + f + '.json').catch(() => null)));
  const friendIds = new Set(index.players.filter((p) => p.friend).map((p) => p.id));
  const roster = rosterRows(stats, index, team.id, lk, friendIds);
  const list = standings?.teams || [];
  const at = list.findIndex((r) => r.team === team.id);
  const standing = list[at];
  const divList = list.filter((r) => (r.division ?? teams[r.team]?.division) === team.division);
  const divPlace = team.division && divList.length > 1 ? divList.findIndex((r) => r.team === team.id) + 1 : 0;
  const byIndex = Object.fromEntries(index.players.map((p) => [p.id, p]));
  const mine = roster.filter((r) => r.friend && r.id);
  const [files, homeFile] = await Promise.all([Promise.all(mine.map((r) => getJson('players/' + r.id + '.json').catch(() => null))),
    mine.length ? getJson('home.json').catch(() => null) : null]);
  const home = homeFile?.season === universe.season ? homeFile : null;
  const lastOf = async (f) => {
    const g = decode(f?.game_log).at(-1) || (f && home && !f.recent_games?.length ? decode(await dayFallback(f, home, getJson)).at(-1) : null);
    if (g) return { g };
    const r = f?.recent_games?.[0];
    return r ? { text: r.result + (r.opp ? ' vs ' + r.opp : '') + ', ' + r.line } : {};
  };
  const lasts = await Promise.all(files.map(lastOf));
  const crew = mine.map((r, i) => ({ ...r, last: lasts[i], avatar: byIndex[r.id]?.avatar }));
  const teamGames = stats?.team_games || (standing ? standing.w + standing.l : 0);
  const games = (schedule?.games || []).filter((g) => g.home === team.id || g.away === team.id);
  const finals = games.filter((g) => g.status === 'final').length;

  mount(app, html`
    <a class="back-link" href="leagues.html?league=${lk}">${LEVELS[lk]} standings</a>
    ${hero(team, league, standing, at + 1, divPlace, roster)}
    ${crew.length ? crewStrip(crew, team, teams) : index.failed ? '' : elsewhere(index, team.id, league, teams)}
    <div class="deep-stack">
      ${section('roster', 'Roster', roster.length ? plural(roster.length, 'player') + ', sorted by minutes' : stats ? 'No games played yet' : 'Roster did not load', true)}
      ${section('sched', 'Schedule and results', games.length ? plural(finals, 'result') + ', ' + (games.length - finals) + ' coming up' : 'Nothing scheduled yet', true)}
      ${section('leaders', 'Team leaders', 'Points, boards, dimes and more', true)}
      ${section('history', 'History', 'Past seasons, draft day and legends who played here')}
    </div>`);

  for (const slot of app.querySelectorAll('[data-crew]')) {
    const p = crew.find((c) => c.id === slot.dataset.crew);
    whenNear(slot, () => mountAvatar(slot, p?.avatar, { size: 56, name: p?.name || '', seed: p?.id || '', extra: kitFor({ team: team.id, ...p }, teams) }));
  }
  const body = (id) => app.querySelector('#' + id + '-body');
  const builders = {
    roster: () => (roster.length ? rosterTable(body('roster'), roster) : mount(body('roster'), html`<p class="muted">No roster yet.</p>`)),
    sched: () => mount(body('sched'), scheduleHtml(schedule, team.id, teams, lk)),
    leaders: () => mount(body('leaders'), leadersHtml(roster, leaders, team.id, teamGames)),
    history: async () => {
      mount(body('history'), html`<div class="loading">Digging through the archives...</div>`);
      const data = await loadHistory(index, team.id).catch(() => null);
      mount(body('history'), historyHtml(data, team, lk, teams, roster, universe.season));
    },
  };
  const built = {};
  const build = (id) => { if (!built[id]) { built[id] = true; builders[id](); } };
  for (const id of Object.keys(builders)) {
    const box = app.querySelector('#' + id);
    box.addEventListener('toggle', () => { if (box.open) build(id); });
    if (box.open) whenNear(box, () => build(id), '300px');
  }
}, { empty: 'The teams are still picking out jerseys, so check back after the first sim.' });
