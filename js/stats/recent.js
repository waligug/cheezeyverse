import { html, mount, whenNear } from '../lib/dom.js?v=f1078e2427';
import { LEVELS, oneDecimal } from '../lib/format.js?v=017155518b';
import { gameChart } from '../charts/games.js?v=64060042d8';
import { GMSC_HINT, decode, gameScore, rolling } from './calc.js?v=0a6a3202cb';

const MONTH = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const SHOWN = 3;
const CHART_STATS = [
  { key: 'pts', label: 'PTS', long: 'Points' }, { key: 'reb', label: 'REB', long: 'Rebounds' },
  { key: 'ast', label: 'AST', long: 'Assists' }, { key: 'gmsc', label: 'GmSc', long: 'Game score' },
];
const HIGH_LABEL = { pts: 'points', reb: 'rebounds', ast: 'assists', stl: 'steals', blk: 'blocks', tpm: 'threes' };

export const shortDate = (g) => (g.date ? MONTH[Number(g.date.slice(5, 7)) - 1] + ' ' + Number(g.date.slice(8, 10)) : 'Day ' + g.day);
const won = (g) => g.tm > g.op;
const where = (g) => (g.home ? 'vs' : 'at');
const boxHref = (league, g) => 'leagues.html?league=' + league + '&game=' + encodeURIComponent(g.g);

export function lastGameText(g) {
  return (won(g) ? 'W ' : 'L ') + g.tm + '-' + g.op + ' ' + where(g) + ' ' + g.opp + ', ' + g.min + ' min, ' + g.pts + ' pts, ' + g.reb + ' reb, ' + g.ast + ' ast';
}

function isHigh(player, g, key) {
  const h = player.game_highs?.[key];
  return Boolean(h && h.g === g.g && h.v === g[key]);
}

function stat(v, label, hi) {
  return html`<span class="gl-n${hi ? ' hi' : ''}"><b>${v ?? '-'}</b><small>${label}</small></span>`;
}

function strip(player, g, league, teams, day) {
  const team = teams[g.opp];
  const missed = day && g.day < day;
  return html`<a class="lg-strip ${won(g) ? 'w' : 'l'}" data-box-g="${g.g}" data-href="${boxHref(league, g)}">
      <span class="lg-top"><span class="lg-res">${won(g) ? 'W' : 'L'} <b>${g.tm}-${g.op}</b></span>
        <span class="lg-opp">${where(g)} ${team ? team.city + ' ' + team.nickname : g.opp}</span></span>
      <span class="lg-line">
        ${stat(g.min, 'MIN')}${stat(g.pts, 'PTS', isHigh(player, g, 'pts'))}${stat(g.reb, 'REB', isHigh(player, g, 'reb'))}${stat(g.ast, 'AST', isHigh(player, g, 'ast'))}</span>
      <span class="lg-go is-wait">Box score</span></a>
    ${missed ? html`<p class="lg-note" data-missed="${day}" hidden>Did not play in the last sim (day ${day}).</p>` : ''}`;
}

function rowHtml(player, g, league, teams, hidden) {
  const extra = [['Game score', oneDecimal(gameScore(g))], ['Steals', g.stl], ['Blocks', g.blk], ['Turnovers', g.tov], ['Fouls', g.pf],
    ['FG', g.fgm + '-' + g.fga], ['3P', g.tpm + '-' + g.tpa], ['FT', g.ftm + '-' + g.fta]];
  return html`<li ${hidden ? 'hidden' : ''}><details class="gl-row" data-g="${g.g}">
    <summary><span class="gl-g"><b>${where(g)} ${g.opp}</b><small>${shortDate(g)}${g.ph === 'p' ? ', playoffs' : ''}</small></span>
      <span class="gl-res ${won(g) ? 'w' : 'l'}">${won(g) ? 'W' : 'L'} ${g.tm}-${g.op}</span>
      <span class="gl-nums">${stat(g.min, 'MIN')}${stat(g.pts, 'PTS', isHigh(player, g, 'pts'))}${stat(g.reb, 'REB', isHigh(player, g, 'reb'))}${stat(g.ast, 'AST', isHigh(player, g, 'ast'))}</span>
      <span class="gl-x" aria-hidden="true">GmSc ${oneDecimal(gameScore(g))}<span class="dotsep"></span>FG ${g.fgm}-${g.fga}<span class="dotsep"></span>3P ${g.tpm}-${g.tpa}<span class="dotsep"></span>${g.stl} STL, ${g.blk} BLK</span></summary>
    <div class="gl-more"><dl>${extra.map(([k, v]) => html`<div><dt>${k}</dt><dd>${v ?? '-'}</dd></div>`)}</dl>
      <a href="${boxHref(league, g)}" data-box-g="${g.g}" hidden>Box score</a></div></details></li>`;
}

function shortHtml(list, teams) {
  if (!list.length) return '';
  const [last, ...rest] = list;
  const name = (abbr) => (teams[abbr] ? teams[abbr].city + ' ' + teams[abbr].nickname : abbr);
  return html`<section class="panel recent" aria-labelledby="h-recent">
    <div class="panel-title"><h2 id="h-recent">Last game</h2>${last.day ? html`<span class="muted">Day ${last.day}</span>` : ''}</div>
    <div class="lg-strip ${last.result === 'W' ? 'w' : 'l'}"><span class="lg-top"><span class="lg-res">${last.result}</span><span class="lg-opp">${last.opp ? 'vs ' + name(last.opp) : ''}</span></span><span class="lg-text">${last.line}</span></div>
    ${rest.length ? html`<h3 class="adv-sub gl-head">Games before that</h3><ul class="gl-short">${rest.map((g) => html`<li><b class="gl-res ${g.result === 'W' ? 'w' : 'l'}">${g.result}</b> ${g.opp ? 'vs ' + g.opp : ''}${g.day ? html` <small>day ${g.day}</small>` : ''}<span>${g.line}</span></li>`)}</ul>` : ''}
  </section>`;
}

export function recentHtml(player, teams, day) {
  const games = decode(player.game_log);
  if (!games.length) return shortHtml(player.recent_games || [], teams);
  const league = player.game_log.level;
  const last = games[games.length - 1];
  const before = games.slice(0, -1).reverse();
  const role = player.depth?.role_name;
  const highs = Object.entries(player.game_highs || {}).filter(([, h]) => h.season === player.game_log.season && h.level === player.game_log.level);
  return html`<section class="panel recent lv-${league}" aria-labelledby="h-recent">
    <div class="panel-title"><h2 id="h-recent"><span class="rc-last">Last game</span><span class="rc-more">Recent games</span></h2><span class="muted">${last.date ? shortDate(last) + ', day ' : 'Day '}${last.day}${last.ph === 'p' ? ', playoffs' : ''}</span></div>
    ${strip(player, last, league, teams, day)}
    ${role ? html`<p class="lg-role"><b>${role}</b>${player.depth.spot ? ', ' + player.depth.spot.charAt(0).toLowerCase() + player.depth.spot.slice(1) : ''}. Plays ${oneDecimal(player.depth.mpg)} minutes a game this season.</p>` : ''}
    ${before.length ? html`<h3 class="adv-sub gl-head">Games before that</h3>
      <ol class="gl-list" id="gl-list">${before.map((g, i) => rowHtml(player, g, league, teams, i >= SHOWN))}</ol>
      ${before.length > SHOWN ? html`<button type="button" class="btn ghost small gl-all" id="gl-all" aria-expanded="false" aria-controls="gl-list">Show all ${games.length} games</button>` : ''}` : ''}
    ${games.length > 1 ? html`<div class="gl-chart-head"><h3 class="adv-sub">Every game, ${player.game_log.season} ${LEVELS[league]}</h3>
      <div class="seg" role="radiogroup" aria-label="Stat to chart" id="log-stat">${CHART_STATS.map((s, i) => html`
        <button type="button" role="radio" aria-checked="${i === 0}" data-k="${s.key}" title="${s.long}">${s.label}</button>`)}</div></div>
      <p class="gl-hint" id="log-hint" hidden>${GMSC_HINT}</p>
      <div class="gc-wrap" id="log-chart"></div>
      <ul class="gc-legend"><li><i class="w"></i>Win</li><li><i class="l"></i>Loss</li><li><i class="hi"></i>Career high</li><li><i class="avg"></i>5 game average</li></ul>` : ''}
    ${highs.length ? html`<p class="log-highs"><b>Career highs this season:</b> ${highs.map(([k, h]) => html`<span class="hi-chip">${h.v} ${HIGH_LABEL[k]}</span>`)}</p>` : ''}
  </section>`;
}

export function wireRecent(root, player) {
  const games = decode(player.game_log);
  const more = root.querySelector('#gl-all');
  if (more) {
    more.onclick = () => {
      const open = more.getAttribute('aria-expanded') !== 'true';
      const rows = [...root.querySelectorAll('#gl-list > li')];
      rows.forEach((li, i) => { li.hidden = !open && i >= SHOWN; });
      more.setAttribute('aria-expanded', String(open));
      more.textContent = open ? 'Show fewer games' : 'Show all ' + games.length + ' games';
      if (open) rows[SHOWN]?.querySelector('summary')?.focus();
    };
  }
  jumpToGame(root);
  const box = root.querySelector('#log-chart');
  if (!box) return;
  const labeled = games.map((g) => ({ ...g, short: shortDate(g), label: shortDate(g) + ' ' + where(g) + ' ' + g.opp }));
  let pick = CHART_STATS[0];
  const draw = () => {
    const value = pick.key === 'gmsc' ? gameScore : (g) => g[pick.key] || 0;
    gameChart(box, {
      games: labeled, value, avg: rolling(labeled.map(value)), label: pick.long + ' by game, with 5 game average', name: pick.label,
      format: pick.key === 'gmsc' ? (v) => v.toFixed(0) : (v) => String(Math.round(v)),
      high: (g) => pick.key !== 'gmsc' && isHigh(player, g, pick.key),
    });
  };
  whenNear(box, draw, '200px', false);
  const seg = root.querySelector('#log-stat');
  const hint = root.querySelector('#log-hint');
  seg.onclick = (e) => {
    const b = e.target.closest('[data-k]');
    if (!b) return;
    pick = CHART_STATS.find((s) => s.key === b.dataset.k);
    seg.querySelectorAll('[data-k]').forEach((x) => x.setAttribute('aria-checked', String(x === b)));
    hint.hidden = pick.key !== 'gmsc';
    draw();
  };
}

const LOG_COLS = ['g', 'day', 'date', 'ph', 'opp', 'home', 'tm', 'op', 'min', 'pts', 'reb', 'oreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta'];

export const hasGames = (player) => decode(player?.game_log).length > 0 || (player?.recent_games?.length || 0) > 0;

export function homeEntry(player, home) {
  return (home?.friends || []).find((e) => e.player_id === player.id && e.window === 'last_game' && !e.dnp) || null;
}

// A one-game log from the same day and game that Home and the Players list show, for a page without its own log.
export function dayLog(player, home, schedule, box) {
  const entry = homeEntry(player, home);
  const game = entry && (schedule?.games || []).find((g) => g.day === home.day && g.status === 'final' && (g.home === player.team || g.away === player.team));
  if (!game) return null;
  const isHome = game.home === player.team;
  const [pts, reb, ast] = (entry.line.match(/\d+/g) || []).map(Number);
  const row = [...(box?.box?.home || []), ...(box?.box?.away || [])].find((r) => r.player_id === player.id) || { pts, reb, ast };
  const g = { ...row, g: game.id, day: game.day, date: game.date || null, ph: game.phase === 'playoffs' ? 'p' : 'r', opp: isHome ? game.away : game.home,
    home: isHome ? 1 : 0, tm: isHome ? game.home_score : game.away_score, op: isHome ? game.away_score : game.home_score };
  return { season: home.season, level: player.level, cols: LOG_COLS, rows: [LOG_COLS.map((c) => g[c] ?? null)] };
}

export async function dayFallback(player, home, getJson) {
  if (!homeEntry(player, home)) return null;
  const schedule = await getJson('leagues/' + player.level + '/schedule.json').catch(() => null);
  const game = (schedule?.games || []).find((g) => g.day === home.day && (g.home === player.team || g.away === player.team));
  const box = game?.has_box ? await getJson('leagues/' + player.level + '/games/' + game.id + '.json').catch(() => null) : null;
  return dayLog(player, home, schedule, box);
}

// Last night's game for a player, decoded, or null.
export async function dayGame(player, home, getJson) {
  return decode(await dayFallback(player, home, getJson)).at(-1) || null;
}

// A link like player.html?id=...&game=g_12 opens that game's row.
export function openGame(root, id) {
  if (!id) return null;
  const row = [...root.querySelectorAll('.gl-row[data-g]')].find((d) => d.dataset.g === id);
  if (!row) return [...root.querySelectorAll('.lg-strip[data-box-g]')].some((el) => el.dataset.boxG === id) ? root.querySelector('.recent') : null;
  if (row.parentElement?.hidden) root.querySelector('#gl-all[aria-expanded="false"]')?.click();
  row.open = true;
  row.classList.add('is-picked');
  row.querySelector?.('summary')?.focus({ preventScroll: true });
  return row;
}

let jumped = false;
function jumpToGame(root) {
  if (jumped) return;
  const id = new URLSearchParams(globalThis.location?.search || '').get('game');
  const el = openGame(root, id);
  if (!el) return;
  jumped = true;
  setTimeout(() => el.scrollIntoView({ block: el.matches('.recent') ? 'start' : 'center' }), 60);
}

// Box links show only for games the league marks has_box in schedule.json (same rule as the Fans page).
export function markBoxes(scope, boxed) {
  for (const el of scope.querySelectorAll('[data-box-g]')) {
    const ok = boxed.has(el.dataset.boxG);
    if (el.classList.contains('lg-strip')) {
      if (ok) el.setAttribute('href', el.dataset.href);
      const go = el.querySelector('.lg-go');
      if (go) { go.classList.remove('is-wait'); go.classList.toggle('is-none', !ok); go.textContent = ok ? 'Box score' : 'No box score for this one'; }
    } else el.hidden = !ok;
  }
}

const schedules = new Map();
const scheduleOf = (level, getJson) => {
  if (!schedules.has(level)) schedules.set(level, getJson('leagues/' + level + '/schedule.json').catch(() => null));
  return schedules.get(level);
};

const boxLists = new Map();
export function boxIds(level, getJson) {
  if (!boxLists.has(level)) boxLists.set(level, scheduleOf(level, getJson).then((s) => new Set((s?.games || []).filter((g) => g.has_box).map((g) => g.id))));
  return boxLists.get(level);
}

// Leagues do not all play every sim day. "Did not play" only shows when the team really had a game that day.
export function markMissed(scope, schedule, team) {
  for (const el of scope.querySelectorAll('.lg-note[data-missed]')) {
    const day = Number(el.dataset.missed);
    el.hidden = !(schedule?.games || []).some((g) => g.day === day && (g.home === team || g.away === team) && (g.status === 'final' || g.home_score != null));
  }
}

export function recentPanel(host, player, teams, day) {
  mount(host, recentHtml(player, teams, day));
  wireRecent(host, player);
  const level = player.game_log?.level;
  if (!level) return;
  import('../lib/data.js?v=4887853df1').then(({ getJson }) => Promise.all([boxIds(level, getJson), scheduleOf(level, getJson)])).then(([boxed, schedule]) => {
    markBoxes(host.ownerDocument || document, boxed);
    markMissed(host.ownerDocument || document, schedule, player.team);
  });
}
