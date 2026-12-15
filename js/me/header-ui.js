import { html } from '../lib/dom.js?v=fe694eb2db';
import { height, pixelLevel } from '../lib/format.js?v=33de6c4aba';
import { startCountdown } from '../lib/countdown.js?v=003059c6aa';
import { renderAvatar } from '../join/avatar.js?v=761ba1e1e9';
import { colbyPix } from '../join/colby.js?v=a7a9e50ed3';
import { toCanvas } from '../join/pixel.js?v=676662ff72';
import { todoList } from './todo.js?v=b82c2eabe7';
import { iconUrl } from './ui.js?v=95d373b988';
import { scoutCard, scoutTake } from './scout.js?v=23122a93db';
import { previousRatings } from './ratings-ui.js?v=f8ad0e92dc';

const SCOUT_KEY = 'cv_scout_open';
const scoutOpen = () => localStorage.getItem(SCOUT_KEY) !== '0';

function teamLabel(ctx) {
  const p = ctx.me.player;
  if (p.status === 'pending') return 'Waiting on a roster spot';
  const team = ctx.teams[p.team];
  return team ? team.city + ' ' + team.nickname : p.team || 'No team yet';
}

function colbyLine(ctx) {
  const lines = ctx.data.colby.idle || [];
  const fill = { name: ctx.me.player.first_name, team: ctx.teams[ctx.me.player.team]?.nickname || 'your team' };
  const usable = lines.filter((l) => [...l.matchAll(/\{(\w+)\}/g)].every((m) => fill[m[1]]));
  const line = usable[Math.floor(Math.random() * usable.length)] || 'Go get some points.';
  return line.replace(/\{(\w+)\}/g, (_, k) => fill[k]);
}

const MOOD_WORDS = [[35, 'Down'], [45, 'Meh'], [56, 'Steady'], [66, 'Good'], [101, 'Fired up']];

function moodMeter(p) {
  const mood = Math.max(0, Math.min(100, p.mood ?? 50));
  const word = MOOD_WORDS.find(([top]) => mood < top)[1];
  const pct = Math.round(Math.max(-25, Math.min(25, (mood - 50) / 2)));
  const effect = pct === 0 ? 'Training sticks like normal.' : `Training sticks ${Math.abs(pct)}% ${pct > 0 ? 'better' : 'less'}.`;
  return html`<div class="me-mood" title="Mood drifts back to steady by itself"><span class="lbl">Mood</span><span class="mood-bar"><i style="width:${mood}%"></i></span><b>${word}</b><span class="muted">${effect}</span></div>`;
}

function boostNote(p) {
  const b = p.start_boost;
  if (!b || !b.overall) return '';
  return html`<p class="me-boost"><b>+${b.overall} overall</b> ${b.reason || 'Starting boost'}</p>`;
}

export function stripSection(ctx) {
  const p = ctx.me.player;
  const next = ctx.me.next_sim?.scheduled_at || ctx.universe.next_sim_at;
  const todos = todoList(ctx.me, ctx.index);
  return html`<div class="me-strip sticky-strip" role="region" aria-label="Summary">
    <span class="ms-item"><b class="num" id="me-points">${p.points ?? 0}</b><span class="caption">points</span></span>
    <span class="ms-item"><b class="num" id="me-clock">${next ? '--:--:--' : 'Not set'}</b><span class="caption">next sim</span></span>
    <a class="ms-item ms-todo ${todos.length ? 'has' : ''}" href="#me-todo"><b class="num">${todos.length}</b><span class="caption">to do</span></a>
  </div>`;
}

export function headerSection(ctx) {
  const p = ctx.me.player;
  const arch = ctx.data.archetypes.archetypes.find((a) => a.id === p.archetype);
  const todos = todoList(ctx.me, ctx.index);
  const take = scoutTake(ctx, previousRatings(ctx.me));
  const open = take && scoutOpen();
  return html`<section class="panel me-head lv-${p.level}" aria-labelledby="me-name">
    <div class="me-id">
      <div class="me-avatar" id="me-avatar"></div>
      <div class="me-who">
        <div class="me-badges">${pixelLevel(p.level)}${arch ? html`<span class="arch-chip">${arch.name}</span>` : ''}${(ctx.me.players || []).length > 1 ? html`<button type="button" class="scout-chip switch-chip" data-switch><img src="${iconUrl('team')}" alt="" width="16" height="16">Switch player</button>` : ''}${ctx.recapReady ? html`<button type="button" class="scout-chip" data-recap-open><img src="${iconUrl('star')}" alt="" width="16" height="16">Last sim</button>` : ''}${take ? html`<button type="button" class="scout-chip" data-scout-tab aria-expanded="${open ? 'true' : 'false'}" aria-controls="scout"><img src="${iconUrl('eye')}" alt="" width="16" height="16">Scout's take</button>` : ''}</div>
        <h1 id="me-name">${p.first_name} ${p.last_name}</h1>
        <p class="me-meta"><span>#${p.jersey}</span><span>${p.position}</span><span>${height(p.height_in)}</span>${p.public_id ? html`<a class="me-fans" href="fans.html?player=${encodeURIComponent(p.public_id)}" title="See your fans">${(p.fans ?? 0).toLocaleString()} fans</a>` : html`<span class="me-fans" title="Long-term fans">${(p.fans ?? 0).toLocaleString()} fans</span>`}</p>
        ${moodMeter(p)}${boostNote(p)}
        <p class="me-team">${teamLabel(ctx)}</p>
      </div>
    </div>
    <div class="me-talk">${take ? html`<div class="scout-wrap" ${open ? '' : 'hidden'}>${scoutCard(take)}</div>` : ''}
      <div class="colby-says" ${open ? 'hidden' : ''}><canvas class="colby-face" id="colby-face" aria-hidden="true"></canvas><p class="say"><b>Colby:</b> ${colbyLine(ctx)}</p></div></div>
    <div class="me-todo" id="me-todo">
      <div class="todo-head"><img src="${iconUrl('star')}" alt="" width="22" height="22"><b>Before the next sim</b>${todos.length ? html`<span class="todo-count">${todos.length} left</span>` : ''}</div>
      ${todos.length ? html`<ul class="todo">${todos.map((t) => html`<li class="todo-${t.tone || 'sky'}"><a href="${t.href}"><span class="todo-ic"><img src="${iconUrl(t.icon)}" alt="" width="20" height="20"></span><span class="todo-txt"><b>${t.label}</b>${t.sub ? html`<small>${t.sub}</small>` : ''}</span></a></li>`)}</ul>`
        : html`<p class="you-done"><img src="${iconUrl('star')}" alt="" width="20" height="20">You're all set. Nice.</p>`}
    </div>
  </section>`;
}

export function wireHeader(root, ctx) {
  const p = ctx.me.player;
  renderAvatar(root.querySelector('#me-avatar'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 96, { crop: 'bust', label: p.first_name + ' ' + p.last_name });
  toCanvas(colbyPix({ mouth: 'smile' }).crop(3, 0, 30, 26), root.querySelector('#colby-face'));
  const face = root.querySelector('#scout-face');
  if (face) toCanvas(colbyPix({ mouth: 'open' }).crop(3, 0, 30, 26), face);
  root.querySelector('[data-scout-tab]')?.addEventListener('click', (e) => {
    const open = e.currentTarget.getAttribute('aria-expanded') !== 'true';
    e.currentTarget.setAttribute('aria-expanded', String(open));
    root.querySelector('.scout-wrap').hidden = !open;
    root.querySelector('.colby-says').hidden = open;
    localStorage.setItem(SCOUT_KEY, open ? '1' : '0');
  });
  const next = ctx.me.next_sim?.scheduled_at || ctx.universe.next_sim_at;
  if (next) ctx.timers.push(startCountdown(root.querySelector('#me-clock'), next));
}
