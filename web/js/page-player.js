import { getJson, loadUniverse, param } from './lib/data.js';
import { html, mount, raw, runPage } from './lib/dom.js';
import { initShell } from './lib/shell.js';
import { createTable } from './lib/table.js';
import { height, levelBadge, oneDecimal, pct, pixelLevel, ratingLabel, teamName, LEVELS } from './lib/format.js';
import { mountSprite } from './lib/avatar-slot.js';
import { lineChart } from './charts/line.js';
import { delta, meter, sparkline } from './charts/mini.js';

const app = document.getElementById('app');
initShell('players.html');

const METRICS = [
  { key: 'pts', short: 'PTS', long: 'Points per game', unit: 'PPG' },
  { key: 'reb', short: 'REB', long: 'Rebounds per game', unit: 'RPG' },
  { key: 'ast', short: 'AST', long: 'Assists per game', unit: 'APG' },
  { key: 'fg_pct', short: 'FG%', long: 'Field goal percentage', unit: 'FG%', pct: true },
  { key: 'tp_pct', short: '3P%', long: 'Three-point percentage', unit: '3P%', pct: true },
  { key: 'mpg', short: 'MIN', long: 'Minutes per game', unit: 'MPG' },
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
const fmt = (m) => (v, axis) => (m.pct ? (axis ? Math.round(v * 100) + '%' : pctText(v)) : axis ? Math.round(v) : oneDecimal(v));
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

function statColumns(teams) {
  const d = (key, label, extra = false) => ({ key, label, extra, render: (r) => oneDecimal(r[key]) });
  const p = (key, label, extra = false) => ({ key, label, extra, render: (r) => pct(r[key]) });
  return [
    { key: 'season', label: 'Season', strong: true, render: (r) => (r.level ? html`${r.season} ${levelBadge(r.level)}` : r.season) },
    { key: 'team', label: 'Team', left: true, render: (r) => (r.team ? teams[r.team]?.abbrev || r.team : '') },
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
  const list = (player.rating_history || []).filter((h) => h.ratings && Object.keys(h.ratings).length)
    .map((h) => ({ season: h.season, level: h.level || levelOf(h.season), ratings: h.ratings }));
  const last = list[list.length - 1];
  const nowSeason = seasons.length ? seasons[seasons.length - 1].season : null;
  if (player.ratings && Object.keys(player.ratings).length && (!last || last.season < nowSeason)) {
    list.push({ season: nowSeason || 'Now', level: player.level, ratings: player.ratings });
  }
  return list;
}

function hero(player, team, teams, latest, career) {
  const facts = [
    [player.pos, 'Pos'], [height(player.height), 'Height'], [player.weight ? player.weight + ' lb' : '-', 'Weight'], [player.age ?? '-', 'Age'],
  ];
  return html`
  <section class="pcard lv-${player.level}" style="--team:${team?.color || 'var(--sky-4)'}" aria-label="${player.name} player card">
    <div class="pcard-stage" id="stage">
      <span class="pcard-corner">${(LEVELS[player.level] || '').toUpperCase()}${player.number != null ? html` <b>#${player.number}</b>` : ''}</span>
      <div class="court" aria-hidden="true"></div>
      <button type="button" class="sprite" id="sprite" aria-label="Make ${player.name} dribble">
        <span class="sprite-body" id="avatar"></span>
        <span class="ball">${raw(BALL)}</span><span class="ball-shadow"></span>
      </button>
    </div>
    <div class="pcard-body">
      <div class="ph-badges">${pixelLevel(player.level)} ${player.friend ? html`<span class="badge friend">Friend</span>` : ''}</div>
      <h1>${player.name}</h1>
      <p class="ph-team">${teamName(teams, player.team)}</p>
      <ul class="ph-facts">${facts.map(([v, l]) => html`<li><b>${v}</b><span>${l}</span></li>`)}</ul>
      ${player.bio || player.hometown ? html`<p class="ph-bio">${player.bio || ''} ${player.hometown ? html`<span class="muted">From ${player.hometown}.</span>` : ''}</p>` : ''}
      ${player.path?.length ? html`<ol class="journey" aria-label="Career path">${player.path.map((step) => html`
        <li class="lv-${step.level}"><b>${LEVELS[step.level]}</b><span>${teams[step.team]?.nickname || step.team}</span><i class="num">${step.from}${step.to !== step.from ? '-' + String(step.to).slice(-2) : ''}</i></li>`)}</ol>` : ''}
    </div>
    ${career ? html`<dl class="pcard-back" aria-label="Career averages"><dt class="pb-title">Career</dt>${[['GP', career.gp], ['PTS', oneDecimal(career.pts)], ['REB', oneDecimal(career.reb)], ['AST', oneDecimal(career.ast)]].map(([k, v]) => html`<div><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>` : ''}
  </section>
  ${latest ? html`<p class="kicker" id="headline-cap">${latest.season} season <span class="dotsep"></span> ${LEVELS[latest.level]} <span class="dotsep"></span> ${latest.gp} games</p>` : ''}`;
}

function headline(latest, prev) {
  const tiles = [METRICS[0], METRICS[1], METRICS[2], METRICS[3]];
  return html`<div class="headline">${tiles.map((m) => html`
    <div class="hl-tile"><span class="hl-label">${m.unit}</span><b class="hl-value">${fmt(m)(latest[m.key])}</b>
      ${delta(latest[m.key], prev?.[m.key], m.pct ? { scale: 100, suffix: '%' } : {})}</div>`)}</div>`;
}

function shootingHtml(row, career, title) {
  const items = [['Field goals', 'fg_pct', 'fgm', 'fga'], ['Threes', 'tp_pct', 'tpm', 'tpa'], ['Free throws', 'ft_pct', 'ftm', 'fta']];
  return html`<div class="panel-title"><h2 id="h-shoot">Shooting</h2><span class="muted">${title}</span></div>
    <ul class="splits">${items.map(([label, key, m, a]) => html`<li>
      <div class="split-top"><span>${label}</span><b>${pctText(row[key])}</b></div>
      ${meter(row[key] || 0, { max: 1, compare: career?.[key], label, text: pctText(row[key]) })}
      <span class="split-sub">${oneDecimal(row[m])} of ${oneDecimal(row[a])} a game</span></li>`)}</ul>
    ${career ? html`<p class="split-legend"><span class="key-mark"></span>Career average</p>` : ''}`;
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
  const ovr = overall(now);
  const groupVal = (r, keys) => Math.round(keys.reduce((s, k) => s + (r[k] || 0), 0) / keys.length);
  const all = Object.entries({ ...player.ratings, ...player.tendencies });
  return html`<div class="panel-title"><h2 id="h-rate">Ratings</h2>
      <span class="ovr"><b>${ovr}</b> OVR ${first ? delta(ovr, overall(first), { digits: 0 }) : ''}</span></div>
    ${snaps.length > 1 ? html`<p class="chart-cap">Overall by season</p><div class="lc-wrap small" id="ovr-chart"></div>` : ''}
    <ul class="groups">${GROUPS.map(([label, keys]) => {
      const v = groupVal(now, keys);
      const grow = first ? v - groupVal(first, keys) : 0;
      return html`<li><span>${label}</span>${meter(v, { label, text: String(v) })}<b>${v}</b><em class="${grow > 0 ? 'up' : grow < 0 ? 'down' : ''}">${grow ? (grow > 0 ? '+' : '') + grow : ''}</em></li>`;
    })}</ul>
    <details class="more"><summary>All ratings</summary>
      <ul class="rating-list">${all.map(([k, v]) => html`<li><span>${ratingLabel(k)}</span>${sparkline(snaps.map((s) => s.ratings[k]).filter((x) => x != null))}<b>${v}</b></li>`)}</ul>
    </details>`;
}

function trophies(player) {
  if (!player.awards?.length) return html`<p class="muted">No hardware yet. Give it time.</p>`;
  const bySeason = {};
  for (const a of player.awards) (bySeason[a.season] ||= []).push(a.name);
  return html`<ol class="shelf">${Object.entries(bySeason).sort((a, b) => b[0] - a[0]).map(([season, names]) => {
    const counts = {};
    for (const n of names) counts[n] = (counts[n] || 0) + 1;
    return html`<li><span class="num">${season}</span><div>${Object.entries(counts).map(([n, c]) => html`<span class="trophy">${n}${c > 1 ? html` <b>x${c}</b>` : ''}</span>`)}</div></li>`;
  })}</ol>`;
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
  const player = id ? await getJson('players/' + id + '.json').catch(() => null) : null;
  if (!player) {
    mount(app, html`<div class="panel empty">No player found. <a href="players.html">Browse players</a></div>`);
    return;
  }
  const { teams } = await loadUniverse();
  const team = teams[player.team];
  document.title = player.name + ' - Cheezeyverse';
  const seasons = [...(player.seasons || [])].sort((a, b) => a.season - b.season || (a.level > b.level ? 1 : -1));
  const latest = seasons[seasons.length - 1];
  const prev = seasons[seasons.length - 2];
  const career = careerRow(seasons);
  const snaps = ratingSnapshots(player, seasons);
  const awardSeasons = new Set((player.awards || []).map((a) => a.season));

  mount(app, html`
    <a class="back-link" href="players.html">All players</a>
    ${hero(player, team, teams, latest, career)}
    ${latest ? headline(latest, prev) : html`<div class="panel empty">No games yet. Stats show up after the first sim.</div>`}
    ${seasons.length > 1 ? html`<section class="panel arc" aria-labelledby="h-arc">
      <div class="panel-title"><h2 id="h-arc">Career arc</h2><div class="seg" role="radiogroup" aria-label="Stat to chart" id="metric">${METRICS.map((m, i) => html`
        <button type="button" role="radio" aria-checked="${i === 0}" data-m="${m.key}" title="${m.long}">${m.short}</button>`)}</div></div>
      <div class="readout" id="readout" aria-live="polite"></div>
      <div class="lc-wrap" id="arc-chart"></div>
      <p class="chart-hint">Tap a season to see it below. Stars mark seasons with awards.</p>
    </section>` : latest ? html`<section class="panel arc-soon"><b>Career arc</b><span>One season so far. The chart fills in once there is a second season to compare.</span></section>` : ''}
    <div class="grid two pair">
      <div class="stack">
        ${latest ? html`<section class="panel" aria-labelledby="h-shoot" id="shooting"></section>` : ''}
        <section class="panel" aria-labelledby="h-awards"><div class="panel-title"><h2 id="h-awards">Trophy shelf</h2><span class="muted">${(player.awards || []).length} total</span></div>${trophies(player)}</section>
      </div>
      <section class="panel" aria-labelledby="h-rate">${ratingsHtml(player, snaps)}</section>
    </div>
    ${seasons.length ? html`<details class="panel flush disclose" id="all-seasons"><summary><span><b>All seasons</b><span class="muted">${seasons.length} ${seasons.length === 1 ? 'season' : 'seasons'}, per game, with career totals</span></span></summary><div id="stats"></div></details>` : ''}`);

  const stage = document.getElementById('stage');
  mountSprite(document.getElementById('avatar'), player.avatar, { size: 0, crop: 'full', name: player.name, seed: player.id, extra: { height_in: player.height, ...(player.number != null ? { number: player.number } : {}) }, blink: true });
  wireSprite(stage, document.getElementById('sprite'));
  requestAnimationFrame(() => stage.classList.add('ready'));

  const shooting = document.getElementById('shooting');
  const showSeason = (row) => {
    if (!shooting || !row) return;
    const label = row === latest && seasons.length === 1 ? row.season + ' season' : row.season + ' ' + LEVELS[row.level];
    shooting.className = 'panel lv-' + row.level;
    mount(shooting, shootingHtml(row, seasons.length > 1 ? career : null, label));
  };
  showSeason(latest);

  if (seasons.length > 1) {
    const readout = document.getElementById('readout');
    const chartBox = document.getElementById('arc-chart');
    let metric = METRICS[0];
    let selected = seasons.length - 1;
    const draw = () => lineChart(chartBox, {
      points: seasons.map((s) => ({ label: short(s.season), value: s[metric.key] || 0, level: s.level, mark: awardSeasons.has(s.season) })),
      format: fmt(metric), selected, floorZero: !metric.pct, label: metric.long + ' by season',
      onSelect: (i) => {
        selected = i;
        const row = seasons[i];
        const before = seasons[i - 1];
        mount(readout, html`<b class="ro-val">${fmt(metric)(row[metric.key])}</b><span class="ro-unit">${metric.unit}</span>
          ${delta(row[metric.key], before?.[metric.key], metric.pct ? { scale: 100, suffix: '%' } : {})}
          <span class="ro-ctx">${row.season} ${levelBadge(row.level)} ${teams[row.team]?.nickname || row.team || ''}</span>`);
        showSeason(row);
      },
    });
    draw();
    const seg = document.getElementById('metric');
    seg.onclick = (e) => {
      const b = e.target.closest('[data-m]');
      if (!b) return;
      metric = METRICS.find((m) => m.key === b.dataset.m);
      seg.querySelectorAll('[data-m]').forEach((x) => x.setAttribute('aria-checked', x === b));
      draw();
    };
  }

  const ovrBox = document.getElementById('ovr-chart');
  if (ovrBox) {
    lineChart(ovrBox, {
      points: snaps.map((s) => ({ label: short(s.season), value: overall(s.ratings), level: s.level })),
      format: (v) => String(Math.round(v)), height: 130, floorZero: false, label: 'Overall rating by season',
    });
  }

  const details = document.getElementById('all-seasons');
  if (details) {
    let built = false;
    details.addEventListener('toggle', () => {
      if (!details.open || built) return;
      built = true;
      createTable(document.getElementById('stats'), {
        caption: player.name + ' season stats', rows: [...seasons].reverse(), sortKey: 'season', columns: statColumns(teams),
        rowClass: (r) => (r.level ? 'lv-' + r.level : ''), footRow: careerRow(seasons),
      });
    });
  }
});
