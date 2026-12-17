import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=4887853df1';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=f1078e2427';
import { initShell } from './lib/shell.js?v=b6cd1e1f26';
import { renderTabs } from './lib/tabs.js?v=c41c697b3b';
import { LEVELS, honor, oneDecimal, teamAbbr, teamHref } from './lib/format.js?v=017155518b';
import { mountSprite } from './lib/avatar-slot.js?v=ab74a8b180';
import { friendsOnly, mountFriendToggle } from './lib/friend-filter.js?v=c4db9f2922';
import { PARTS, TOP, boardRows, cutLine, defaultLeague, isFriendRow, leaguesOf, seasonRule, valueText } from './stats/records.js?v=5712d20be7';

const app = document.getElementById('app');
initShell('records.html');

let avatars = {};
let playerColors = {};
let teams = {};
let friendIds = new Set();
let friendListFailed = false;
let levelOf = {};
const VIEWS = { career: 'career', season: 'season', game: 'game', hof: 'hof' };
const ARCHIVE = 'archive/v1/index.html';

function nameCell(r) {
  if (!r.player_id) return html`<span class="rb-name plain">${r.name}</span>`;
  return html`<a class="rb-name" href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}</a>`;
}

function paintAvatars(root, eager = 12) {
  root.querySelectorAll('[data-av]').forEach((node, idx) => {
    const draw = () => {
      if (!node.isConnected) return;
      const id = node.dataset.av;
      const color = playerColors[id];
      mountSprite(node, avatars[id] || null, {
        size: Number(node.dataset.size) || 64,
        crop: node.dataset.crop || 'bust',
        seed: node.dataset.seed || id,
        name: node.dataset.name || '',
        extra: color ? { jersey_color: color } : {},
      });
    };
    if (idx < eager) draw();
    else whenNear(node, draw);
  });
}

function shortSpan(span) {
  const m = /^(\d{4})-(\d{4})$/.exec(String(span || ''));
  if (!m) return span || '';
  return m[1].slice(0, 2) === m[2].slice(0, 2) ? m[1] + '-' + m[2].slice(2) : span;
}

function meta(r, part, live = false) {
  if (part === 'career') return html`${shortSpan(r.span)} <span class="dotsep"></span> ${r.gp}g`;
  if (part === 'season') {
    return html`${r.season}${r.team ? html` <span class="dotsep"></span> ${teamAbbr(teams, r.team)}` : ''} <span class="dotsep"></span> ${r.gp}g${live && r.live ? html` <span class="rb-live">Live</span>` : ''}`;
  }
  return html`${r.season} <span class="dotsep"></span> Day ${r.day}${r.opp ? html` vs ${teamAbbr(teams, r.opp)}` : ''}`;
}

function compactMeta(r, part, live = false) {
  if (part === 'career') return html`${r.gp}g`;
  if (part === 'season') return html`${r.team ? teamAbbr(teams, r.team) : r.season}${live && r.live ? html` <span class="rb-live">Live</span>` : ''}`;
  return html`Day ${r.day}${r.opp ? html` vs ${teamAbbr(teams, r.opp)}` : ''}`;
}

function rankLabel(r, ties) {
  return (ties.get(r.rank) > 1 ? 'T' : '') + r.rank;
}

function chaseTag(r, table, part) {
  if (r.rank === 1) return { cls: 'is-rec', text: 'Record holder' };
  if (r.rank <= TOP) return { cls: 'is-top', text: '#' + r.rank + ' all-time' };
  const line = cutLine(table);
  if (line != null) {
    const gap = line - r.value;
    if (gap > 0) {
      const amt = part === 'season' ? gap.toFixed(1) : String(Math.round(gap));
      return { cls: 'is-chase', text: amt + ' from Top 10' };
    }
  }
  const top = (table.rows || [])[0]?.value || 0;
  if (top > 0) return { cls: 'is-chase', text: Math.round((r.value / top) * 100) + '% of record' };
  return null;
}

function rowHtml(r, part, top, ties, live) {
  const friend = isFriendRow(r, friendIds);
  const medal = r.rank <= 3 ? 'medal m' + r.rank : '';
  const width = top > 0 ? Math.max(4, (r.value / top) * 100) : 0;
  return html`<li class="${medal} ${friend ? 'is-friend' : ''}">
    <span class="rb-rank">${rankLabel(r, ties)}</span>
    <span class="rb-who"><span class="rb-who-top">${nameCell(r)}${friend ? html`<span class="badge friend rb-fbadge">Friend</span>` : ''}</span>
      <span class="rb-meta">${meta(r, part, live)}</span></span>
    <b class="rb-val">${valueText(r.value, part)}</b>
    <span class="rb-bar" style="--w:${width.toFixed(1)}%" aria-hidden="true"></span>
  </li>`;
}

function friendRowHtml(r, idx, part, top, live, leadRank) {
  const width = top > 0 ? Math.max(4, Math.min(100, (r.value / top) * 100)) : 0;
  const tiedFirst = r.rank === 1;
  const label = tiedFirst && leadRank === 1 ? 'T1' : String(idx + 1);
  const chip = tiedFirst ? html` <span class="rb-chip is-rec">Shared record</span>`
    : r.rank <= TOP ? html` <span class="rb-chip is-top">#${r.rank} all-time</span>` : '';
  return html`<li class="rb-frow">
    <span class="rb-frank" title="Rank #${r.rank} in league">${label}</span>
    <span class="rb-fwho">${nameCell(r)}
      <span class="rb-fsub">${compactMeta(r, part, live)}${chip}</span>
    </span>
    <b class="rb-val">${valueText(r.value, part)}</b>
    <span class="rb-bar ${tiedFirst ? 'is-gold' : ''}" style="--w:${width.toFixed(1)}%" aria-hidden="true"></span>
  </li>`;
}

function friendBoard(table, part, i) {
  const rows = boardRows(table, { friends: true, friendIds });
  const lead = (table.rows || [])[0];
  const top = lead?.value || 0;
  const id = 'rb-' + part + '-' + table.key;
  const live = new Set((table.rows || []).map((r) => r.season)).size > 1;
  let body;
  if (!lead) body = html`<p class="rb-none">${part === 'season' ? 'Nobody has played enough games yet.' : 'Nobody on this board yet.'}</p>`;
  else if (!rows.length) body = html`<p class="rb-none">No friends here yet. Record is <b>${valueText(lead.value, part)}</b>.</p>`;
  else {
    const best = rows[0];
    const rest = rows.slice(1);
    const pct = top > 0 ? Math.max(4, Math.min(100, (best.value / top) * 100)) : 0;
    const tiedLead = (table.rows || []).filter((r) => r.rank === 1).length > 1;
    const chase = best.rank === 1 && tiedLead ? { cls: 'is-rec', text: 'Shared record' } : chaseTag(best, table, part);
    const toRec = top > best.value ? (part === 'season' ? (top - best.value).toFixed(1) : Math.round(top - best.value).toLocaleString()) + ' off record' : (tiedLead ? 'Tied for record' : 'League record');
    body = html`
      <div class="rb-flead ${best.rank <= TOP ? 'in-top' : ''}">
        <span class="rb-av rb-fav" data-av="${best.player_id || ''}" data-size="52" data-seed="${best.name}" data-name="${best.name}"></span>
        <div class="rb-flead-main">
          <div class="rb-flead-top">${nameCell(best)}${chase ? html`<span class="rb-chip ${chase.cls}">${chase.text}</span>` : ''}</div>
          <div class="rb-flead-meta"><span>${meta(best, part, live)}</span><span class="rb-off">${toRec}</span></div>
          <div class="rb-meter ${best.rank <= TOP ? 'is-gold' : ''}" aria-hidden="true"><span style="width:${pct.toFixed(1)}%"></span></div>
        </div>
        <b class="rb-fbig">${valueText(best.value, part)}</b>
      </div>
      ${rest.length ? html`<ol class="rb-flist" start="2">${rest.map((r, k) => friendRowHtml(r, k + 1, part, top, live, best.rank))}</ol>` : ''}`;
  }
  return html`<section class="panel rb rb-friends" style="--i:${i}" aria-labelledby="${id}">
    <div class="rb-head">
      <h2 id="${id}">${table.label}</h2>
      ${lead ? html`<span class="rb-bench">Record <b>${valueText(lead.value, part)}</b> <span class="rb-bench-by">by ${nameCell(lead)}</span></span>` : ''}
    </div>${body}</section>`;
}

function board(table, part, i, only) {
  if (only) return friendBoard(table, part, i);
  const rows = boardRows(table, { friends: false, friendIds });
  const lead = (table.rows || [])[0];
  const top = lead?.value || 0;
  const ties = new Map();
  for (const r of table.rows || []) ties.set(r.rank, (ties.get(r.rank) || 0) + 1);
  const id = 'rb-' + part + '-' + table.key;
  const live = new Set((table.rows || []).map((r) => r.season)).size > 1;
  const rest = rows.slice(1, TOP);
  const tied = rows.length - TOP;
  let body;
  if (!lead) body = html`<p class="rb-none">${part === 'season' ? 'Nobody has played enough games yet.' : 'Nobody on this board yet.'}</p>`;
  else {
    body = html`
      <div class="rb-hold ${isFriendRow(lead, friendIds) ? 'is-friend' : ''}">
        <span class="rb-av" data-av="${lead.player_id || ''}" data-size="56" data-seed="${lead.name}" data-name="${lead.name}"></span>
        <span class="rb-hold-who"><span class="rb-crown">${ties.get(1) > 1 ? 'Shared record' : 'Record'}</span>${nameCell(lead)}<span class="rb-meta">${meta(lead, part, live)}</span></span>
        <b class="rb-big">${valueText(lead.value, part)}</b>
      </div>
      ${rest.length ? html`<ol class="rb-list">${rest.map((r) => rowHtml(r, part, top, ties, live))}</ol>` : ''}
      ${tied > 0 ? html`<p class="rb-tied">Plus ${tied} more tied inside the top 10.</p>` : ''}
      ${rest.length > 4 ? html`<button type="button" class="rb-more" aria-expanded="false" data-n="${rest.length + 1}">Show 6–${rest.length + 1}</button>` : ''}`;
  }
  return html`<section class="panel rb" style="--i:${i}" aria-labelledby="${id}">
    <div class="rb-head"><h2 id="${id}">${table.label}</h2></div>${body}</section>`;
}

// "Prep career, 2023 to 2025": friends who know someone from another level see why they are here.
function whenText(r, part, lv) {
  if (part === 'career') return lv + ' career' + (r.from ? ', ' + r.from + (r.to && r.to !== r.from ? ' to ' + r.to : '') : r.span ? ', ' + r.span : '');
  if (part === 'season') return lv + ' season, ' + r.season;
  return lv + ' game, ' + r.season + (r.day ? ' day ' + r.day : '');
}

function spotlight(tables, part, lv) {
  const picks = [];
  for (const t of tables) {
    const lead = (t.rows || [])[0];
    const rows = boardRows(t, { friends: true, friendIds });
    if (!lead || !rows.length) continue;
    const best = rows[0];
    const pct = lead.value > 0 ? best.value / lead.value : 0;
    const score = (best.rank === 1 ? 10 : best.rank <= TOP ? 5 - best.rank * 0.2 : 0) + pct;
    picks.push({ table: t, lead, best, pct, score });
  }
  picks.sort((a, b) => b.score - a.score);
  const top3 = picks.slice(0, 3);
  if (!top3.length) return '';
  return html`${top3.length > 1 ? html`<p class="rail-hint" aria-hidden="true">${top3.length} closest chases<span>Swipe</span></p>` : ''}<section class="rb-spot" aria-label="Closest friend chases">
    ${top3.map(({ table, lead, best, pct }) => {
      const chase = chaseTag(best, table, part);
      const w = Math.max(5, Math.min(100, pct * 100));
      return html`<a class="rb-spot-card" href="${best.player_id ? 'player.html?id=' + encodeURIComponent(best.player_id) : '#rb-' + part + '-' + table.key}">
        <span class="rb-av rb-spot-av" data-av="${best.player_id || ''}" data-size="52" data-seed="${best.name}" data-name="${best.name}"></span>
        <div class="rb-spot-body">
          <div class="rb-spot-cat"><span>${table.label}</span>${chase ? html`<span class="rb-chip ${chase.cls}">${chase.text}</span>` : ''}</div>
          <div class="rb-spot-row"><strong class="rb-spot-name">${best.name}</strong><b class="rb-spot-val">${valueText(best.value, part)}</b></div>
          <span class="rb-when">${whenText(best, part, lv)}</span>
          <div class="rb-spot-bar">
            <div class="rb-meter ${best.rank <= TOP ? 'is-gold' : ''}" aria-hidden="true"><span style="width:${w.toFixed(1)}%"></span></div>
            <span class="rb-spot-rec">Record ${valueText(lead.value, part)}</span>
          </div>
        </div>
      </a>`;
    })}
  </section>`;
}

const UNIT = { pts: 'point', reb: 'rebound', ast: 'assist', stl: 'steal', blk: 'block', tpm: 'three' };
const KIND = { career: 'career', season: 'single-season', game: 'one-game' };

function closestChase(tables, part) {
  let best = null;
  for (const t of tables) {
    const lead = (t.rows || [])[0];
    if (!lead || !(lead.value > 0)) continue;
    for (const r of boardRows(t, { friends: true, friendIds })) {
      const gap = lead.value - r.value;
      if (gap <= 0) continue;
      const rel = gap / lead.value;
      if (!best || rel < best.rel) best = { table: t, lead, row: r, gap, rel };
    }
  }
  return best;
}

// A chase is live only while it can still move: a career at the level they play now, or this season.
function stillOn(r, part, key) {
  if (part === 'career') return !levelOf[r.player_id] || levelOf[r.player_id] === key;
  return part === 'season' && !!r.live;
}

function chaseVerb(r, part, key) {
  if (stillOn(r, part, key)) return 'is';
  return part === 'game' ? 'came' : 'finished';
}

function chaseLine(tables, part, lv, key) {
  const c = closestChase(tables, part);
  const holders = (t) => (t.rows || []).filter((r) => r.rank === 1);
  const held = tables.find((t) => holders(t).length <= 2 && holders(t).some((r) => isFriendRow(r, friendIds)));
  if (held && (!c || c.rel > 0.1)) {
    const r = holders(held).find((x) => isFriendRow(x, friendIds));
    const shared = holders(held).length > 1;
    return html`<a class="rb-chase is-held" href="#rb-${part}-${held.key}">
      <span class="rb-av" data-av="${r.player_id || ''}" data-size="44" data-seed="${r.name}" data-name="${r.name}"></span>
      <span><span class="rb-when">${whenText(r, part, lv)}</span><b>${r.name}</b> ${shared ? 'shares' : 'holds'} the ${KIND[part]} ${held.label.toLowerCase()} record. <small>${valueText(r.value, part)}. See the board</small></span></a>`;
  }
  if (!c) return '';
  const { table, lead, row, gap } = c;
  const amount = part === 'season' ? gap.toFixed(1) : Math.round(gap).toLocaleString();
  const unit = UNIT[table.key] ? UNIT[table.key] + (amount === '1' ? '' : 's') + (part === 'season' ? ' per game' : '') : '';
  return html`<a class="rb-chase" href="#rb-${part}-${table.key}">
    <span class="rb-av" data-av="${row.player_id || ''}" data-size="44" data-seed="${row.name}" data-name="${row.name}"></span>
    <span><span class="rb-when">${whenText(row, part, lv)}</span><b>${row.name}</b> ${chaseVerb(row, part, key)} ${unit ? amount + ' ' + unit + ' ' + (stillOn(row, part, key) ? 'away from' : 'short of') + ' the ' + KIND[part] : amount + ' off the ' + KIND[part] + ' ' + table.label.toLowerCase()} record.
      <small>${valueText(row.value, part)} vs ${valueText(lead.value, part)} by ${lead.name}. See the board</small></span></a>`;
}

function intro(league, part) {
  const r = league.rules || {};
  const when = r.final ? 'final' : r.played ? r.played + ' of ' + r.length + ' games played' : 'not started';
  const note = {
    career: html`Totals from every v2 season in ${LEVELS[league.key] || league.name}. Older history is in the <a href="${ARCHIVE}">v1 archive</a>.`,
    season: html`${seasonRule(r)}${r.final ? '' : ' Marks from this season can still move.'}`,
    game: html`Regular-season games only. Each player's best game is listed once.`,
  }[part];
  return html`<div class="rb-intro lv-${league.key}">
    <p class="rb-kicker"><span class="rb-dot"></span><b>${league.name}</b><span>${league.season} season · ${when}</span></p>
    <p class="rb-note">${note}</p></div>`;
}

function leagueView(view, league, part, only, leagues, go) {
  const tables = league[PARTS[part].key] || [];
  if (only && !tables.some((t) => boardRows(t, { friends: true, friendIds }).length)) {
    const elsewhere = leagues.filter((l) => l.key !== league.key && (l[PARTS[part].key] || []).some((t) => boardRows(t, { friends: true, friendIds }).length));
    mount(view, html`${intro(league, part)}<div class="panel empty rb-empty"><p>${friendListFailed ? 'Your friend list did not load, so we cannot pick out friends right now. Your player is safe.' : 'None of your friends are on the ' + (LEVELS[league.key] || league.name) + ' boards yet.'}</p>
      ${elsewhere.length ? html`<p class="rb-go">${elsewhere.map((l) => html`<button type="button" class="btn small ghost" data-go="${l.key}">See ${LEVELS[l.key] || l.name}</button>`)}</p>` : ''}</div>`);
    view.onclick = (e) => { const b = e.target.closest('[data-go]'); if (b) go(b.dataset.go); };
    return;
  }
  const lv = LEVELS[league.key] || league.name;
  mount(view, html`${only ? '' : chaseLine(tables, part, lv, league.key)}${intro(league, part)}${only ? spotlight(tables, part, lv) : ''}<div class="rb-grid">${tables.map((t, i) => board(t, part, i, only))}</div>`);
  paintAvatars(view, 12);
  view.onclick = (e) => {
    const chase = e.target.closest('.rb-chase');
    if (chase) {
      const card = document.getElementById(chase.hash.slice(1))?.closest('.rb');
      const btn = card?.querySelector('.rb-more[aria-expanded="false"]');
      if (btn) btn.click();
      return;
    }
    const more = e.target.closest('.rb-more');
    if (!more) return;
    const card = more.closest('.rb');
    const open = card.classList.toggle('all');
    more.setAttribute('aria-expanded', open);
    more.textContent = open ? 'Show top 5' : 'Show 6–' + more.dataset.n;
  };
}

function teamDots(list) {
  return (list || []).map((id) => {
    const t = teams[id];
    return t ? html`<a class="pl-team" href="${teamHref(id, t.league)}" style="--c:${t.color}" title="${t.city} ${t.nickname}">${t.abbrev}</a>`
      : html`<span class="pl-team" style="--c:var(--ink-3)">${id}</span>`;
  });
}

function plaque(m, i) {
  const c = m.career || {};
  const line = [['PTS', c.pts], ['REB', c.reb], ['AST', c.ast]].filter(([, v]) => v != null);
  const teamNames = (m.teams || []).map((id) => (teams[id] ? html`<a class="tlink" href="${teamHref(id, teams[id].league)}" tabindex="-1">${teams[id].city} ${teams[id].nickname}</a>` : id));
  return html`<article class="plaque" style="--i:${i}">
    <div class="plaque-inner">
      <div class="face front">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <div class="pl-stage"><span class="pl-av" data-av="${m.player_id || 'hof:' + m.name}" data-seed="${m.name}" data-name="${m.name}"></span></div>
        <h3>${m.name}</h3>
        <p class="pl-meta">${[m.pos, m.years].filter(Boolean).join(' · ')}</p>
        ${m.teams?.length ? html`<div class="pl-teams">${teamDots(m.teams)}</div>` : ''}
        ${line.length ? html`<dl class="pl-line">${line.map(([k, v]) => html`<div><dt>${k}</dt><dd>${oneDecimal(v)}</dd></div>`)}</dl>` : ''}
        ${m.honors?.length ? html`<ul class="pl-honors">${m.honors.slice(0, 3).map((h) => html`<li>${honor(h)}</li>`)}</ul>` : ''}
        <button type="button" class="flip" aria-expanded="false">Read the story</button>
      </div>
      <div class="face back" aria-hidden="true">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <p class="pl-quote">${m.blurb}</p>
        ${c.gp ? html`<p class="pl-sum">${m.name} played ${c.gp} games${m.years ? ' from ' + m.years.replace('-', ' to ') : ''}${c.pts != null ? html`, averaging ${oneDecimal(c.pts)} points, ${oneDecimal(c.reb)} rebounds and ${oneDecimal(c.ast)} assists` : ''}.</p>` : ''}
        ${teamNames.length ? html`<ol class="pl-path">${teamNames.map((n, k) => html`<li class="lv-${['prep', 'college', 'pro'][k] || 'pro'}">${n}</li>`)}</ol>` : ''}
        <div class="pl-actions">
          ${m.player_id ? html`<a class="btn small" href="player.html?id=${encodeURIComponent(m.player_id)}" tabindex="-1">Player page</a>` : ''}
          <button type="button" class="flip back-btn" tabindex="-1">Back</button>
        </div>
      </div>
    </div>
  </article>`;
}

function hallOfFame(view, records) {
  const list = [...records.hall_of_fame].sort((a, b) => b.class - a.class);
  if (!list.length) {
    mount(view, html`<div class="panel empty">No one has been inducted yet. The first class is coming.</div>`);
    return;
  }
  mount(view, html`<div class="hof-head"><p><b>${list.length}</b> legends enshrined. Tap a plaque to read their story, then tap anywhere to flip it back.</p></div>
    <div class="hof-grid">${list.map(plaque)}</div>`);
  for (const m of list) if (m.avatar) avatars[m.player_id || 'hof:' + m.name] ||= m.avatar;
  paintAvatars(view);
  view.onclick = (e) => {
    const card = e.target.closest('.plaque');
    if (!card || e.target.closest('a')) return;
    const wasOpen = card.classList.contains('flipped');
    closePlaques(card);
    setFlip(card, !wasOpen);
  };
}

function setFlip(card, open, focus = true) {
  card.classList.toggle('flipped', open);
  card.querySelector('.front .flip').setAttribute('aria-expanded', open);
  card.querySelector('.back').setAttribute('aria-hidden', !open);
  card.querySelector('.front').toggleAttribute('inert', open);
  card.querySelectorAll('.back a, .back button').forEach((el) => { el.tabIndex = open ? 0 : -1; });
  if (focus) (open ? card.querySelector('.back-btn') : card.querySelector('.front .flip')).focus({ preventScroll: true });
}

function closePlaques(except, focus = false) {
  document.querySelectorAll('.plaque.flipped').forEach((card) => { if (card !== except) setFlip(card, false, focus); });
}

document.addEventListener('pointerdown', (e) => {
  if (!e.target.closest('.plaque') && !e.target.closest('.tabs, [role="tablist"]')) closePlaques();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePlaques(null, true);
});

runPage(app, async () => {
  const [records, universe, index] = await Promise.all([getJson('records.json'), loadUniverse(), getJson('players/index.json').catch(() => ({ players: [], failed: true }))]);
  teams = universe.teams;
  const players = index.players || [];
  avatars = Object.fromEntries(players.filter((p) => p.avatar).map((p) => [p.id, p.avatar]));
  playerColors = Object.fromEntries(players.filter((p) => p.team && teams[p.team]?.color).map((p) => [p.id, teams[p.team].color]));
  friendIds = new Set(players.filter((p) => p.friend).map((p) => p.id));
  levelOf = Object.fromEntries(players.map((p) => [p.id, p.level]));
  friendListFailed = Boolean(index.failed);
  const leagues = leaguesOf(records);
  let forced = { 0: false, 1: true }[param('friends')];
  const only = () => forced ?? friendsOnly(undefined, friendIds.size > 0);
  const state = { league: defaultLeague(leagues, players, param('league')), tab: VIEWS[param('tab')] || (leagues.length ? 'career' : 'hof') };

  mount(app, html`<div class="page-head"><h1>Records</h1><p>The best marks in each league. Tap a name to open their card.</p></div>
    <div class="rec-controls">
      <div class="page-tabs"><div id="league-tabs"></div><div id="view-tabs"></div></div>
      <div class="ff-bar" id="rec-ff"></div>
    </div>
    <div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const bar = document.getElementById('rec-ff');
  const leagueTabs = document.getElementById('league-tabs');

  const show = () => {
    const hof = state.tab === 'hof';
    setParams({ league: hof ? '' : state.league, tab: state.tab === 'career' ? '' : state.tab, friends: hof ? '' : only() ? '1' : '0' });
    bar.hidden = hof;
    leagueTabs.hidden = hof;
    view.onclick = null;
    const league = leagues.find((l) => l.key === state.league);
    if (hof) return hallOfFame(view, records);
    if (!league) return mount(view, html`<div class="panel empty">Records start after the first night of games.</div>`);
    leagueView(view, league, state.tab, only(), leagues, pick);
  };
  const drawLeagues = (initial = false) => renderTabs(leagueTabs, leagues.map((l) => ({ id: l.key, label: LEVELS[l.key] || l.name, className: 'lv-' + l.key })),
    state.league, (id) => { state.league = id; show(); }, { label: 'League', panelId: 'view', initial });
  const pick = (key) => { state.league = key; drawLeagues(true); leagueTabs.querySelector('[aria-selected="true"]')?.focus(); };

  mountFriendToggle(bar, () => { forced = undefined; show(); }, { fallback: friendIds.size > 0 });
  bar.querySelectorAll('[data-ff]').forEach((b) => b.setAttribute('aria-checked', String((b.dataset.ff === 'friends') === only())));
  if (leagues.length) drawLeagues(false);
  else leagueTabs.hidden = true;
  const viewTabs = [...(leagues.length ? [{ id: 'career', label: 'Career' }, { id: 'season', label: 'Season' }, { id: 'game', label: 'One game' }] : []),
    { id: 'hof', label: 'Hall of Fame' }];
  renderTabs(document.getElementById('view-tabs'), viewTabs, state.tab, (id) => { state.tab = id; show(); }, { label: 'Record type', panelId: 'view', className: 'sub', initial: false });
  show();
}, { empty: 'Records start after the first night of games. The first one could be yours.' });
