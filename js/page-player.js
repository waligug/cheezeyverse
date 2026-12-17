import { NoDataError, getJson, hasUniverse, loadUniverse, param } from './lib/data.js?v=4887853df1';
import { html, mount, raw, runPage, whenNear } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=3201227ae6';
import { height, levelBadge, oneDecimal, money, ovrTier, pct, pixelLevel, ratingLabel, teamAbbr, teamLink, LEVELS } from './lib/format.js?v=017155518b';
import { cachedFace, kitFor, mountSprite, takePeek, warmAvatars } from './lib/avatar-slot.js?v=ab74a8b180';

const app = document.getElementById('app');
initShell('players.html');
warmAvatars();

// Only light modules load before the hand-off preview paints. Tables, charts and stat helpers arrive in parallel.
let createTable, lineChart, delta, meter, sparkline, deepShell, wireDeep, dayFallback, hasGames, homeEntry, recentPanel;
let asMode, bestsHtml, careerTotals, num, seasonLabel, statControls, trophyCase;
const heavy = Promise.all([import('./lib/table.js?v=eebb46bc80'), import('./charts/line.js?v=889e4fb822'), import('./charts/mini.js?v=8693187410'), import('./stats/player-deep.js?v=6306f87e29'),
  import('./stats/recent.js?v=6659716c7b'), import('./player-stats.js?v=edaf27ab64')]).then(([table, line, mini, deep, recent, stats]) => {
  ({ createTable } = table);
  ({ lineChart } = line);
  ({ delta, meter, sparkline } = mini);
  ({ deepShell, wireDeep } = deep);
  ({ dayFallback, hasGames, homeEntry, recentPanel } = recent);
  ({ asMode, bestsHtml, careerTotals, num, seasonLabel, statControls, trophyCase } = stats);
});

// Same shape and height as the finished last-game strip, so nothing below it moves when the full card lands.
function lineOnlyPanel(line, day, g = null, oppName = '') {
  const known = Object.fromEntries([...String(line).matchAll(/(\d+)\s*(pts|reb|ast)/gi)].map((m) => [m[2].toLowerCase(), m[1]]));
  const cell = (v, label) => html`<span class="gl-n"><b>${v ?? '-'}</b><small>${label}</small></span>`;
  const won = g && g.tm > g.op;
  return html`<section class="panel recent" aria-labelledby="h-recent" aria-busy="true">
    <div class="panel-title"><h2 id="h-recent">Last game</h2>${day ? html`<span class="muted">Day ${day}</span>` : ''}</div>
    ${/did not play/i.test(line) || (!g && !known.pts) ? html`<div class="lg-strip lg-known"><span class="lg-text">${line}</span></div>`
      : html`<div class="lg-strip ${g ? (won ? 'w' : 'l') : 'lg-known'}">
      <span class="lg-top"><span class="lg-res">${g ? html`${won ? 'W' : 'L'} <b>${g.tm}-${g.op}</b>` : html`<b>&nbsp;</b>`}</span><span class="lg-opp">${g ? (g.home ? 'vs ' : 'at ') + (oppName || g.opp) : ''}</span></span>
      <span class="lg-line">${cell(g?.min, 'MIN')}${cell(g?.pts ?? known.pts, 'PTS')}${cell(g?.reb ?? known.reb, 'REB')}${cell(g?.ast ?? known.ast, 'AST')}</span>
      <span class="lg-go">Box score</span></div>`}</section>`;
}

const METRICS = [
  { key: 'pts', short: 'PTS', long: 'Points per game', unit: 'PPG', total: 'Total points' },
  { key: 'reb', short: 'REB', long: 'Rebounds per game', unit: 'RPG', total: 'Total rebounds' },
  { key: 'ast', short: 'AST', long: 'Assists per game', unit: 'APG', total: 'Total assists' },
  { key: 'fg_pct', short: 'FG%', long: 'Field goal percentage', unit: 'FG%', pct: true },
  { key: 'tp_pct', short: '3P%', long: 'Three-point percentage', unit: '3P%', pct: true },
  { key: 'mpg', short: 'MIN', long: 'Minutes per game', unit: 'MPG', total: 'Total minutes' },
];
const GROUPS = [
  ['Scoring', ['InsideScoring', 'JumpShot', '3pShot', 'FtShot']],
  ['Playmaking', ['Handling', 'Passing']],
  ['Defense', ['PostDefense', 'PerimeterDefense', 'Stealing', 'Blocking']],
  ['Boards', ['OReb', 'DReb']],
  ['Athletic', ['Quickness', 'Jumping', 'Strength', 'Stamina']],
];
const BALL = '<svg viewBox="0 0 8 8" shape-rendering="crispEdges" aria-hidden="true"><path fill="#a4470f" d="M2 0h4v1h1v1h1v4H7v1H6v1H2V7H1V6H0V2h1V1h1z"/><path fill="#ef8a2c" d="M2 1h4v1h1v3H6v1H2V5H1V2h1z"/><path fill="#ffc27a" d="M2 1h2v1H2z"/><path fill="#5a2306" d="M3 0h1v8H3zM0 4h8v1H0z"/></svg>';

const pctText = (v) => (v == null ? '-' : (v * 100).toFixed(1) + '%');
const fmt = (m, mode) => (v, axis) => (m.pct ? (axis ? Math.round(v * 100) + '%' : pctText(v)) : axis ? Math.round(v).toLocaleString() : num(v, mode));
const unitOf = (m, mode) => (mode === 'tot' && !m.pct ? m.short : m.unit);
const longOf = (m, mode) => (mode === 'tot' && m.total ? m.total : m.long);
const short = (season) => "'" + String(season).slice(-2);

function careerRow(seasons) {
  const games = seasons.reduce((sum, s) => sum + (s.gp || 0), 0);
  if (!games) return null;
  const avg = (key) => seasons.reduce((sum, s) => sum + s[key] * s.gp, 0) / games;
  const made = (m, a) => seasons.reduce((s, x) => s + x[m] * x.gp, 0) / Math.max(seasons.reduce((s, x) => s + x[a] * x.gp, 0), 1);
  const row = { season: 'Career', level: null, team: null, gp: games, fg_pct: made('fgm', 'fga'), tp_pct: made('tpm', 'tpa'), ft_pct: made('ftm', 'fta') };
  for (const key of ['mpg', 'pts', 'reb', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta']) row[key] = avg(key);
  return row;
}

function statColumns(teams, mode) {
  const tot = mode === 'tot';
  const d = (key, label, extra = false) => ({ key, label: tot ? ({ PPG: 'PTS', RPG: 'REB', APG: 'AST', MPG: 'MIN', SPG: 'STL', BPG: 'BLK' })[label] || label : label, extra, render: (r) => num(r[key], mode) });
  const p = (key, label, extra = false) => ({ key, label, extra, render: (r) => pct(r[key]) });
  return [
    { key: 'season', label: 'Season', strong: true, render: (r) => (r.level ? html`${r.season} ${levelBadge(r.level)}` : r.season) },
    { key: 'team', label: 'Team', left: true, render: (r) => (r.team ? teamAbbr(teams, r.team) : '') },
    { key: 'gp', label: 'GP' }, d('pts', 'PPG'), d('reb', 'RPG'), d('ast', 'APG'), p('fg_pct', 'FG%'),
    d('mpg', 'MPG', true), d('stl', 'SPG', true), d('blk', 'BPG', true), d('tov', 'TO', true),
    d('fgm', 'FGM', true), d('fga', 'FGA', true), p('tp_pct', '3P%', true), d('tpm', '3PM', true), d('tpa', '3PA', true),
    p('ft_pct', 'FT%', true), d('ftm', 'FTM', true), d('fta', 'FTA', true), d('oreb', 'OREB', true), d('dreb', 'DREB', true),
  ];
}

function overall(r) {
  const vals = GROUPS.flatMap(([, keys]) => keys).map((k) => r[k]).filter((v) => typeof v === 'number');
  return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
}

function ratingSnapshots(player, seasons) {
  const levelOf = (season) => seasons.filter((s) => s.season === season).pop()?.level || player.level;
  const kept = (player.rating_history || []).filter((h) => h.ratings && Object.keys(h.ratings).length);
  const many = new Set(kept.map((h) => h.season)).size > 1;
  const list = kept.map((h) => ({ season: h.season, day: h.day, level: h.level || levelOf(h.season), ratings: h.ratings,
    label: h.day == null ? short(h.season) : (many ? short(h.season) + ' ' : '') + 'D' + h.day }));
  const last = list[list.length - 1];
  const nowSeason = seasons.length ? seasons[seasons.length - 1].season : null;
  if (player.ratings && Object.keys(player.ratings).length && (!last || (last.day == null && last.season < nowSeason))) {
    list.push({ season: nowSeason || 'Now', level: player.level, ratings: player.ratings, label: nowSeason ? short(nowSeason) : 'Now' });
  }
  return list;
}

const GENERIC_BIO = /^Plays [A-Z]{1,2} for the [^.]+\.\s*/;

function stageHtml(name, number) {
  return html`<div class="pcard-stage" id="stage">
      ${number != null ? html`<span class="pcard-corner"><b>#${number}</b></span>` : ''}
      <div class="court" aria-hidden="true"></div>
      <button type="button" class="sprite" id="sprite" aria-label="Make ${name} dribble">
        <span class="sprite-body" id="avatar"></span>
        <span class="ball">${raw(BALL)}</span><span class="ball-shadow"></span>
      </button>
    </div>`;
}

function peekHtml(peek) {
  return html`<a class="back-link" href="players.html">All players</a>
  <section class="pcard lv-${peek.level} is-peek${peek.last ? ' has-result' : ''}" style="--team:${peek.kit?.jersey_color || 'var(--sky-4)'}" aria-label="${peek.name} player card" aria-busy="true">
    ${stageHtml(peek.name, peek.kit?.number)}
    <div class="pcard-body"><div class="ph-top"><div>
      <div class="ph-badges">${pixelLevel(peek.level)} ${peek.friend ? html`<span class="badge friend">Friend</span>` : ''}</div>
      <h1>${peek.name}</h1></div></div>
      <p class="ph-team">${peek.teamName || 'No team yet'}</p>
      <ul class="ph-facts is-wait">${[[peek.pos, 'Pos'], ['', 'Height'], ['', 'Weight'], ['', 'Age']].map(([v, l]) => html`<li><b>${v || raw('&nbsp;')}</b><span>${l}</span></li>`)}</ul>
      ${peek.last ? html`<p class="ph-bio is-wait">&nbsp;</p><div class="ph-last" id="ph-last"></div>` : ''}</div>
  </section>
  ${peek.last ? lineOnlyPanel(peek.last, peek.day, peek.game, peek.oppName) : ''}
  <p class="pp-wait" role="status">Pulling up the full card...</p>`;
}

function hero(player, team, teams, latest, career, trim = false) {
  const ovr = player.ratings && Object.keys(player.ratings).length ? overall(player.ratings) : null;
  const bio = trim && player.bio ? player.bio.replace(GENERIC_BIO, '') : player.bio;
  const path = trim ? [] : player.path || [];
  const facts = [
    [player.pos, 'Pos'], [height(player.height), 'Height'], [player.weight ? player.weight + ' lb' : '-', 'Weight'], [player.age ?? '-', 'Age'],
  ];
  return html`
  <section class="pcard lv-${player.level}${trim ? ' has-result' : ''}" style="--team:${team?.color || 'var(--sky-4)'}" aria-label="${player.name} player card">
    ${stageHtml(player.name, kitFor(player, teams).number)}
    <div class="pcard-body">
      <div class="ph-top"><div>
      <div class="ph-badges">${pixelLevel(player.level)} ${player.friend ? html`<span class="badge friend">Friend</span> <a class="chev-link" href="fans.html?player=${encodeURIComponent(player.id)}">Fan page</a>` : ''}${(player.traits?.list || []).filter((t) => t.worn).map((t) => html` <span class="badge trait tr-${t.label.toLowerCase()}" title="${t.does}">${t.label} ${t.name}</span>`)}</div>
      <h1>${player.name}</h1></div>
      ${ovr != null ? html`<span class="orb ${ovrTier(ovr)}" role="img" aria-label="Overall ${ovr}"><b>${ovr}</b><small>OVR</small></span>` : ''}</div>
      <p class="ph-team">${player.team ? teamLink(teams, player.team) : 'No team yet'}${trim && player.hometown ? html`<span class="ph-from">From ${player.hometown}</span>` : ''}</p>
      <ul class="ph-facts">${facts.map(([v, l]) => html`<li><b>${v}</b><span>${l}</span></li>`)}</ul>
      ${trim ? (bio ? html`<p class="ph-bio">${bio}</p>` : '') : bio || player.hometown ? html`<p class="ph-bio">${bio || ''} ${player.hometown ? html`<span class="muted">From ${player.hometown}.</span>` : ''}</p>` : ''}
      ${path.length ? journeyHtml(path, teams) : ''}
      ${trim ? html`<div class="ph-last" id="ph-last"></div>` : ''}
    </div>
    ${career ? html`<div class="pcard-back" role="group" aria-labelledby="pb-title"><p class="pb-title" id="pb-title">Career average</p><dl class="pb-list">${[['GP', career.gp], ['PTS', oneDecimal(career.pts)], ['REB', oneDecimal(career.reb)], ['AST', oneDecimal(career.ast)]].map(([k, v]) => html`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl></div>` : ''}
  </section>`;
}

function journeyHtml(path, teams) {
  return html`<ol class="journey" aria-label="Career path">${path.map((step) => html`
    <li class="lv-${step.level}"><b>${LEVELS[step.level]}</b><span>${teamLink(teams, step.team, teams[step.team]?.nickname || step.team)}</span><i class="num">${step.from}${step.to !== step.from ? '-' + String(step.to).slice(-2) : ''}</i></li>`)}</ol>`;
}

function headline(shown, before, mode) {
  const tiles = [METRICS[0], METRICS[1], METRICS[2], METRICS[3]];
  return html`<div class="headline">${tiles.map((m) => html`
    <div class="hl-tile"><span class="hl-label">${unitOf(m, mode)}</span><b class="hl-value">${fmt(m, mode)(shown[m.key])}</b>
      ${before ? delta(shown[m.key], before?.[m.key], m.pct ? { scale: 100, suffix: '%' } : { digits: mode === 'tot' ? 0 : 1 }) : ''}</div>`)}</div>`;
}

function statHead(seasons, teams, sel, mode, career, careerTot) {
  const row = sel === 'career' ? career : seasons[sel];
  const prev = sel === 'career' ? null : asMode(seasons[sel - 1], mode);
  const shown = sel === 'career' && mode === 'tot' ? careerTot : asMode(row, mode);
  const what = mode === 'tot' ? 'totals' : 'average';
  const cap = sel === 'career' ? html`Career ${what} <span class="dotsep"></span> ${seasons.length} seasons <span class="dotsep"></span> ${row.gp} games`
    : html`Season ${what} <span class="dotsep"></span> ${row.season} ${LEVELS[row.level]} <span class="dotsep"></span> ${row.gp} games`;
  return html`${statControls(seasons, teams, sel, mode)}<p class="kicker" id="headline-cap">${cap}</p>${headline(shown, prev, mode)}`;
}

function shootingHtml(row, career, title, mode, totals) {
  const shown = totals || asMode(row, mode);
  const items = [['Field goals', 'fg_pct', 'fgm', 'fga'], ['Threes', 'tp_pct', 'tpm', 'tpa'], ['Free throws', 'ft_pct', 'ftm', 'fta']];
  return html`<div class="panel-title"><h2 id="h-shoot">Shooting</h2><span class="muted">${title}</span></div>
    <ul class="splits">${items.map(([label, key, m, a]) => html`<li>
      <div class="split-top"><span>${label}</span><b>${row[a] ? pctText(row[key]) : '-'}</b></div>
      ${meter(row[key] || 0, { max: 1, compare: career?.[key], label, text: pctText(row[key]) })}
      <span class="split-sub">${num(shown[m], mode)} of ${num(shown[a], mode)}${mode === 'tot' ? '' : ' a game'}</span></li>`)}</ul>
    ${career ? html`<p class="split-legend"><span class="key-mark"></span>Career average</p>` : ''}`;
}

function contractHtml(player, latest) {
  const rows = (player.contract || []).filter((r) => r && r.salary);
  if (!rows.length) return '';
  const now = latest?.season;
  return html`<section class="panel" aria-labelledby="h-deal"><div class="panel-title"><h2 id="h-deal">Contract</h2><span class="muted">${rows.length} ${rows.length === 1 ? 'year' : 'years'} · ${money(rows.reduce((a, r) => a + (Number(r.salary) || 0), 0))}</span></div>
    <table class="data deal-tbl"><thead><tr><th scope="col">Season</th><th scope="col" class="num">Salary</th></tr></thead><tbody>${rows.map((r) => html`
      <tr class="${r.year === now ? 'now' : ''}"><td>${r.year}${r.year === now ? html` <span class="badge">Now</span>` : ''}</td><td class="num">${money(r.salary)}</td></tr>`)}</tbody></table></section>`;
}

function ratingsHtml(player, snaps) {
  if (player.ratings_kind === 'grades' || !player.ratings || !Object.keys(player.ratings).length) {
    const grades = Object.entries(player.grades?.current || {});
    return html`<div class="panel-title"><h2 id="h-rate">Ratings</h2></div>${grades.length
      ? html`<div class="grade-grid">${grades.map(([k, v]) => html`<div><span>${ratingLabel(k)}</span><b>${v}</b></div>`)}</div>`
      : html`<p class="muted">No scouting report yet.</p>`}`;
  }
  const now = player.ratings;
  const first = snaps.length > 1 ? snaps[0].ratings : null;
  const bySim = snaps.some((x) => x.day != null);
  const ovr = overall(now);
  const growth = first ? ovr - overall(first) : 0;
  const since = bySim && first ? html`<span class="delta ${growth > 0 ? 'up' : growth < 0 ? 'down' : 'flat'}">${growth ? (growth > 0 ? '+' : '') + growth : 'no change'} since day ${snaps[0].day ?? snaps[0].season}</span>` : '';
  const groupVal = (r, keys) => Math.round(keys.reduce((s, k) => s + (r[k] || 0), 0) / keys.length);
  const all = Object.entries({ ...player.ratings, ...player.tendencies });
  return html`<div class="panel-title"><h2 id="h-rate">Ratings</h2>
      <span class="ovr"><span class="orb ${ovrTier(ovr)}" aria-hidden="true"><b>${ovr}</b></span><span class="sr-only">${ovr}</span> OVR ${bySim ? since : first ? delta(ovr, overall(first), { digits: 0 }) : ''}</span></div>
    ${snaps.length > 1 ? html`<p class="chart-cap">${bySim ? 'Overall after each sim' : 'Overall by season'}</p><div class="lc-wrap small" id="ovr-chart"></div>` : ''}
    <ul class="groups">${GROUPS.map(([label, keys]) => {
      const v = groupVal(now, keys);
      const grow = first ? v - groupVal(first, keys) : 0;
      return html`<li><span>${label}</span>${meter(v, { label, text: String(v) })}<b>${v}</b><em class="${grow > 0 ? 'up' : grow < 0 ? 'down' : ''}">${grow ? (grow > 0 ? '+' : '') + grow : ''}</em></li>`;
    })}</ul>
    <details class="more"><summary>All ratings</summary>
      <ul class="rating-list">${all.map(([k, v]) => html`<li><span>${ratingLabel(k)}</span>${sparkline(snaps.map((s) => s.ratings[k]).filter((x) => x != null))}<b>${v}</b></li>`)}</ul>
    </details>`;
}

// Wide screens show the last game in the empty right side of the player card. The panel below keeps the games before it.
function liftLast(root) {
  const slot = root.querySelector('#ph-last');
  const panel = root.querySelector('.recent');
  const strip = panel?.querySelector(':scope > .lg-strip');
  if (!slot || !strip) return;
  const when = panel.querySelector(':scope > .panel-title .muted')?.textContent || '';
  mount(slot, html`<p class="ph-last-cap">Last game${when ? html` <span>${when}</span>` : ''}</p>`);
  slot.append(strip.cloneNode(true));
  const note = panel.querySelector(':scope > .lg-note');
  if (note) slot.append(note.cloneNode(true));
  panel.classList.add('is-lifted');
}

// The peek's face stays on screen until the drawn sprite has faded in underneath it.
function reveal(stage) {
  const face = stage.querySelector('.peek-face:not(.out)');
  if (!face) return stage.classList.add('ready');
  const was = stage.classList.contains('ready');
  stage.classList.add('ready');
  setTimeout(() => { face.classList.add('out'); setTimeout(() => face.remove(), 320); }, was ? 0 : 420);
}

function wireSprite(stage, sprite) {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let timer = 0;
  sprite.addEventListener('click', () => {
    stage.classList.remove('play');
    void stage.offsetWidth;
    stage.classList.add('play');
    clearTimeout(timer);
    timer = setTimeout(() => stage.classList.remove('play'), 2600);
  });
  if (reduce || !matchMedia('(hover: hover)').matches) return;
  stage.addEventListener('pointermove', (e) => {
    const r = stage.getBoundingClientRect();
    stage.style.setProperty('--rx', (((e.clientY - r.top) / r.height - 0.5) * -6).toFixed(2) + 'deg');
    stage.style.setProperty('--ry', (((e.clientX - r.left) / r.width - 0.5) * 8).toFixed(2) + 'deg');
  });
  stage.addEventListener('pointerleave', () => { stage.style.removeProperty('--rx'); stage.style.removeProperty('--ry'); });
}

runPage(app, async () => {
  const id = param('id');
  const peek = id ? takePeek(id) : null;
  if (peek) {
    const painted = app.dataset.pre ? app.querySelector('.peek-face') : null;
    mount(app, peekHtml(peek));
    const peekStage = document.getElementById('stage');
    const face = peek.face || cachedFace(id);
    if (painted) peekStage.append(painted);
    else if (face) peekStage.insertAdjacentHTML('beforeend', '<img class="peek-face" alt="" width="34" height="34">');
    if (!painted) peekStage.querySelector('.peek-face')?.setAttribute('src', face);
    if (peek.avatar) mountSprite(document.getElementById('avatar'), peek.avatar, { size: 0, crop: 'full', name: peek.name, seed: id, extra: peek.kit || {} })
      .then((drawn) => { if (drawn && peekStage.isConnected) reveal(peekStage); });
    liftLast(app);
  }
  const homeFile = getJson('home.json').catch(() => null);
  await Promise.all([heavy, hasUniverse().then((ok) => { if (!ok) throw new NoDataError(); })]);
  const player = id ? await getJson('players/' + id + '.json').catch((error) => { if (error?.status === 404) return null; throw error; }) : null;
  if (!player) {
    mount(app, html`<div class="panel empty">No player card here yet. Your player is safe: new players show up after the next sim. <a href="players.html">Browse players</a></div>`);
    return;
  }
  const [{ universe, teams }, homeData] = await Promise.all([loadUniverse(), homeFile]);
  const home = homeData?.season === universe.season ? homeData : null;
  const ownGames = hasGames(player);
  const dayEntry = ownGames ? null : homeEntry(player, home);
  const trim = ownGames || Boolean(dayEntry);
  const team = teams[player.team];
  document.title = player.name + ' - Cheezeyverse';
  const seasons = [...(player.seasons || [])].sort((a, b) => a.season - b.season || (a.level > b.level ? 1 : -1));
  const latest = seasons[seasons.length - 1];
  const prev = seasons[seasons.length - 2];
  const career = careerRow(seasons);
  const snaps = ratingSnapshots(player, seasons);
  const awardSeasons = new Set((player.awards || []).map((a) => a.season));

  const careerTot = seasons.length ? careerTotals(seasons) : null;
  const state = { sel: seasons.length - 1, mode: 'pg' };
  const rowAt = (sel) => (sel === 'career' ? career : seasons[sel]);

  const carried = app.querySelector('.is-peek #stage');
  mount(app, html`
    <a class="back-link" href="players.html">All players</a>
    ${hero(player, team, teams, latest, seasons.length > 1 ? career : null, trim)}
    <div id="recent">${dayEntry ? lineOnlyPanel(dayEntry.line, home.day) : ''}</div>
    ${trim && (player.path || []).length > 1 ? html`<section class="panel path-panel" aria-labelledby="h-path"><div class="panel-title"><h2 id="h-path">Career path</h2></div>${journeyHtml(player.path, teams)}</section>` : ''}
    ${latest ? html`<section class="stat-head" id="stat-head" aria-label="Season stats"></section>` : html`<div class="panel empty">No games yet. Stats show up after the first sim.</div>`}
    ${latest ? deepShell(player) : ''}
    ${seasons.length > 1 ? html`<section class="panel arc" aria-labelledby="h-arc">
      <div class="panel-title"><h2 id="h-arc">Career arc</h2><div class="seg" role="radiogroup" aria-label="Stat to chart" id="metric">${METRICS.map((m, i) => html`
        <button type="button" role="radio" aria-checked="${i === 0}" data-m="${m.key}" title="${m.long}">${m.short}</button>`)}</div></div>
      <div class="readout" id="readout" aria-live="polite"></div>
      <div class="lc-wrap" id="arc-chart"></div>
      <p class="chart-hint">Tap a season to pick it. Stars mark seasons with awards.</p>
    </section>` : ''}
    ${latest ? html`<section class="panel bests-panel" aria-labelledby="h-best" id="bests"></section>` : ''}
    <div class="grid two pair">
      <div class="stack">
        ${latest ? html`<section class="panel" aria-labelledby="h-shoot" id="shooting"></section>` : ''}
        ${player.awards?.length ? html`<section class="panel" aria-labelledby="h-awards"><div class="panel-title"><h2 id="h-awards">Trophy case</h2><span class="muted">${player.awards.length} total</span></div>${trophyCase(player.awards)}</section>` : ''}
        ${contractHtml(player, latest)}
      </div>
      <section class="panel" aria-labelledby="h-rate">${ratingsHtml(player, snaps)}</section>
    </div>
    ${seasons.length ? html`<details class="panel flush disclose" id="all-seasons"><summary><span><b>All seasons</b><span class="muted" id="all-note"></span></span></summary><div id="stats"></div></details>` : ''}`);

  const recentHost = document.getElementById('recent');
  if (ownGames) {
    recentPanel(recentHost, player, teams, player.game_log?.season === universe.season ? universe.day : null);
    liftLast(app);
  } else if (dayEntry) {
    liftLast(app);
    dayFallback(player, home, getJson).then((log) => {
      if (log && recentHost.isConnected) { recentPanel(recentHost, { ...player, game_log: log }, teams, null); liftLast(app); }
    });
  }
  let stage = document.getElementById('stage');
  if (carried) {
    // Keep the peek's court and face mounted so the same portrait is not animated in twice.
    const corner = stage.querySelector('.pcard-corner');
    carried.querySelector('.pcard-corner')?.remove();
    if (corner) carried.prepend(corner);
    stage.replaceWith(carried);
    stage = carried;
  }
  const drawn = Boolean(carried?.querySelector('#avatar canvas'));
  mountSprite(document.getElementById('avatar'), player.avatar, { size: 0, crop: 'full', name: player.name, seed: player.id, extra: { height_in: player.height, ...kitFor(player, teams) }, blink: true, fade: !drawn })
    .then((canvas) => { if (canvas && stage.isConnected) reveal(stage); });
  wireSprite(stage, document.getElementById('sprite'));
  if (!carried) requestAnimationFrame(() => stage.classList.add('ready'));

  const head = document.getElementById('stat-head');
  const shooting = document.getElementById('shooting');
  const bests = document.getElementById('bests');
  const details = document.getElementById('all-seasons');
  let drawChart = () => {};
  let tableBuilt = false;
  const deep = latest ? wireDeep(app, player, seasons, teams) : null;

  const buildTable = () => {
    tableBuilt = true;
    const tot = state.mode === 'tot';
    createTable(document.getElementById('stats'), {
      caption: player.name + ' season stats', rows: [...seasons].reverse().map((r) => asMode(r, state.mode)), sortKey: 'season', columns: statColumns(teams, state.mode),
      rowClass: (r) => (r.level ? 'lv-' + r.level : ''), footRow: tot ? careerTot : career,
    });
  };

  const paint = () => {
    if (!head) return;
    const row = rowAt(state.sel);
    mount(head, statHead(seasons, teams, state.sel, state.mode, career, careerTot));
    mount(bests, bestsHtml(seasons, state.sel, state.mode, teams));
    if (shooting) {
      shooting.className = 'panel' + (row.level ? ' lv-' + row.level : '');
      const label = state.sel === 'career' ? 'Career' : seasonLabel(row, teams);
      mount(shooting, shootingHtml(row, seasons.length > 1 && state.sel !== 'career' ? career : null, label, state.mode, state.sel === 'career' && state.mode === 'tot' ? careerTot : null));
    }
    const note = document.getElementById('all-note');
    if (note) note.textContent = seasons.length + (seasons.length === 1 ? ' season' : ' seasons') + (state.mode === 'tot' ? ', totals' : ', per game') + ', with career line';
    if (tableBuilt) buildTable();
    deep?.update(state.sel);
  };

  if (head) {
    head.addEventListener('change', (e) => {
      if (e.target.id !== 'season-pick') return;
      state.sel = e.target.value === 'career' ? 'career' : Number(e.target.value);
      paint();
      drawChart();
      head.querySelector('#season-pick').focus();
    });
    head.addEventListener('click', (e) => {
      const b = e.target.closest('[data-mode]');
      if (!b || b.dataset.mode === state.mode) return;
      state.mode = b.dataset.mode;
      paint();
      drawChart();
      head.querySelector('[data-mode="' + state.mode + '"]').focus();
    });
  }

  if (seasons.length > 1) {
    const readout = document.getElementById('readout');
    const chartBox = document.getElementById('arc-chart');
    let metric = METRICS[0];
    let charted = false;
    drawChart = () => {
      const rows = seasons.map((s) => asMode(s, state.mode));
      lineChart(chartBox, {
        points: rows.map((s) => ({ label: short(s.season), value: s[metric.key] || 0, level: s.level, mark: awardSeasons.has(s.season) })),
        format: fmt(metric, state.mode), selected: state.sel === 'career' ? seasons.length - 1 : state.sel, floorZero: !metric.pct, label: longOf(metric, state.mode) + ' by season', animate: !charted,
        onSelect: (i) => {
          const row = rows[i];
          const before = rows[i - 1];
          mount(readout, html`<b class="ro-val">${fmt(metric, state.mode)(row[metric.key])}</b><span class="ro-unit">${unitOf(metric, state.mode)}</span>
            ${delta(row[metric.key], before?.[metric.key], metric.pct ? { scale: 100, suffix: '%' } : { digits: state.mode === 'tot' ? 0 : 1 })}
            <span class="ro-ctx">${row.season} ${levelBadge(row.level)} ${row.team ? teamLink(teams, row.team, teams[row.team]?.nickname || row.team) : ''}</span>`);
          if (state.sel !== i && !(state.sel === 'career' && i === seasons.length - 1)) {
            state.sel = i;
            paint();
          }
        },
      });
      charted = true;
    };
    const seg = document.getElementById('metric');
    seg.onclick = (e) => {
      const b = e.target.closest('[data-m]');
      if (!b) return;
      metric = METRICS.find((m) => m.key === b.dataset.m);
      seg.querySelectorAll('[data-m]').forEach((x) => x.setAttribute('aria-checked', x === b));
      drawChart();
    };
  }
  paint();
  const arcBox = document.getElementById('arc-chart');
  if (arcBox) whenNear(arcBox, () => drawChart(), '200px');

  const ovrBox = document.getElementById('ovr-chart');
  if (ovrBox) {
    whenNear(ovrBox, () => lineChart(ovrBox, {
      points: snaps.map((s) => ({ label: s.label, value: overall(s.ratings), level: s.level })),
      format: (v) => String(Math.round(v)), height: 130, floorZero: false, label: snaps.some((x) => x.day != null) ? 'Overall rating after each sim' : 'Overall rating by season',
    }), '200px');
  }

  details?.addEventListener('toggle', () => {
    if (details.open && !tableBuilt) buildTable();
  });
}, { empty: 'Player cards fill in after the first sim.' });
