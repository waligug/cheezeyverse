import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=4887853df1';
import { afterPaint, html, mount, raw, runPage, whenNear } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=3201227ae6';
import { LEVELS, levelBadge, teamName } from './lib/format.js?v=017155518b';
import { faceOf, kitFor, mountAvatar, stashPeek, warmAvatars } from './lib/avatar-slot.js?v=ab74a8b180';
import { friendsOnly, mountFriendToggle } from './lib/friend-filter.js?v=c4db9f2922';

const app = document.getElementById('app');
initShell('players.html');
warmAvatars();
const LIMIT = 60;
const SEARCH_ICO = raw('<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>');

function parseStats(line) {
  const out = [];
  for (const m of String(line || '').matchAll(/([\d.]+)\s*([a-z]+)/gi)) {
    out.push([m[2].toLowerCase(), m[1]]);
  }
  return out;
}

const statsHtml = (stats) => stats.map(([k, v], i) => html`${i ? ' ' : ''}<b class="num">${v}</b> ${k}`);
const CHEV = raw('<svg class="ico plr-go" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>');

// The game line starts as "Last game" and gains the score, opponent and minutes once the schedule arrives, on the same line.
function gameText(g, teams) {
  if (!g) return null;
  const won = g.tm > g.op;
  return { res: (won ? 'W ' : 'L ') + g.tm + '-' + g.op, cls: won ? 'w' : 'l', rest: (g.home ? 'vs ' : 'at ') + (teams?.[g.opp]?.abbrev || g.opp) + (g.min != null ? ' · ' + g.min + ' min' : '') };
}

function gameLine(e, g, teams) {
  if (e.dnp) return html`<span class="plr-game"><i class="plr-res">Last game</i><span class="plr-rest">Did not play</span></span>`;
  const t = gameText(g, teams);
  return html`<span class="plr-game" data-game>${t ? html`<i class="plr-res ${t.cls}">${t.res}</i><span class="plr-rest">${t.rest}</span>` : html`<i class="plr-res">Last game</i>`}</span>`;
}

function card(p, teams, only, last, games) {
  const color = teams[p.team]?.color || '';
  const stats = parseStats(p.line);
  const e = p.friend ? last.get(p.id) : null;
  const night = e && e.window === 'last_game' ? e : null;
  const tonight = night && !night.dnp ? parseStats(night.line) : [];
  return html`<a class="plr lv-${p.level} ${p.friend ? 'is-friend' : ''}" href="player.html?id=${encodeURIComponent(p.id)}" data-id="${p.id}" style="${color ? '--team:' + color : ''}">
    <span class="plr-av" data-avatar="${p.id}" data-initial="${p.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('')}"></span>
    <span class="plr-main">
      <span class="plr-top"><b class="plr-name">${p.name}</b>${!only && p.friend ? html`<img class="plr-cheese" src="img/logo.svg" width="16" height="16" alt="Friend" title="Friend">` : ''}${levelBadge(p.level)}</span>
      <span class="plr-sub">${p.pos} · ${teamName(teams, p.team)}</span>
      ${night ? gameLine(night, games.get(p.id), teams) : ''}
      ${tonight.length ? html`<span class="plr-line">${statsHtml(tonight)}</span>` : ''}
      ${stats.length ? html`<span class="plr-avg">${night ? 'Season ' : 'Season average '}${statsHtml(stats)}</span>`
        : html`<span class="plr-avg">${!p.line || /^no games/i.test(p.line) ? 'No games yet this season' : p.line}</span>`}
    </span>${CHEV}
  </a>`;
}

runPage(app, async () => {
  const [{ teams }, index, home] = await Promise.all([loadUniverse(), getJson('players/index.json'), getJson('home.json').catch(() => null)]);
  const last = new Map((home?.friends || []).map((e) => [e.player_id, e]));
  const games = new Map();
  const byId = new Map(index.players.map((p) => [p.id, p]));
  const all = [...index.players].sort((a, b) => Number(b.friend) - Number(a.friend) || a.name.localeCompare(b.name));
  const hasFriends = all.some((p) => p.friend);
  const showFriends = () => hasFriends && friendsOnly(undefined, true);
  mount(app, html`
    <div class="page-head"><h1>Players</h1><p>Tap anyone for their full card.</p></div>
    <div class="pl-toolbar">
      <div class="ff-bar" id="ff"></div>
      <form class="pl-filters" role="search" onsubmit="return false">
        <label class="pl-search">${SEARCH_ICO}<span class="sr-only">Search by name or team</span>
          <input type="search" id="q" value="${param('q')}" placeholder="Search player or team..."></label>
        <label class="pl-level"><span class="sr-only">League</span><select id="level" aria-label="League"><option value="">All leagues</option>
          ${Object.entries(LEVELS).map(([k, v]) => html`<option value="${k}" ${param('level') === k ? 'selected' : ''}>${v}</option>`)}</select></label>
      </form>
    </div>
    <p class="count-line" id="count" role="status"></p>
    <div class="player-grid plr-list" id="results"></div>`);

  const draw = () => {
    const q = document.getElementById('q').value.trim().toLowerCase();
    const level = document.getElementById('level').value;
    const only = showFriends();
    setParams({ q, level, friends: only || !hasFriends ? '' : '0' });
    const found = all.filter((p) => (!level || p.level === level) && (!only || p.friend)
      && (!q || (p.name + ' ' + teamName(teams, p.team)).toLowerCase().includes(q)));
    const shown = found.slice(0, LIMIT);
    document.getElementById('count').textContent = found.length + ' ' + (only ? 'friend' : 'player') + (found.length === 1 ? '' : 's')
      + (found.length > LIMIT ? ', showing the first ' + LIMIT : '');
    const results = document.getElementById('results');
    const none = !all.length ? 'No season data here yet. Your player is safe. The list fills in after the next sim.'
      : only && !q && !level ? 'No friends here yet. Invite someone to make a player.' : only ? 'No friends match. Switch to Everyone to search all players.'
        : q ? 'No one matches. Try fewer letters.' : 'No players in this league yet.';
    mount(results, shown.length ? shown.map((p) => card(p, teams, only, last, games)) : html`<div class="panel empty" style="grid-column:1/-1">${none}</div>`);
    results.querySelectorAll('[data-avatar]').forEach((slot, idx) => {
      const p = byId.get(slot.dataset.avatar);
      const paint = () => { if (slot.isConnected) mountAvatar(slot, p.avatar, { size: 56, name: p.name, seed: p.id, extra: kitFor(p, teams) }); };
      if (idx < 12) paint();
      else whenNear(slot, paint);
    });
    fillGames(shown);
  };

  // Score, opponent and minutes for last night come from the schedule and box score, after the list is on screen.
  let recent = null;
  const fillGames = (shown) => {
    const want = home ? shown.filter((p) => p.friend && !games.has(p.id) && last.get(p.id)?.window === 'last_game' && !last.get(p.id).dnp) : [];
    if (!want.length) return;
    recent ||= import('./stats/recent.js?v=6659716c7b');
    recent.then(({ dayGame }) => Promise.all(want.map(async (p) => {
      const g = await dayGame(p, home, getJson).catch(() => null);
      games.set(p.id, g);
      const slot = document.querySelector('.plr[data-id="' + p.id + '"] [data-game]');
      const t = gameText(g, teams);
      if (slot && t) mount(slot, html`<i class="plr-res ${t.cls}">${t.res}</i><span class="plr-rest">${t.rest}</span>`);
    }))).catch(() => {});
  };
  document.getElementById('results').addEventListener('click', (e) => {
    const tile = e.target.closest('.plr');
    const p = tile && byId.get(tile.dataset.id);
    if (!p) return;
    const plain = !(e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey);
    const e2 = last.get(p.id);
    const g = games.get(p.id);
    stashPeek(p.id, { name: p.name, team: p.team, level: p.level, pos: p.pos, friend: p.friend, avatar: p.avatar, kit: kitFor(p, teams),
      teamName: teamName(teams, p.team), face: faceOf(tile), last: e2 && e2.window === 'last_game' ? (e2.dnp ? 'Did not play' : e2.line) : '', day: home?.day,
      game: g || null, oppName: g && teams[g.opp] ? teams[g.opp].city + ' ' + teams[g.opp].nickname : '' });
    if (!plain) return;
    // Paint the pressed row before leaving: a page that is navigating away stops repainting.
    e.preventDefault();
    tile.classList.add('is-opening');
    tile.setAttribute('aria-busy', 'true');
    const sub = tile.querySelector('.plr-sub');
    if (sub) { sub.dataset.was = sub.textContent; sub.textContent = 'Opening ' + p.name + '\u2026'; }
    afterPaint(() => location.assign(tile.href));
  });
  addEventListener('pageshow', () => app.querySelectorAll('.plr.is-opening').forEach((el) => {
    el.classList.remove('is-opening');
    el.removeAttribute('aria-busy');
    const sub = el.querySelector('.plr-sub[data-was]');
    if (sub) { sub.textContent = sub.dataset.was; delete sub.dataset.was; }
  }));
  mountFriendToggle(document.getElementById('ff'), draw, { fallback: hasFriends });
  let pending = 0;
  app.querySelector('form').addEventListener('input', () => {
    cancelAnimationFrame(pending);
    pending = requestAnimationFrame(draw);
  });
  draw();
}, { empty: 'The player list fills in after the first sim.' });
