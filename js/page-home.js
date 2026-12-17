import { checkPublished, getJson, loadUniverse } from './lib/data.js?v=4887853df1';
import { errorMessage, html, mount, raw, whenNear } from './lib/dom.js?v=f1078e2427';
import { initShell, openSearch } from './lib/shell.js?v=b6cd1e1f26';
import { startCountdown } from './lib/countdown.js?v=de97c88ce4';
import { renderTabs } from './lib/tabs.js?v=c41c697b3b';
import { LEVELS, levelBadge, oneDecimal, honor, plural, rankMark, teamLink } from './lib/format.js?v=017155518b';
import { kitFor, mountAvatar, mountSprite } from './lib/avatar-slot.js?v=ab74a8b180';
import { featuredRecord, valueText } from './stats/records.js?v=5712d20be7';
import { stateCard } from './stats/states.js?v=69f9022e18';

const app = document.getElementById('app');
initShell('index.html');
const $ = (id) => document.getElementById(id);
const CATS = [['pts', 'PTS'], ['reb', 'REB'], ['ast', 'AST']];
const ARROW = raw('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>');

async function mine() {
  try {
    const [{ loadMine }, { moveFor, todoGroups }, { iconUrl }, { callForPlayer }, { nowFor, atLock }] = await Promise.all([import('./me/mine.js?v=f9e2ad1a3f'), import('./me/todo.js?v=8572b07ad0'), import('./me/ui.js?v=08f9c71f49'), import('./lib/players.js?v=509cec4c2a'), import('./me/due.js?v=6b138427d7')]);
    const got = await loadMine();
    if (got) got.me.move = await moveFor(got.me, got.call || ((name, args) => callForPlayer(name, args, got.me.player.id)));
    return got && { ...got, groups: todoGroups, iconUrl, clockNow: () => nowFor(got.me), atLock };
  } catch (error) {
    console.warn(error);
    return null;
  }
}

async function signedIn() {
  try {
    const { initAuth } = await import('./lib/auth.js?v=829a35a507');
    return Boolean((await initAuth()).session);
  } catch {
    return false;
  }
}

const STEPS = [
  ['1', 'Make your player', 'Sit down with Colby the scout and build your hooper. It takes about five minutes, mostly because Colby will not stop talking.'],
  ['2', 'Train every week', 'Pick what to work on, spend your points and set your week. Skipping leg day is allowed but everyone will know.'],
  ['3', 'Climb the ladder', 'Games sim every night at 7 PM Chicago time. Play well and you go from Prep to College to the Pros.'],
];

// A missing universe file means the league is not posted yet. Never a reset: the player is still there.
function notPosted(got, signed) {
  mount(app, html`<div class="pg"><div id="h-wait"></div>
    <ol class="pg-steps" aria-label="How it works">${STEPS.map(([n, title, text]) => html`<li class="panel pg-step">
      <span class="pg-num" aria-hidden="true">${n}</span><h2>${title}</h2><p>${text}</p></li>`)}</ol></div>`);
  const actions = got ? [['me.html', 'Open My Player', true]] : [['join.html', 'Make your player', true], ...(signed ? [['me.html', 'My Player']] : [])];
  const show = () => stateCard($('h-wait'), { tone: 'wait', badge: 'Not posted yet', title: 'League not posted yet',
    text: 'The latest games are not on the site yet. Your player is safe. It usually shows up after the nightly sim.', actions,
    retry: async () => { if (await checkPublished()) location.reload(); else show(); } });
  show();
}

const nums = (line) => (/([\d.]+)\s*pts,\s*([\d.]+)\s*reb,\s*([\d.]+)\s*ast/.exec(line || '') || []).slice(1);
const ptsOf = (line) => Number(/(\d+)\s*pts/.exec(line || '')?.[1] || 0);
const restOf = (line) => String(line || '').replace(/^\s*\d+\s*pts,?\s*/, '');
const abbr = (teams, id) => teams[id]?.abbrev || id;
const nick = (teams, id) => teams[id]?.nickname || id;

function windowed(entry) {
  const line = String(entry?.line || '');
  if (entry?.dnp || /did not play/i.test(line)) return { label: 'Last game', text: 'Did not play' };
  const stats = nums(line);
  if (!stats.length) return { label: '', text: /no games/i.test(line) || !line ? 'No games yet' : line };
  const avg = entry.window ? entry.window === 'season' : /average/i.test(line) || stats.some((n) => n.includes('.'));
  return { label: avg ? 'Season average' : 'Last game', stats };
}

function didLine(entry, cls = 'h-did') {
  const w = windowed(entry);
  return html`<span class="${cls}">${w.label ? html`<i class="h-win">${w.label}</i>` : ''}${w.stats
    ? html`<span><b class="num">${w.stats[0]}</b> pts <b class="num">${w.stats[1]}</b> reb <b class="num">${w.stats[2]}</b> ast</span>`
    : html`<span class="h-none">${w.text}</span>`}</span>`;
}

function stamp(iso) {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return '';
  const now = new Date();
  const time = d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
  if (d.toDateString() === now.toDateString()) return 'today ' + time;
  if (d.toDateString() === new Date(now.getTime() - 864e5).toDateString()) return 'yesterday ' + time;
  return d.toLocaleDateString(undefined, { weekday: 'short' }) + ' ' + time;
}

function statusLine(universe, home) {
  const el = $('h-status');
  const due = new Date(universe.next_sim_at).getTime();
  const late = !(due > Date.now());
  const last = stamp(home.ran_at);
  const at = universe.next_sim_at ? new Date(universe.next_sim_at).toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' }) : '';
  mount(el, html`<span class="h-st-day">${universe.season ? 'Season ' + universe.season + ' · ' : ''}Day ${universe.day}</span>
    ${last ? html`<span>Last sim <b>${last}</b></span>` : ''}
    ${late ? html`<span class="h-st-wait">Waiting for the next update</span>`
      : html`<span title="${at}">Next sim in <b class="num" id="clock">--</b></span>`}`);
  el.removeAttribute('aria-busy');
  if (!late) startCountdown($('clock'), universe.next_sim_at, { short: true, late: 'a moment', onLate: () => statusLine(universe, home) });
}

const todoLinks = (got, list, cls = '') => html`<ul class="todo ${cls}">${list.map((t) => html`<li><a href="me.html${t.href}">
      <img src="${got.iconUrl(t.icon)}" alt="" width="20" height="20"><span>${t.label}</span></a></li>`)}</ul>`;

function lastGame(full) {
  const log = full?.game_log;
  if (!log?.cols || !log.rows?.length) return null;
  const at = (r, k) => r[log.cols.indexOf(k)];
  const row = log.rows.filter((r) => ['r', 'p'].includes(at(r, 'ph'))).sort((a, b) => at(a, 'day') - at(b, 'day')).at(-1);
  if (!row) return null;
  const n = (k) => Number(at(row, k)) || 0;
  return { won: n('tm') > n('op'), tm: n('tm'), op: n('op'), opp: at(row, 'opp'), home: Boolean(n('home')), min: n('min'), pts: n('pts'), reb: n('reb'), ast: n('ast') };
}

function gameLine(g, teams) {
  return html`<span class="h-did you-did" title="${g.pts} pts, ${g.reb} reb, ${g.ast} ast"><i class="h-win">Last game</i><span><b>${g.won ? 'W' : 'L'} ${g.tm}-${g.op}</b> ${g.home ? 'vs' : 'at'} ${nick(teams, g.opp)} · ${g.min
    ? html`<b class="num">${Math.round(g.min)}</b> min, <b class="num">${g.pts}</b> pts` : 'Did not play'}</span></span>`;
}

function youCard(got, index, teams, home) {
  const p = got.me.player;
  const want = (p.first_name + ' ' + p.last_name).toLowerCase();
  const pub = index.players.find((x) => x.id === p.public_id) || index.players.find((x) => x.name.toLowerCase() === want);
  const team = teams[p.team];
  const entry = home ? home.friends?.find((f) => f.player_id === pub?.id) || (pub && { line: pub.line }) : null;
  const game = home ? lastGame(got.full) : null;
  const later = got.todos.later.length;
  return html`<div class="you-head">
      <div class="you-avatar" id="you-avatar"></div>
      <div class="grow"><p class="caption">Your player</p><h2 id="h-you">${p.first_name} ${p.last_name}</h2>
        <div class="stat-line">${levelBadge(p.level)} ${team ? team.city + ' ' + team.nickname : 'No team yet'}</div></div>
      <div class="you-points"><b class="num">${p.points ?? 0}</b><span class="caption">skill points</span></div>
    </div>
    <div class="you-last">${home ? (game ? gameLine(game, teams) : entry?.line ? didLine(entry, 'h-did you-did') : html`<span class="h-none">No games yet. Your first line shows up after the sim.</span>`)
      : html`<span class="h-none">Your last game did not load. Try again in a minute.</span>`}${pub ? html`<a class="you-log" href="player.html?id=${encodeURIComponent(pub.id)}">Game log ${ARROW}</a>` : ''}</div>
    ${got.todos.due.length ? html`<p class="caption you-sub">Due before the next sim</p>${todoLinks(got, got.todos.due)}`
      : html`<p class="you-done">Nothing due before the next sim.</p>`}
    ${later ? html`<details class="you-sub"><summary>${later} optional ${later === 1 ? 'thing' : 'things'} you can do</summary>${todoLinks(got, got.todos.later, 'todo-later')}</details>` : ''}
    ${got.todos.quiet.map((t) => html`<p class="you-sub"><a href="me.html${t.href}">${t.label}</a></p>`)}
    <a class="btn small ghost you-open" href="me.html">Open My Player</a>`;
}

let shown = null;
let cutoff = 0;

async function showYou(got, core) {
  shown = core;
  clearTimeout(cutoff);
  const slot = $('h-you-slot');
  if (!slot) return;
  if (!got) { app.dataset.me = 'no'; slot.remove(); return; }
  const { index, teams, home } = core || { index: { players: [] }, teams: {}, home: null };
  const p0 = got.me.player;
  const id = p0.public_id || index.players.find((x) => x.name.toLowerCase() === (p0.first_name + ' ' + p0.last_name).toLowerCase())?.id;
  if (home && id && got.full === undefined) got.full = await getJson('players/' + id + '.json').catch(() => null);
  got.todos = got.groups(got.me, got.index);
  cutoff = got.atLock(got.me, () => showYou(got, core));
  mount(slot, youCard(got, index, teams, home));
  slot.setAttribute('aria-labelledby', 'h-you');
  slot.removeAttribute('aria-busy');
  slot.classList.remove('h-skel');
  app.dataset.me = 'yes';
  $('h-pitch')?.remove();
  const p = got.me.player;
  const { renderAvatar } = await import('./join/avatar.js?v=7c815eeba1');
  renderAvatar($('you-avatar'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 72, { crop: 'bust', label: p.first_name + ' ' + p.last_name });
}

function gameChip(g, teams, friendTeams) {
  const side = (id, pts, won) => html`<span class="gc-team ${won ? 'won' : ''}"><i class="team-dot" style="background:${teams[id]?.color || '#999'}"></i>${teamLink(teams, id, abbr(teams, id), 'tlink gc-name')}<b class="num">${pts}</b></span>`;
  const box = g.has_box ? html`<a class="gc-box" href="leagues.html?league=${g.league}&game=${g.id}" aria-label="Box score, ${teams[g.away]?.nickname} ${g.away_score}, ${teams[g.home]?.nickname} ${g.home_score}">Box</a>` : '';
  const crew = friendTeams.has(g.home) || friendTeams.has(g.away);
  return html`<li><div class="gchip lv-${g.league} ${g.has_box ? 'has-box' : ''} ${crew ? 'has-friend' : ''}"><span class="gc-top"><span class="gc-lv">${LEVELS[g.league]}</span>${box}</span>${side(g.away, g.away_score, g.away_score > g.home_score)}${side(g.home, g.home_score, g.home_score > g.away_score)}</div></li>`;
}

function scores(games, teams, day, friendTeams) {
  const crew = (g) => (friendTeams.has(g.home) || friendTeams.has(g.away) ? 0 : 1);
  const sorted = [...games].sort((a, b) => crew(a) - crew(b));
  return html`<div class="h-row"><h2 id="h-scores-t" class="h-h">Last sim scores</h2><span class="caption">Day ${day}${games.length > 1 ? ` · ${games.length} games` : ''}</span><a class="h-more" href="leagues.html?tab=schedule">Schedule ${ARROW}</a></div>
    ${games.length ? html`<div class="h-strip-wrap"><ul class="h-strip" tabindex="0" aria-label="Final scores, friends' games first">${sorted.map((g) => gameChip(g, teams, friendTeams))}</ul></div>`
      : html`<p class="h-quiet">No final scores from the last sim.</p>`}`;
}

function crewRows(home, teams, byId, skip) {
  const list = home.friends.filter((e) => e.player_id !== skip);
  if (!list.length) return html`<li class="h-crew-empty"><p class="empty">${home.friends.length ? 'Just you so far. Send the Join link to your Discord.' : 'No friends in the league yet. Send the Join link to your Discord.'}</p></li>`;
  return list.map((e) => html`<li><a class="h-prow" href="player.html?id=${encodeURIComponent(e.player_id)}">
      <span data-avatar="${e.player_id}"></span>
      <span class="grow"><b class="name">${e.name}</b><span class="stat-line">${levelBadge(e.league)} ${nick(teams, e.team)}${byId[e.player_id]?.pos ? ' · ' + byId[e.player_id].pos : ''}</span>${didLine(e)}</span>${ARROW}</a></li>`);
}

function performers(home, teams) {
  const list = home.top_performers.slice(0, 6);
  if (!list.length) return '';
  const days = new Set(list.map((e) => e.day ?? null)); // each league's last day can differ; season averages have none
  const mixed = days.size > 1;
  const dayOf = (e) => (mixed && e.day != null ? ' · Day ' + e.day : '');
  return html`<section class="panel h-perf" aria-labelledby="h-perf">
    <div class="panel-title"><h2 id="h-perf">Top performers</h2><span class="muted">${mixed ? 'Best lines' : 'Best lines, Day ' + ([...days][0] ?? home.day)}</span></div>
    <ol class="h-perf-grid">${list.map((e, i) => html`<li><a class="h-pcard lv-${e.league}" href="player.html?id=${encodeURIComponent(e.player_id)}">
      ${rankMark(i + 1, 'h-rank')}<span data-avatar="${e.player_id}"></span>
      <span class="grow"><b class="name">${e.name}</b><span class="stat-line"><i class="h-lv">${LEVELS[e.league]}</i> ${nick(teams, e.team)} · <span class="h-pstats">${restOf(e.line)}${dayOf(e)}</span></span></span>
      <span class="h-big"><b class="num">${ptsOf(e.line)}</b><small>pts</small></span></a></li>`)}</ol>
  </section>`;
}

function leagueCard(league, standings, leaders, teams, friendTeams) {
  const rows = standings.teams.slice(0, 5);
  const lead = standings.teams[0];
  const gb = (r) => { const v = ((lead.w - r.w) + (r.l - lead.l)) / 2; return v <= 0 ? '-' : String(v); };
  const cats = CATS.map(([key, label]) => [label, leaders?.categories.find((c) => c.key === key)?.rows[0]]).filter(([, r]) => r);
  return html`<div class="panel-title"><h2 id="lg-${league.key}"><span class="lg-dot"></span>${LEVELS[league.key] || league.name}</h2><a href="leagues.html?league=${league.key}">Full table</a></div>
    <table class="h-table"><caption class="sr-only">Top five in ${league.name}</caption>
      <thead><tr><th class="left" scope="col">Team</th><th scope="col">W-L</th><th scope="col">GB</th><th scope="col">Strk</th></tr></thead>
      <tbody>${rows.map((r, n) => html`<tr class="${friendTeams.has(r.team) ? 'has-friend' : ''}"><td class="left"><span class="tcell">${rankMark(n + 1, 'rk')}<i class="team-dot" style="background:${teams[r.team]?.color || '#999'}"></i><span class="tn">${teamLink(teams, r.team)}</span>${friendTeams.has(r.team) ? html`<img class="h-cheese" src="img/logo.svg" width="16" height="16" alt="A friend plays here" title="A friend plays here">` : ''}</span></td>
        <td class="num">${r.w}-${r.l}</td><td class="num muted">${gb(r)}</td><td class="num ${String(r.streak).startsWith('W') ? 'hot' : 'cold'}">${r.streak}</td></tr>`)}</tbody></table>
    ${cats.length ? html`<ul class="h-leaders">${cats.map(([label, r]) => html`<li><span class="caption">${label}</span>${r.player_id ? html`<a href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a>` : html`<span class="nl">${r.name}</span>`}<b class="num">${oneDecimal(r.value)}</b></li>`)}</ul>` : ''}
    <a class="h-foot-link" href="leagues.html?league=${league.key}&tab=leaders&friends=0">All ${LEVELS[league.key] || league.name} leaders ${ARROW}</a>`;
}

function news(home) {
  return html`<section class="panel h-news" aria-labelledby="h-news">
    <div class="panel-title"><h2 id="h-news">Around the league</h2><span class="muted">Day ${home.day}</span></div>
    ${home.headlines.length ? html`<ul class="h-heads">${home.headlines.map((h) => html`<li class="lv-${h.league}"><span class="h-hl-dot"></span><p>${h.text}</p>${levelBadge(h.league)}</li>`)}</ul>`
      : html`<p class="empty">Quiet night. Nobody did anything wild.</p>`}
  </section>`;
}

function teasers(draft, records, players) {
  const board = draft?.big_board?.slice(0, 3) || [];
  const hof = [...(records?.hall_of_fame || [])].sort((a, b) => b.class - a.class)[0];
  const rec = featuredRecord(records, players);
  return html`${board.length ? html`<a class="h-tease h-draft" href="draft.html">
      <p class="caption">Draft ${draft.season} big board</p><h3>Scouts are drooling over</h3>
      <ol>${board.map((b) => html`<li>${rankMark(b.rank, 'h-rank')}<b>${b.name}</b><small>${b.pos}</small>${b.grade ? html`<span class="h-grade">${b.grade}</span>` : ''}</li>`)}</ol>
      <span class="h-go">Full board${draft.signing_day?.length ? ' and ' + plural(draft.signing_day.length, 'signing') : ''} ${ARROW}</span></a>` : ''}
    ${hof ? html`<a class="h-tease h-hof" href="records.html?tab=hof">
      <p class="caption">Hall of Fame class of ${hof.class}</p><h3>${hof.name}</h3>
      ${hof.blurb ? html`<p class="h-quote">${hof.blurb}</p>` : ''}
      ${hof.honors?.length ? html`<ul class="h-honors">${hof.honors.slice(0, 3).map((x) => html`<li>${honor(x)}</li>`)}</ul>` : ''}
      <span class="h-go">Visit the wall ${ARROW}</span></a>` : ''}
    ${rec ? html`<a class="h-tease h-rec" href="records.html?league=${rec.league}${rec.part === 'career' ? '' : '&tab=' + rec.part}">
      <p class="caption">${LEVELS[rec.league] || rec.league} record: ${rec.label.toLowerCase()}</p><p class="h-rec-val num">${valueText(rec.row.value, rec.part)}</p><p class="h-rec-who">${rec.row.name}${rec.row.season ? ', ' + rec.row.season : ''}</p>
      <span class="h-go">All records ${ARROW}</span></a>` : ''}`;
}

function lastGames(keys, schedules, day) {
  return keys.flatMap((k, i) => (schedules[i]?.games || [])
    .filter((g) => g.day === day && g.status === 'final' && g.home_score != null)
    .map((g) => ({ ...g, league: k, margin: Math.abs(g.home_score - g.away_score) })));
}

function avatars(root, byId, teams) {
  root.querySelectorAll('[data-avatar]').forEach((slot) => {
    const player = byId[slot.dataset.avatar];
    whenNear(slot, () => mountAvatar(slot, player?.avatar, { size: 44, color: teams[player?.team]?.color, name: '' }));
  });
}

async function fill(el, what, load, draw) {
  el.setAttribute('aria-busy', 'true');
  try {
    mount(el, draw(await load()));
    el.classList.remove('h-skel');
    el.removeAttribute('aria-busy');
  } catch (error) {
    console.error(error);
    mount(el, html`<div class="h-sec-err" role="alert"><p>The ${what} did not load.</p><button type="button" class="btn small ghost" data-retry>Retry</button></div>`);
    el.removeAttribute('aria-busy');
    el.querySelector('[data-retry]').addEventListener('click', () => fill(el, what, load, draw));
  }
}

function lower(core) {
  const { universe, teams, home, index, byId, friendTeams } = core;
  const keys = universe.leagues.map((l) => l.key);
  const soft = (p) => getJson(p).catch(() => null);
  const sched = (k) => getJson('leagues/' + k + '/schedule.json');

  fill($('h-scores'), 'scores', () => Promise.all(keys.map(sched)), (schedules) => scores(lastGames(keys, schedules, home.day), teams, home.day, friendTeams));
  const perf = $('h-perf');
  mount(perf, performers(home, teams) || '');
  perf.classList.remove('h-skel');
  avatars(perf, byId, teams);

  const grid = $('league-grid');
  mount(grid, universe.leagues.map((l) => html`<section class="panel h-league h-skel lv-${l.key}" data-league="${l.key}" aria-labelledby="lg-${l.key}"></section>`));
  universe.leagues.forEach((league) => {
    const card = grid.querySelector(`[data-league="${league.key}"]`);
    fill(card, LEVELS[league.key] + ' standings',
      () => Promise.all([getJson('leagues/' + league.key + '/standings.json'), soft('leagues/' + league.key + '/leaders.json')]),
      ([standings, leaders]) => leagueCard(league, standings, leaders, teams, friendTeams));
  });
  renderTabs($('league-pick'), keys.map((k) => ({ id: k, label: LEVELS[k] || k, className: 'lv-' + k })), keys[0],
    (id) => { grid.dataset.show = id; }, { label: 'League', panelId: 'league-grid' });

  mount($('h-news'), news(home));
  fill($('h-teasers'), 'draft and records', () => Promise.all([soft('draft.json'), soft('records.json')]),
    ([draft, records]) => teasers(draft, records, index.players));
}

async function core() {
  const [{ universe, teams }, home, index] = await Promise.all([loadUniverse(), getJson('home.json'), getJson('players/index.json')]);
  const byId = Object.fromEntries(index.players.map((p) => [p.id, p]));
  const friendTeams = new Set(index.players.filter((p) => p.friend).map((p) => p.team));
  return { universe, teams, home, index, byId, friendTeams };
}

// The guest pitch shows two real friends: teammates from one game first, then two from the same day, then the biggest lines.
// Leagues can sit on different days, so a pair only reads "Last night" when both lines share a day.
function nightPair(last) {
  const total = (g) => g.slice(0, 2).reduce((n, e) => n + ptsOf(e.line), 0);
  const byPts = (g) => [...g].sort((a, b) => ptsOf(b.line) - ptsOf(a.line));
  const bucket = (key) => {
    const out = {};
    for (const e of last) (out[key(e)] ||= []).push(e);
    return Object.values(out).filter((g) => g.length > 1).map(byPts).sort((a, b) => total(b) - total(a))[0];
  };
  return (bucket((e) => e.g || `${e.league}:${e.team}:${e.day}`) || bucket((e) => e.day) || byPts(last)).slice(0, 2);
}

function nightScore(e, g, teams) {
  if (!g) return '';
  const home = g.home === e.team;
  const [us, them] = home ? [g.home_score, g.away_score] : [g.away_score, g.home_score];
  const opp = nick(teams, home ? g.away : g.home);
  const link = g.has_box ? html` <a href="leagues.html?league=${e.league}&game=${encodeURIComponent(g.id)}" aria-label="Box score, ${nick(teams, e.team)} ${us}, ${opp} ${them}">Box ›</a>` : '';
  return html`<b class="${us > them ? 'won' : ''}">${us > them ? 'W' : 'L'} ${us}-${them}</b> ${nick(teams, e.team)} ${home ? 'vs' : 'at'} ${opp}${link}`;
}

async function pitch({ home, teams, byId }) {
  const box = $('h-night');
  if (!box) return;
  const last = home.friends.filter((e) => e.window === 'last_game' && byId[e.player_id]).map((e) => ({ ...e, day: e.day ?? home.day }));
  if (last.length < 2) { box.remove(); return; }
  const pair = nightPair(last);
  const together = pair[0].day === pair[1].day;
  const scheds = {};
  await Promise.all([...new Set(pair.map((e) => e.league))].map(async (l) => { scheds[l] = await getJson('leagues/' + l + '/schedule.json').catch(() => null); }));
  const games = pair.map((e) => scheds[e.league]?.games?.find((x) => x.home_score != null && (e.g ? x.id === e.g : x.day === e.day && (x.home === e.team || x.away === e.team))));
  const shared = games[0] && games[0] === games[1];
  mount(box, html`<p class="h-night-cap">${together ? `Last night · Day ${pair[0].day}` : 'Their last games'}</p>
    <ul class="h-night-pair">${pair.map((e, i) => html`<li><a class="h-night-who" href="player.html?id=${encodeURIComponent(e.player_id)}"><span class="h-night-sprite" data-sprite="${e.player_id}"></span><b>${e.name}</b></a>
      <span class="h-night-line">${together ? '' : `Day ${e.day} · `}${e.line.replace(/, /g, ' · ')}</span>${shared ? '' : html`<span class="h-night-game">${nightScore(e, games[i], teams)}</span>`}</li>`)}</ul>
    ${shared ? html`<p class="h-night-score">${nightScore(pair[0], games[0], teams)}</p>` : ''}`);
  box.removeAttribute('aria-busy');
  box.querySelectorAll('[data-sprite]').forEach((slot) => {
    const p = byId[slot.dataset.sprite];
    mountSprite(slot, p.avatar || null, { size: 72, crop: 'full', name: p.name, seed: p.id, extra: kitFor(p, teams) });
  });
}

function outage(error, retry) {
  const box = $('h-outage');
  box.hidden = false;
  for (const el of document.querySelectorAll('[data-needs-core]')) el.hidden = true;
  errorMessage(box, '', { retry: () => { box.hidden = true; for (const el of document.querySelectorAll('[data-needs-core]')) el.hidden = false; retry(); } });
  console.error(error);
}

async function boot(minePending) {
  let data = null;
  try {
    data = await core();
  } catch (error) {
    if (error?.name === 'NoDataError') {
      const [got, signed] = await Promise.all([minePending, signedIn()]);
      app.removeAttribute('aria-busy');
      notPosted(got, signed);
      return;
    }
    outage(error, () => boot(minePending));
    showYou(await minePending, null);
    return;
  }
  statusLine(data.universe, data.home);
  if ($('h-night')) pitch(data);
  const crew = $('h-crew-list');
  const hinted = 'session' in document.documentElement.dataset;
  const got = await Promise.race([minePending, new Promise((r) => setTimeout(() => r(undefined), hinted ? 2500 : 60))]);
  const draw = (mineNow) => {
    const p = mineNow?.me.player;
    const skip = p ? (data.index.players.find((x) => x.id === p.public_id) || data.index.players.find((x) => x.name.toLowerCase() === (p.first_name + ' ' + p.last_name).toLowerCase()))?.id : null;
    mount(crew, crewRows(data.home, data.teams, data.byId, skip));
    crew.removeAttribute('aria-busy');
    avatars(crew, data.byId, data.teams);
  };
  draw(got);
  lower(data);
  app.removeAttribute('aria-busy');
  const settled = got === undefined ? await minePending : got;
  if (got === undefined && settled) draw(settled);
  showYou(settled, data);
}

app.addEventListener('click', (e) => {
  const find = e.target.closest('[data-find]');
  if (!find || e.button || e.metaKey || e.ctrlKey) return;
  e.preventDefault();
  openSearch();
});

// A prerendered Home waits for the click before it asks for your player. Back/forward restores ask again.
const activated = document.prerendering ? new Promise((r) => document.addEventListener('prerenderingchange', r, { once: true })) : Promise.resolve();
boot(activated.then(mine));
window.addEventListener('pageshow', (e) => {
  if (e.persisted && shown && $('h-you-slot')) mine().then((got) => { if (got) showYou(got, shown); });
});
