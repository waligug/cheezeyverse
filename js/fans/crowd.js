import { html, mount } from '../lib/dom.js?v=f1078e2427';
import { pixelLevel } from '../lib/format.js?v=017155518b';
import { kitFor, mountSprite } from '../lib/avatar-slot.js?v=ab74a8b180';
import { crowdBoard, fanCount, fanRace, plotLines, signedCount } from './model.js?v=da44c21b66';
import { fullName, momentLines } from './view.js?v=a00e7f1e03';

const href = (p) => 'fans.html?player=' + encodeURIComponent(p.public_id);
const face = (p, size) => html`<span class="crowd-face" aria-hidden="true" data-face="${p.public_id}" data-size="${size}"></span>`;
const gain = (p) => p.last_gain == null ? '' : html`<span class="crowd-gain ${p.last_gain < 0 ? 'down' : ''}">${signedCount(p.last_gain)} last sim</span>`;

function chart(p, large = false, pending = false) {
  if (pending && p.points.length < 2) {
    return html`<div class="crowd-trend is-wait" role="status">${large ? html`<div><b>Fan growth</b>Loading history...</div>` : html`<span class="sr-only">Loading history</span>`}
      <span class="crowd-wait" style="aspect-ratio:${large ? '370 / 98' : '110 / 40'}"></span>${large ? html`<div aria-hidden="true">&nbsp;</div>` : ''}</div>`;
  }
  if (p.points.length < 2) return large ? html`<p class="muted">Growth appears after two sims.</p>` : '';
  const w = large ? 360 : 100;
  const h = large ? 88 : 30;
  const [line] = plotLines([p.points.map((pt) => pt.value)], w, h).lines;
  return html`<div class="crowd-trend">
    ${large ? html`<div><b>Fan growth</b>Last ${p.points.length} sims</div>` : ''}
    <svg viewBox="-5 -5 ${w + 10} ${h + 10}" role="img" aria-label="Fans over ${line.length} sims, ${p.points[0].value} to ${p.points.at(-1).value}">
      ${large ? html`<defs><linearGradient id="crowd-fill" x2="0" y2="1"><stop stop-color="#58b5ed" stop-opacity=".6"/><stop offset="1" stop-color="#58b5ed" stop-opacity=".03"/></linearGradient></defs>
        <polygon points="0,${h} ${line.join(' ')} ${w},${h}" fill="url(#crowd-fill)"/>` : ''}
      <polyline points="${line.join(' ')}"/>
      <circle cx="${w}" cy="${line.at(-1)[1]}" r="4" fill="currentColor"/>
    </svg>
    ${large ? html`<div><span>${fanCount(p.points[0].value)}</span><b>${fanCount(p.points.at(-1).value)}</b></div>` : ''}
  </div>`;
}

// One line, no buttons: Join and Sign in already sit in the header.
const nudge = () => html`<p>Who has the biggest crowd right now.</p>`;

function spotlight(p, pending) {
  return html`<section class="panel crowd-star">
    <a href="${href(p)}">${face(p, 124)}<div><span class="crowd-label">★ Crowd leader · #1</span>
      <h2>${fullName(p)}</h2><strong>${fanCount(p.fans)}</strong> fans
      ${gain(p)}</div></a>${chart(p, true, pending)}</section>`;
}

function warmup() {
  return html`<section class="panel crowd-warm"><div>
    <h2>Fan counts are warming up</h2>
    <p>Pick a friend to see their fan page. Once counting starts, follow the race and see which games brought in the crowd.</p></div>
    <svg viewBox="0 0 250 148" aria-hidden="true">
      <g fill="#ffc84a" stroke="#995307" stroke-linejoin="round" stroke-width="2">
        <path d="M35 22l5 12 13 1-10 9 3 13-11-7-12 7 3-13-10-9 14-1Z"/>
        <path d="M190 96l4 10 11 1-8 7 2 11-9-5-10 5 2-11-8-7 11-1Z"/>
      </g>
      <g transform="rotate(-18 120 70)" stroke="#123e6d" stroke-width="4" stroke-linejoin="round">
        <path d="M73 85h23l4 42q-10 6-21 0Z" fill="#f8ad27"/>
        <rect x="47" y="58" width="49" height="34" rx="12" fill="#5ab8f3"/>
        <path d="M86 57Q128 53 169 19v110Q126 96 86 93Z" fill="white"/>
        <path d="M88 80l65 13 13 31q-28-21-78-33Z" fill="#badff6" stroke="none"/>
        <ellipse cx="167" cy="74" rx="21" ry="56" fill="#ffc343"/>
        <ellipse cx="169" cy="74" rx="11" ry="40" fill="#17538d"/>
        <path d="M202 74h23m-26-18 17-10m-17 46 17 10" stroke-linecap="round" stroke-width="7"/>
      </g>
    </svg></section>`;
}

function friendRow(p, teams, cold, pending) {
  const team = teams[p.team];
  return html`<a class="crowd-row lv-${p.level}" href="${href(p)}">
    ${cold ? '' : html`<span class="fb-rank">${p.rank}</span>`}
    ${face(p, cold ? 96 : 52)}
    <div class="crowd-id"><b>${fullName(p)}</b>
      <div>${p.level ? pixelLevel(p.level) : ''} ${team?.city || p.team} ${p.jersey != null ? '#' + p.jersey : ''}</div></div>
    ${cold ? html`<span class="crowd-go">Fan page →</span>` : html`
      <div class="crowd-best">${p.best ? html`${p.best.text}<small>${p.best.label} · ${signedCount(p.best.gain)} fans</small>` :
        p.points.length ? html`<small>No big moment in the last ${p.points.length} ${p.points.length === 1 ? 'sim' : 'sims'}.</small>` : ''}</div>
      ${chart(p, false, pending)}<div class="crowd-total"><b>${fanCount(p.fans)}</b> fans${gain(p)}</div>`}
  </a>`;
}

const palette = ['#1066bd', '#c44c06', '#813ac9', '#00806b', '#c62665'];
function raceChart(race) {
  const { lines, percent, length } = race;
  const plot = plotLines(lines.map((l) => l.values), 360, 150);
  const format = (v) => percent ? fanCount(v) + '%' : signedCount(v);
  const color = (i) => palette[i] || 'hsl(' + (i * 137.5 % 360) + ' 65% 37%)';
  return html`<section class="panel crowd-race"><h2>Fan race</h2>
    <p class="muted">${percent ? 'Percent growth' : 'Fans gained'} over each player’s last ${length} sims</p>
    <svg viewBox="-49 -16 423 198" role="img" aria-label="Fan growth by player">
      ${[0, .5, 1].map((f) => html`<path d="M0 ${150*f}h360" stroke="var(--hair-2)" stroke-dasharray="4 3"/>
        <text x="-6" y="${150*f + 4}" text-anchor="end">${format(plot.high - f * (plot.high - plot.low))}</text>`)}
      ${plot.lines.map((line, i) => html`<g style="color:${color(i)}"><title>${fullName(lines[i].player)}</title>
        <polyline points="${line.join(' ')}"/><circle cx="360" cy="${line.at(-1)[1]}" r="4" fill="currentColor"/></g>`)}
      <text x="0" y="174">${length - 1} ${length === 2 ? 'sim' : 'sims'} ago</text><text x="360" y="174" text-anchor="end">Latest</text>
    </svg>
    <div>${lines.map(({ player, values }, i) => html`<a href="${href(player)}" style="--line:${color(i)}">${fullName(player)} <b>${format(values.at(-1))}</b></a>`)}</div>
  </section>`;
}

function recent(moments, state) {
  return html`<section class="panel crowd-feed"><h2>Recent big moments</h2>
    ${moments.map((m) => html`<div class="cf-row lv-${m.player.level}">${face(m.player, 38)}
      <div><a class="cf-who" href="${href(m.player)}">${fullName(m.player)}</a> <small>${m.when}</small>${momentLines(m, state.gameLogs?.get(m.player.public_id), state.teams, { boxes: state.boxes, pid: m.player.public_id })}</div>
      <strong>${signedCount(m.gain)}</strong></div>`)}
  </section>`;
}

export function showCrowd(app, state) {
  const { players, warming, moments } = crowdBoard(state.board, state.logs, state.level);
  const race = fanRace(players);
  const tabs = [['all', 'All'], ['prep', 'Prep'], ['college', 'College'], ['pro', 'Pro']];
  const lead = !warming && players.length ? players[0] : null;
  const rest = lead ? players.slice(1) : players;
  mount(app, html`<header class="page-head"><h1>Fans</h1>${nudge(state.auth || {}, state.mine || [])}</header>
    ${warming ? warmup() : lead ? spotlight(lead, state.historyPending) : ''}
    <section class="panel">
      <div class="panel-title crowd-head"><h2>${warming ? 'Meet the players' : lead ? 'Chasing the leader' : 'Most fans'}</h2>
      <div class="seg" role="group" aria-label="Level">${tabs.map(([k, label]) => html`<button type="button" data-level="${k}" aria-pressed="${k === state.level}">${label}</button>`)}</div></div>
      ${rest.length ? html`<div class="crowd-list ${warming ? 'cold' : ''}">${rest.map((p) => friendRow(p, state.teams, warming, state.historyPending))}</div>`
        : lead ? html`<p>Nobody else at this level has a crowd yet.</p>` : html`<p>${state.unavailable ? 'The leaderboard is taking a timeout. Try refreshing in a minute.' : state.board.length ? 'No friends at this level yet. Try All.' : 'Your friends will appear here when they join the league.'}</p>`}
    </section>
    <div class="crowd-bottom">${race ? raceChart(race) : ''}${moments.length ? recent(moments, state) : ''}</div>`);
  const byId = new Map(players.map((p) => [p.public_id, p]));
  for (const el of app.querySelectorAll('[data-face]')) {
    const p = byId.get(el.dataset.face);
    mountSprite(el, p.avatar, { size: Number(el.dataset.size), crop: 'bust', seed: p.public_id,
      name: fullName(p), extra: kitFor(p, state.teams) });
  }
}
