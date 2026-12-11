import { html, mount, raw, whenNear } from '../lib/dom.js?v=fe694eb2db';
import { createTable } from '../lib/table.js?v=3dd900454b';
import { LEVELS, levelBadge, teamAbbr, teamLink } from '../lib/format.js?v=33de6c4aba';
import { delta } from '../charts/mini.js?v=cc09425040';
import { gameChart, stackBar } from '../charts/games.js?v=b87a8d9202';
import { advanced, decode, gameScore, per36, perGame, rolling, seasonAdvanced, splitGroups, sum } from './calc.js?v=ecbfbfb59a';

const pct1 = (v) => (v == null ? '-' : (v * 100).toFixed(1) + '%');
const one = (v) => (v == null ? '-' : Number(v).toFixed(1));
const two = (v) => (v == null ? '-' : Number(v).toFixed(2));
const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const shortDate = (g) => (g.date ? MONTH[Number(g.date.slice(5, 7)) - 1] + ' ' + Number(g.date.slice(8, 10)) : 'Day ' + g.day);

const TILES = [
  { key: 'ts', label: 'TS%', hint: 'Shooting, counting threes and free throws', f: pct1, scale: 100, suffix: '%' },
  { key: 'efg', label: 'eFG%', hint: 'FG% with threes worth more', f: pct1, scale: 100, suffix: '%' },
  { key: 'usg', label: 'USG%', hint: 'Share of team plays used while on the floor', f: (v) => (v == null ? '-' : v.toFixed(1) + '%'), digits: 1 },
  { key: 'astTo', label: 'AST/TO', hint: 'Assists for every turnover', f: two, digits: 2 },
  { key: 'gmsc', label: 'Game score', hint: 'One number for a night. 10 is solid, 20 is great', f: one, digits: 1 },
  { key: 'per', label: 'PER', hint: 'FBPB3 efficiency rating, 15 is average', f: one, digits: 1 },
  { key: 'tpRate', label: '3PA rate', hint: 'Share of shots that are threes', f: pct1, scale: 100, suffix: '%' },
];
const P36 = [['pts', 'PTS'], ['reb', 'REB'], ['ast', 'AST'], ['stl', 'STL'], ['blk', 'BLK'], ['tov', 'TO']];
const LOG_STATS = [
  { key: 'pts', label: 'PTS', long: 'Points' }, { key: 'reb', label: 'REB', long: 'Rebounds' },
  { key: 'ast', label: 'AST', long: 'Assists' }, { key: 'gmsc', label: 'GmSc', long: 'Game score' },
];
const HIGH_LABEL = { pts: 'points', reb: 'rebounds', ast: 'assists', stl: 'steals', blk: 'blocks', tpm: 'threes' };

function section(id, title, note) {
  return html`<details class="panel flush disclose deep" id="${id}"><summary><span><b>${title}</b><span class="muted" id="${id}-note">${note}</span></span></summary><div class="deep-body" id="${id}-body"></div></details>`;
}

export function deepShell(player) {
  const games = decode(player.game_log);
  const last = games[games.length - 1];
  const logNote = last ? `${games.length} games. Last: ${last.pts} pts ${last.home ? 'vs' : 'at'} ${last.opp}` : 'Box scores show up here after games are played';
  const home = games.filter((g) => g.home);
  const away = games.filter((g) => !g.home);
  const avgPts = (list) => (list.reduce((a, g) => a + (g.pts || 0), 0) / list.length).toFixed(1);
  const splitNote = home.length && away.length ? `Home ${avgPts(home)} pts, away ${avgPts(away)}` : 'Home, away, wins, losses, by month';
  return html`<div class="deep-stack">
    ${section('adv', 'Advanced', 'Efficiency, per 36, shot profile')}
    ${section('splits', 'Splits', splitNote)}
    ${section('log', 'Game log', logNote)}</div>`;
}

function tileHtml(t, now, before) {
  const v = now[t.key];
  return html`<div class="adv-tile" title="${t.hint}"><span class="adv-label">${t.label}</span><b class="adv-val">${t.f(v)}</b>
    ${before && before[t.key] != null && v != null ? delta(v, before[t.key], { digits: t.digits ?? 1, scale: t.scale || 1, suffix: t.suffix || '' }) : ''}
    <small>${t.hint}</small></div>`;
}

function shotProfile(row) {
  const twos = 2 * Math.max(0, (row.fgm || 0) - (row.tpm || 0));
  const threes = 3 * (row.tpm || 0);
  const free = row.ftm || 0;
  const total = twos + threes + free;
  if (!total) return html`<p class="muted">No shots yet.</p>`;
  const share = (v) => Math.round((v / total) * 100) + '%';
  const parts = [{ key: 'two', value: twos, label: 'Twos' }, { key: 'three', value: threes, label: 'Threes' }, { key: 'ft', value: free, label: 'Free throws' }];
  return html`<p class="adv-sub">Where the points come from</p>
    ${raw(stackBar(parts, 'Points from twos ' + share(twos) + ', threes ' + share(threes) + ', free throws ' + share(free)))}
    <ul class="sb-legend">${parts.map((p) => html`<li><i class="sb-${p.key}"></i>${p.label} <b>${share(p.value)}</b></li>`)}</ul>`;
}

function seasonTable(host, seasons, teams) {
  const rows = [...seasons].reverse().map((s) => ({ ...s, ...seasonAdvanced(s), p36: per36({ ...s, min: s.mpg }, 'pts') }));
  createTable(host, {
    caption: 'Advanced stats by season', rows, sortKey: null,
    rowClass: (r) => 'lv-' + r.level,
    columns: [
      { key: 'season', label: 'Season', render: (r) => html`${r.season} ${levelBadge(r.level)}` },
      { key: 'team', label: 'Team', left: true, render: (r) => teamAbbr(teams, r.team) },
      { key: 'ts', label: 'TS%', render: (r) => pct1(r.ts) }, { key: 'efg', label: 'eFG%', render: (r) => pct1(r.efg) },
      { key: 'astTo', label: 'AST/TO', render: (r) => two(r.astTo) }, { key: 'gmsc', label: 'GmSc', render: (r) => one(r.gmsc), strong: true },
      { key: 'p36', label: 'PTS/36', render: (r) => one(r.p36) }, { key: 'tpRate', label: '3PA rate', render: (r) => pct1(r.tpRate) },
    ],
  });
}

function advancedHtml(player, seasons, sel, logTotals) {
  const row = sel === 'career' ? null : seasons[sel];
  const careerRow = sel === 'career' ? careerAverages(seasons) : null;
  const shown = row || careerRow;
  if (!shown) return html`<p class="muted">No games yet.</p>`;
  const now = seasonAdvanced(shown);
  const fromLog = row && logTotals && player.game_log.season === row.season && player.game_log.level === row.level;
  if (fromLog) Object.assign(now, { usg: now.usg ?? advanced(logTotals).usg, gmsc: advanced(logTotals).gmsc });
  const before = row ? seasonAdvanced(seasons[sel - 1]) : null;
  const avail = TILES.filter((t) => now[t.key] != null);
  const tiles = avail.slice(0, avail.length >= 6 ? 6 : 4);
  const p36 = { ...shown, min: shown.mpg };
  const label = row ? row.season + ' ' + LEVELS[row.level] : 'Career';
  return html`<p class="adv-sub">${label}${row ? ', change from the season before' : ''}</p>
    <div class="adv-tiles">${tiles.map((t) => tileHtml(t, now, before))}</div>
    <div class="adv-two">
      <div><p class="adv-sub">Per 36 minutes</p><ul class="p36">${P36.map(([k, l]) => html`<li><b>${one(per36(p36, k))}</b><span>${l}</span></li>`)}</ul></div>
      <div>${shotProfile(shown)}</div>
    </div>
    ${seasons.length > 1 ? html`<details class="more" id="adv-more"><summary>Every season</summary><div id="adv-table"></div></details>` : ''}`;
}

function careerAverages(seasons) {
  const gp = seasons.reduce((a, s) => a + (s.gp || 0), 0);
  if (!gp) return null;
  const out = { gp };
  for (const k of ['mpg', 'pts', 'reb', 'oreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta']) {
    out[k] = seasons.reduce((a, s) => a + (s[k] || 0) * (s.gp || 0), 0) / gp;
  }
  return out;
}

function splitsHtml(games) {
  if (!games.length) return html`<p class="muted">Splits need box scores. They fill in after the next sim.</p>`;
  const groups = [{ section: '', label: 'All games', games }, ...splitGroups(games)];
  let lastSection = '';
  const rows = groups.map((g) => {
    const t = sum(g.games);
    const a = advanced(t);
    const pg = perGame(t);
    const head = g.section && g.section !== lastSection ? html`<tr class="split-sec"><th colspan="10" scope="rowgroup">${g.section}</th></tr>` : '';
    lastSection = g.section;
    return html`${head}<tr class="${g.section ? '' : 'split-all'}"><th scope="row" class="left">${g.label}</th><td>${t.gp}</td><td>${t.w}-${t.l}</td>
      <td class="strong">${one(pg.pts)}</td><td>${one(pg.reb)}</td><td>${one(pg.ast)}</td><td>${pct1(a.fg)}</td><td>${pct1(a.tp)}</td><td>${pct1(a.ts)}</td><td>${one(a.gmsc)}</td></tr>`;
  });
  return html`<div class="table-wrap scrolls split-wrap" tabindex="0" role="region" aria-label="Splits"><table class="data splits-t">
    <caption class="sr-only">Per game splits</caption>
    <thead><tr><th class="left" scope="col">Split</th><th scope="col">GP</th><th scope="col">W-L</th><th scope="col">PTS</th><th scope="col">REB</th><th scope="col">AST</th><th scope="col">FG%</th><th scope="col">3P%</th><th scope="col">TS%</th><th scope="col">GmSc</th></tr></thead>
    <tbody>${rows}</tbody></table></div><p class="chart-hint">Per game. GmSc is game score.</p>`;
}

function logShell(player, games, teams) {
  if (!games.length) return html`<p class="muted">No box scores yet this season.</p>`;
  const log = player.game_log;
  const highs = Object.entries(player.game_highs || {}).filter(([, h]) => h.season === log.season && h.level === log.level);
  return html`<p class="adv-sub">${log.season} ${LEVELS[log.level]}${teams[player.team] ? html`<span class="dotsep"></span>${teamLink(teams, player.team, teams[player.team].nickname)}` : ''}<span class="dotsep"></span>${games.length} games</p>
    <div class="log-top"><div class="seg" role="radiogroup" aria-label="Stat to chart" id="log-stat">${LOG_STATS.map((s, i) => html`
      <button type="button" role="radio" aria-checked="${i === 0}" data-k="${s.key}" title="${s.long}">${s.label}</button>`)}</div></div>
    <div class="gc-wrap" id="log-chart"></div>
    <ul class="gc-legend"><li><i class="w"></i>Win</li><li><i class="l"></i>Loss</li><li><i class="hi"></i>Career high</li><li><i class="avg"></i>5 game average</li></ul>
    ${highs.length ? html`<p class="log-highs"><b>Career highs this season:</b> ${highs.map(([k, h]) => html`<span class="hi-chip">${h.v} ${HIGH_LABEL[k]}</span>`)}</p>` : ''}
    <div id="log-table"></div>
    ${games.length > 10 ? html`<button type="button" class="btn ghost small log-more" id="log-more" aria-expanded="false">Show all ${games.length} games</button>` : ''}`;
}

function isHigh(player, g, key) {
  const h = player.game_highs?.[key];
  return h && h.g === g.g && h.v === g[key];
}

function logTable(host, player, games, all, league, teams) {
  const shown = all ? [...games].reverse() : games.slice(-10).reverse();
  const cell = (key) => (g) => (isHigh(player, g, key) ? html`<span class="hi" title="Career high">${g[key]}</span>` : g[key]);
  const pair = (m, a) => (g) => g[m] + '-' + g[a];
  createTable(host, {
    caption: player.name + ' game log', rows: shown, sortKey: null,
    rowClass: (g) => (g.ph === 'p' ? 'po' : ''),
    columns: [
      { key: 'day', label: 'Date', sortValue: (g) => g.day, render: (g) => shortDate(g) },
      { key: 'opp', label: 'Opp', left: true, render: (g) => html`<span class="muted">${g.home ? 'vs' : 'at'}</span> ${teamAbbr(teams, g.opp)}` },
      { key: 'tm', label: 'Result', left: true, sortValue: (g) => g.tm - g.op, render: (g) => html`<a class="res ${g.tm > g.op ? 'w' : 'l'}" href="leagues.html?league=${league}&game=${g.g}">${g.tm > g.op ? 'W' : 'L'} ${g.tm}-${g.op}</a>` },
      { key: 'min', label: 'MIN' }, { key: 'pts', label: 'PTS', strong: true, render: cell('pts') },
      { key: 'reb', label: 'REB', render: cell('reb') }, { key: 'ast', label: 'AST', render: cell('ast') },
      { key: 'gmsc', label: 'GmSc', sortValue: gameScore, render: (g) => one(gameScore(g)) },
      { key: 'stl', label: 'STL', extra: true, render: cell('stl') }, { key: 'blk', label: 'BLK', extra: true, render: cell('blk') },
      { key: 'tov', label: 'TO', extra: true }, { key: 'pf', label: 'PF', extra: true },
      { key: 'fgm', label: 'FG', extra: true, render: pair('fgm', 'fga') },
      { key: 'tpm', label: '3P', extra: true, render: (g) => (isHigh(player, g, 'tpm') ? html`<span class="hi" title="Career high">${g.tpm}-${g.tpa}</span>` : g.tpm + '-' + g.tpa) },
      { key: 'ftm', label: 'FT', extra: true, render: pair('ftm', 'fta') },
    ],
  });
}

function wireLog(body, player, games, teams) {
  const chartBox = body.querySelector('#log-chart');
  const league = player.game_log.level;
  let stat = LOG_STATS[0];
  let all = false;
  const labeled = games.map((g) => ({ ...g, short: shortDate(g), label: shortDate(g) + (g.home ? ' vs ' : ' at ') + g.opp }));
  const draw = () => {
    const value = stat.key === 'gmsc' ? gameScore : (g) => g[stat.key] || 0;
    gameChart(chartBox, {
      games: labeled, value, avg: rolling(labeled.map(value)), label: stat.long + ' by game, with 5 game average', name: stat.label,
      format: stat.key === 'gmsc' ? (v) => v.toFixed(0) : (v) => String(Math.round(v)),
      high: (g) => stat.key !== 'gmsc' && isHigh(player, g, stat.key),
    });
  };
  whenNear(chartBox, draw, '200px', false);
  const seg = body.querySelector('#log-stat');
  seg.onclick = (e) => {
    const b = e.target.closest('[data-k]');
    if (!b) return;
    stat = LOG_STATS.find((s) => s.key === b.dataset.k);
    seg.querySelectorAll('[data-k]').forEach((x) => x.setAttribute('aria-checked', x === b));
    draw();
  };
  const tableHost = body.querySelector('#log-table');
  logTable(tableHost, player, games, all, league, teams);
  const more = body.querySelector('#log-more');
  if (more) more.onclick = () => {
    all = !all;
    logTable(tableHost, player, games, all, league, teams);
    more.setAttribute('aria-expanded', all);
    more.textContent = all ? 'Show last 10' : 'Show all ' + games.length + ' games';
  };
}

export function wireDeep(root, player, seasons, teams) {
  const games = decode(player.game_log);
  const logTotals = games.length ? sum(games) : null;
  const built = {};
  let sel = seasons.length - 1;
  const paintAdv = () => {
    const body = root.querySelector('#adv-body');
    mount(body, advancedHtml(player, seasons, sel, logTotals));
    const more = body.querySelector('#adv-more');
    more?.addEventListener('toggle', () => {
      if (more.open && !more.dataset.done) { more.dataset.done = '1'; seasonTable(body.querySelector('#adv-table'), seasons, teams); }
    });
  };
  const builders = {
    adv: paintAdv,
    splits: () => mount(root.querySelector('#splits-body'), splitsHtml(games)),
    log: () => {
      const body = root.querySelector('#log-body');
      mount(body, logShell(player, games, teams));
      if (games.length) wireLog(body, player, games, teams);
    },
  };
  for (const id of Object.keys(builders)) {
    const box = root.querySelector('#' + id);
    box?.addEventListener('toggle', () => {
      if (box.open && !built[id]) { built[id] = true; builders[id](); }
    });
  }
  return {
    update(next) {
      if (next === sel) return;
      sel = next;
      if (built.adv) paintAdv();
    },
  };
}
