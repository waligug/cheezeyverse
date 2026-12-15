import { getJson, hasUniverse, loadUniverse } from './lib/data.js?v=852d1f1cae';
import { html, mount, raw, runPage, whenNear } from './lib/dom.js?v=fe694eb2db';
import { initShell, openSearch } from './lib/shell.js?v=1c847fcb15';
import { startCountdown } from './lib/countdown.js?v=003059c6aa';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { LEVELS, levelBadge, oneDecimal, honor, plural, rankMark, teamLink } from './lib/format.js?v=33de6c4aba';
import { mountAvatar } from './lib/avatar-slot.js?v=8857675254';
import { featuredRecord, valueText } from './stats/records.js?v=5712d20be7';

const app = document.getElementById('app');
initShell('index.html');
const CATS = [['pts', 'PTS'], ['reb', 'REB'], ['ast', 'AST']];
const ARROW = raw('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>');

async function mine() {
  try {
    const [{ loadMine }, { todoList }, { iconUrl }] = await Promise.all([import('./me/mine.js?v=03b0937cae'), import('./me/todo.js?v=b82c2eabe7'), import('./me/ui.js?v=95d373b988')]);
    const got = await loadMine();
    return got && { ...got, todos: todoList(got.me, got.index), iconUrl };
  } catch (error) {
    console.warn(error);
    return null;
  }
}

async function signedIn() {
  try {
    const { initAuth } = await import('./lib/auth.js?v=2bb8ba327c');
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

function pregame(got, signed) {
  return html`<div class="pg">
    <section class="h-hero pg-hero rise" ${rise(0)} aria-labelledby="pg-title">
      <span class="bubbles" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>
      <div class="pg-art" aria-hidden="true"><img src="img/logo.svg" alt="" width="96" height="96"></div>
      <p class="caption h-kicker">Preseason</p>
      <h1 id="pg-title" class="pg-title">The new Cheezeyverse tips off soon</h1>
      <p class="pg-lede">${got ? 'Your player is ready and stretching on the sideline. Now we just wait for the first tip.'
        : 'We wiped the floor and started over, so nobody has a head start. Make your player now and you will be on the court for the very first game.'}</p>
      <div class="h-cta pg-cta">
        ${got ? html`<a class="btn go" href="me.html">Open My Player</a>` : html`<a class="btn go" href="join.html">Make your player</a>`}
        ${signed && !got ? html`<a class="btn glassy" href="me.html">My Player</a>` : ''}
      </div>
    </section>
    <ol class="pg-steps" aria-label="How it works">${STEPS.map(([n, title, text], i) => html`<li class="panel pg-step rise" ${rise(i + 1)}>
      <span class="pg-num" aria-hidden="true">${n}</span><h2>${title}</h2><p>${text}</p></li>`)}</ol>
  </div>`;
}

const ptsOf = (line) => Number(/(\d+)\s*pts/.exec(line || '')?.[1] || 0);
const restOf = (line) => String(line || '').replace(/^\s*\d+\s*pts,?\s*/, '');
const abbr = (teams, id) => teams[id]?.abbrev || id;
const nick = (teams, id) => teams[id]?.nickname || id;
const rise = (i) => raw('style="--i:' + i + '"');

function when(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const now = new Date();
  const tmrw = new Date(now.getTime() + 864e5);
  const late = d.getHours() < 5 || d.getHours() >= 17;
  const day = d.toDateString() === now.toDateString() ? (late ? 'Tonight' : 'Today')
    : d.toDateString() === tmrw.toDateString() ? (d.getHours() < 5 ? 'Late tonight' : 'Tomorrow') : d.toLocaleDateString(undefined, { weekday: 'long' });
  return day + ' at ' + d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) + ' your time';
}

function hero(universe, home, games) {
  const best = home.top_performers[0];
  const close = games.filter((g) => g.margin > 0).sort((a, b) => a.margin - b.margin)[0];
  return html`<section class="h-hero rise" ${rise(0)} aria-labelledby="h-clock-label">
    <span class="bubbles" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i></span>
    <p class="caption h-kicker">Season ${universe.season}<span class="dotsep"></span>Day ${universe.day}${universe.phase && universe.phase !== 'regular' ? html`<span class="dotsep"></span>${universe.phase}` : ''}</p>
    <h1 id="h-clock-label" class="h-title">Next sim in</h1>
    <p class="h-clock num" id="clock" role="timer" aria-live="off">--:--:--</p>
    <p class="h-when">${when(universe.next_sim_at)}</p>
    <div class="h-meter" aria-hidden="true"><span id="sim-meter"></span></div>
    <ul class="h-facts">
      <li><b class="num">${games.length}</b><span>games last sim</span></li>
      ${best ? html`<li><b class="num">${ptsOf(best.line)}</b><span>${best.name.split(' ')[0]} dropped the most</span></li>` : ''}
      ${close ? html`<li><b class="num">${close.margin}</b><span>${close.margin === 1 ? 'point' : 'points'} in the closest one</span></li>` : ''}
    </ul>
    <div class="h-cta">
      <button type="button" class="btn ghost" data-find><svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>Find a player</button>
      <a class="btn glassy" href="#standings">Standings</a>
    </div>
  </section>`;
}

function joinCard() {
  return html`<section class="panel h-you h-join rise" ${rise(1)} aria-labelledby="h-you">
    <div class="h-join-art" aria-hidden="true"><img src="img/logo.svg" alt="" width="64" height="64"></div>
    <p class="caption">New here?</p><h2 id="h-you">Get your guy in the league</h2>
    <p class="muted">Build a kid, sit down with Colby the scout, and he suits up in the next sim. Takes about five minutes. Colby talks a lot.</p>
    <a class="btn go" href="join.html">Make my player</a>
    <a class="h-sub-link" href="me.html">Already have one? Open My Player</a>
  </section>`;
}

function youCard(got, index, teams, home) {
  const p = got.me.player;
  const want = (p.first_name + ' ' + p.last_name).toLowerCase();
  const pub = index.players.find((x) => x.id === p.public_id) || index.players.find((x) => x.name.toLowerCase() === want);
  const team = teams[p.team];
  return html`<section class="panel h-you rise" ${rise(1)} aria-labelledby="h-you">
    <div class="you-head">
      <div class="you-avatar" id="you-avatar"></div>
      <div class="grow"><p class="caption">Your player</p><h2 id="h-you">${p.first_name} ${p.last_name}</h2>
        <div class="stat-line">${levelBadge(p.level)} ${team ? team.city + ' ' + team.nickname : 'No team yet'}</div></div>
      <div class="you-points"><b class="num">${p.points ?? 0}</b><span class="caption">points</span></div>
    </div>
    <div class="you-last"><span class="caption">Last sim</span><span class="num">${home?.friends?.find((f) => f.player_id === pub?.id)?.line || pub?.line || 'No games yet. Your first line shows up after the sim.'}</span></div>
    ${got.todos.length ? html`<p class="caption you-sub">Before the next sim</p><ul class="todo">${got.todos.map((t) => html`<li><a href="me.html${t.href}">
      <img src="${got.iconUrl(t.icon)}" alt="" width="20" height="20"><span>${t.label}</span></a></li>`)}</ul>`
      : html`<p class="you-done">You're all set for the next sim.</p>`}
    <a class="btn small ghost you-open" href="me.html">Open My Player</a>
  </section>`;
}

function gameChip(g, teams) {
  const side = (id, pts, won) => html`<span class="gc-team ${won ? 'won' : ''}"><i class="team-dot" style="background:${teams[id]?.color || '#999'}"></i>${teamLink(teams, id, abbr(teams, id), 'tlink gc-name')}<b class="num">${pts}</b></span>`;
  const box = g.has_box ? html`<a class="gc-box" href="leagues.html?league=${g.league}&game=${g.id}" aria-label="Box score, ${teams[g.away]?.nickname} ${g.away_score}, ${teams[g.home]?.nickname} ${g.home_score}">Box</a>` : '';
  return html`<li><div class="gchip lv-${g.league} ${g.has_box ? 'has-box' : ''}"><span class="gc-top"><span class="gc-lv">${LEVELS[g.league]}</span>${box}</span>${side(g.away, g.away_score, g.away_score > g.home_score)}${side(g.home, g.home_score, g.home_score > g.away_score)}</div></li>`;
}

function scores(games, teams, day) {
  if (!games.length) return '';
  return html`<section class="h-scores rise" ${rise(2)} aria-labelledby="h-scores">
    <div class="h-row"><h2 id="h-scores" class="h-h">Last sim scores</h2><span class="caption">Day ${day}</span><a class="h-more" href="leagues.html?tab=schedule">Schedule ${ARROW}</a></div>
    <div class="h-strip-wrap"><ul class="h-strip" tabindex="0" aria-label="Final scores">${games.map((g) => gameChip(g, teams))}</ul></div>
  </section>`;
}

function friendsCard(home, teams, byId) {
  return html`<section class="panel h-friends rise" ${rise(3)} aria-labelledby="h-friends">
    <div class="panel-title"><h2 id="h-friends">The crew</h2><a href="players.html?friends=1">All friends</a></div>
    ${home.friends.length ? html`<ul class="h-list">${home.friends.map((e) => html`<li><a class="h-prow" href="player.html?id=${encodeURIComponent(e.player_id)}">
      <span data-avatar="${e.player_id}"></span>
      <span class="grow"><b class="name">${e.name}</b><span class="stat-line">${levelBadge(e.league)} ${nick(teams, e.team)}${byId[e.player_id]?.pos ? ' · ' + byId[e.player_id].pos : ''}</span></span>
      ${e.dnp ? html`<span class="h-line h-dnp" title="Did not play"><b>DNP</b><small class="sr-only">Did not play</small></span>` : html`<span class="h-line"><b class="num">${ptsOf(e.line)}</b><small>pts</small></span>`}${ARROW}</a></li>`)}</ul>`
      : html`<p class="empty">No friend games yet. Go make some friends. In the game.</p>`}
  </section>`;
}

function performers(home, teams) {
  const list = home.top_performers.slice(0, 6);
  if (!list.length) return '';
  return html`<section class="panel h-perf rise" ${rise(4)} aria-labelledby="h-perf">
    <div class="panel-title"><h2 id="h-perf">Top performers</h2><span class="muted">Best lines, Day ${home.day}</span></div>
    <ol class="h-perf-grid">${list.map((e, i) => html`<li><a class="h-pcard lv-${e.league}" href="player.html?id=${encodeURIComponent(e.player_id)}">
      ${rankMark(i + 1, 'h-rank')}<span data-avatar="${e.player_id}"></span>
      <span class="grow"><b class="name">${e.name}</b><span class="stat-line"><i class="h-lv">${LEVELS[e.league]}</i> ${nick(teams, e.team)} · ${restOf(e.line)}</span></span>
      <span class="h-big"><b class="num">${ptsOf(e.line)}</b><small>pts</small></span></a></li>`)}</ol>
  </section>`;
}

function leagueCard(league, standings, leaders, teams, friendTeams, i) {
  const rows = standings.teams.slice(0, 5);
  const lead = standings.teams[0];
  const gb = (r) => { const v = ((lead.w - r.w) + (r.l - lead.l)) / 2; return v <= 0 ? '-' : String(v); };
  const cats = CATS.map(([key, label]) => [label, leaders?.categories.find((c) => c.key === key)?.rows[0]]).filter(([, r]) => r);
  return html`<section class="panel h-league lv-${league.key} rise" ${rise(5 + i)} data-league="${league.key}" aria-labelledby="lg-${league.key}">
    <div class="panel-title"><h2 id="lg-${league.key}"><span class="lg-dot"></span>${LEVELS[league.key] || league.name}</h2><a href="leagues.html?league=${league.key}">Full table</a></div>
    <table class="h-table"><caption class="sr-only">Top five in ${league.name}</caption>
      <thead><tr><th class="left" scope="col">Team</th><th scope="col">W-L</th><th scope="col">GB</th><th scope="col">Strk</th></tr></thead>
      <tbody>${rows.map((r, n) => html`<tr class="${friendTeams.has(r.team) ? 'has-friend' : ''}"><td class="left"><span class="tcell">${rankMark(n + 1, 'rk')}<i class="team-dot" style="background:${teams[r.team]?.color || '#999'}"></i><span class="tn">${teamLink(teams, r.team)}</span>${friendTeams.has(r.team) ? html`<img class="h-cheese" src="img/logo.svg" width="16" height="16" alt="A friend plays here" title="A friend plays here">` : ''}</span></td>
        <td class="num">${r.w}-${r.l}</td><td class="num muted">${gb(r)}</td><td class="num ${String(r.streak).startsWith('W') ? 'hot' : 'cold'}">${r.streak}</td></tr>`)}</tbody></table>
    ${cats.length ? html`<ul class="h-leaders">${cats.map(([label, r]) => html`<li><span class="caption">${label}</span>${r.player_id ? html`<a href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a>` : html`<span class="nl">${r.name}</span>`}<b class="num">${oneDecimal(r.value)}</b></li>`)}</ul>` : ''}
    <a class="h-foot-link" href="leagues.html?league=${league.key}&tab=leaders">All ${LEVELS[league.key] || league.name} leaders ${ARROW}</a>
  </section>`;
}

function news(home) {
  return html`<section class="panel h-news rise" ${rise(8)} aria-labelledby="h-news">
    <div class="panel-title"><h2 id="h-news">Around the league</h2><span class="muted">Day ${home.day}</span></div>
    ${home.headlines.length ? html`<ul class="h-heads">${home.headlines.map((h) => html`<li class="lv-${h.league}"><span class="h-hl-dot"></span><p>${h.text}</p>${levelBadge(h.league)}</li>`)}</ul>`
      : html`<p class="empty">Quiet night. Nobody did anything wild.</p>`}
  </section>`;
}

function teasers(draft, records, players) {
  const board = draft?.big_board?.slice(0, 3) || [];
  const hof = [...(records?.hall_of_fame || [])].sort((a, b) => b.class - a.class)[0];
  const rec = featuredRecord(records, players);
  return html`<div class="h-teasers">
    ${board.length ? html`<a class="h-tease h-draft rise" ${rise(9)} href="draft.html">
      <p class="caption">Draft ${draft.season} big board</p><h3>Scouts are drooling over</h3>
      <ol>${board.map((b) => html`<li>${rankMark(b.rank, 'h-rank')}<b>${b.name}</b><small>${b.pos}</small>${b.grade ? html`<span class="h-grade">${b.grade}</span>` : ''}</li>`)}</ol>
      <span class="h-go">Full board${draft.signing_day?.length ? ' and ' + plural(draft.signing_day.length, 'signing') : ''} ${ARROW}</span></a>` : ''}
    ${hof ? html`<a class="h-tease h-hof rise" ${rise(10)} href="records.html?tab=hof">
      <p class="caption">Hall of Fame class of ${hof.class}</p><h3>${hof.name}</h3>
      ${hof.blurb ? html`<p class="h-quote">${hof.blurb}</p>` : ''}
      ${hof.honors?.length ? html`<ul class="h-honors">${hof.honors.slice(0, 3).map((x) => html`<li>${honor(x)}</li>`)}</ul>` : ''}
      <span class="h-go">Visit the wall ${ARROW}</span></a>` : ''}
    ${rec ? html`<a class="h-tease h-rec rise" ${rise(11)} href="records.html?league=${rec.league}${rec.part === 'career' ? '' : '&tab=' + rec.part}">
      <p class="caption">${LEVELS[rec.league] || rec.league} record: ${rec.label.toLowerCase()}</p><p class="h-rec-val num">${valueText(rec.row.value, rec.part)}</p><p class="h-rec-who">${rec.row.name}${rec.row.season ? ', ' + rec.row.season : ''}</p>
      <span class="h-go">All records ${ARROW}</span></a>` : ''}
  </div>`;
}

function lastGames(keys, schedules, day) {
  return keys.flatMap((k, i) => (schedules[i]?.games || [])
    .filter((g) => g.day === day && g.status === 'final' && g.home_score != null)
    .map((g) => ({ ...g, league: k, margin: Math.abs(g.home_score - g.away_score) })));
}

function meter(universe, home) {
  const bar = document.getElementById('sim-meter');
  const start = new Date(home.ran_at).getTime();
  const end = new Date(universe.next_sim_at).getTime();
  if (!bar || !(end > start)) return;
  const tick = () => { bar.style.transform = 'scaleX(' + Math.min(1, Math.max(0, (Date.now() - start) / (end - start))).toFixed(4) + ')'; };
  tick();
  setInterval(tick, 30000);
}

runPage(app, async () => {
  const minePending = mine();
  if (!(await hasUniverse())) {
    const [got, signed] = await Promise.all([minePending, signedIn()]);
    mount(app, pregame(got, signed));
    return;
  }
  const [{ universe, teams }, home, index] = await Promise.all([loadUniverse(), getJson('home.json'), getJson('players/index.json')]);
  const keys = universe.leagues.map((l) => l.key);
  const soft = (p) => getJson(p).catch(() => null);
  const [standings, leaders, schedules, draft, records, got] = await Promise.all([
    Promise.all(keys.map((k) => getJson('leagues/' + k + '/standings.json'))),
    Promise.all(keys.map((k) => soft('leagues/' + k + '/leaders.json'))),
    Promise.all(keys.map((k) => soft('leagues/' + k + '/schedule.json'))),
    soft('draft.json'), soft('records.json'), minePending,
  ]);
  const byId = Object.fromEntries(index.players.map((p) => [p.id, p]));
  const friendTeams = new Set(index.players.filter((p) => p.friend).map((p) => p.team));
  const games = lastGames(keys, schedules, home.day);

  mount(app, html`
    <div class="h-top">
      ${hero(universe, home, games)}
      ${got ? youCard(got, index, teams, home) : joinCard()}
    </div>
    ${scores(games, teams, home.day)}
    <div class="h-mid">${friendsCard(home, teams, byId)}${performers(home, teams)}</div>
    <div class="h-row h-row-lg" id="standings"><h2 class="h-h">Standings</h2><div id="league-pick"></div></div>
    <div class="h-leagues" id="league-grid">${universe.leagues.map((l, i) => leagueCard(l, standings[i], leaders[i], teams, friendTeams, i))}</div>
    <div class="h-bottom">${news(home)}${teasers(draft, records, index.players)}</div>
  `);

  startCountdown(document.getElementById('clock'), universe.next_sim_at);
  meter(universe, home);
  app.querySelector('[data-find]')?.addEventListener('click', () => openSearch());
  const grid = document.getElementById('league-grid');
  renderTabs(document.getElementById('league-pick'), keys.map((k) => ({ id: k, label: LEVELS[k] || k, className: 'lv-' + k })), keys[0],
    (id) => { grid.dataset.show = id; }, { label: 'League', panelId: 'league-grid' });
  app.querySelectorAll('[data-avatar]').forEach((slot) => {
    const player = byId[slot.dataset.avatar];
    whenNear(slot, () => mountAvatar(slot, player?.avatar, { size: 44, color: teams[player?.team]?.color, name: '' }));
  });
  if (got) {
    const p = got.me.player;
    const { renderAvatar } = await import('./join/avatar.js?v=761ba1e1e9');
    renderAvatar(document.getElementById('you-avatar'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 72, { crop: 'bust', label: p.first_name + ' ' + p.last_name });
  }
});
