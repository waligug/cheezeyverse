import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { LEVELS } from '../lib/format.js?v=017155518b';
import { startCountdown } from '../lib/countdown.js?v=de97c88ce4';
import { renderAvatar } from '../join/avatar.js?v=7c815eeba1';
import { colbyPix } from '../join/colby.js?v=4f8b1ee6ad';
import { toCanvas } from '../join/pixel.js?v=0d6f0f46e0';
import { dueCount, todoGroups, todoList } from './todo.js?v=8572b07ad0';
import { resultLine, statusFacts, statusSection } from './status-ui.js?v=2cf5a5fea9';
import { lockAt, nowFor, simAt, whenText } from './due.js?v=6b138427d7';
import { iconUrl } from './ui.js?v=08f9c71f49';
import { scoutCard, scoutTake } from './scout.js?v=242841ed08';
import { previousRatings } from './ratings-ui.js?v=1c245e4bcf';

const SCOUT_KEY = 'cv_scout_open';
const scoutOpen = () => {
  let v = null;
  try { v = localStorage.getItem(SCOUT_KEY); } catch { /* storage blocked */ }
  return v ? v !== '0' : matchMedia('(min-width: 1000px)').matches;
};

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
  const pct = Math.max(-25, Math.min(25, (mood - 50) / 2));
  const pctStr = Number.isInteger(pct) ? String(Math.abs(pct)) : Math.abs(pct).toFixed(1);
  const effect = pct === 0 ? 'Training sticks like normal.' : `Training sticks ${pctStr}% ${pct > 0 ? 'better' : 'less'}.`;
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
  const due = dueCount(todoList(ctx.me, ctx.index, ctx.summer));
  return html`<div class="me-strip sticky-strip" role="region" aria-label="Summary">
    <a class="ms-item ms-pts" href="#spend"><b class="num" id="me-points">${p.points ?? 0}</b><span class="caption">skill points</span></a>
    <span class="ms-item"><b class="num" id="me-clock">${next ? '--:--:--' : 'Not set'}</b><span class="caption">next sim</span></span>
    <a class="ms-item ms-todo ${due ? 'has' : 'ok'}" href="#me-todo">${due ? html`<b class="num">${due}</b><span class="caption">due</span>` : html`<b class="ms-ok">All set</b>`}</a>
  </div>`;
}

function todoItem(t) {
  return html`<li class="todo-${t.tone || 'sky'}"><a href="${t.href}"><span class="todo-ic"><img src="${iconUrl(t.icon)}" alt="" width="20" height="20"></span><span class="todo-txt"><b>${t.label}</b>${t.sub ? html`<small>${t.sub}</small>` : ''}</span></a></li>`;
}

function todoBlock(ctx) {
  const { due, later, quiet } = todoGroups(ctx.me, ctx.index, ctx.summer);
  const at = simAt(ctx.me);
  const focus = !due.length && !quiet.length && ctx.me.week?.training_focus
    ? ctx.data?.training?.focuses?.find((f) => f.id === ctx.me.week.training_focus)?.name : '';
  return html`<div class="me-todo" id="me-todo">
    <h2 class="todo-head">${due.length ? 'Due ' + whenText(at) : 'Next sim ' + whenText(at)}</h2>
    ${due.length ? html`<ul class="todo">${due.map(todoItem)}</ul>` : ''}
    ${later.length ? html`<details class="fold todo-fold" ${due.length ? '' : raw('open')}><summary><span>Optional or later · ${later.length}</span><small>${later.map((t) => t.label).join(', ')}</small></summary>
      <ul class="todo todo-later">${later.map(todoItem)}</ul></details>` : ''}
    ${quiet.map((t) => html`<p class="todo-quiet"><a href="${t.href}">${t.label}</a> <small>${t.sub}</small></p>`)}
    ${focus ? html`<p class="todo-quiet"><a href="#week">Week saved: ${focus} focus.</a></p>` : ''}
  </div>`;
}

/** Things to open, set apart from the badges: a link look, a chevron and a full 44 px target. */
function meLinks(ctx, take, open) {
  const links = [
    (ctx.me.players || []).length > 1 ? html`<button type="button" class="me-link switch-chip" data-switch><img src="${iconUrl('team')}" alt="" width="16" height="16"><span>Switch player</span></button>` : '',
    ctx.recapReady ? html`<button type="button" class="me-link" data-recap-open><img src="${iconUrl('star')}" alt="" width="16" height="16"><span>Last sim</span></button>` : '',
    take ? html`<button type="button" class="me-link me-disclose" data-scout-tab aria-expanded="${open ? 'true' : 'false'}" aria-controls="scout"><img src="${iconUrl('eye')}" alt="" width="16" height="16"><span>Scout's take</span></button>` : '',
  ].filter(Boolean);
  return links.length ? html`<div class="me-links">${links}</div>` : '';
}

export function headerSection(ctx) {
  const p = ctx.me.player;
  const arch = ctx.data.archetypes.archetypes.find((a) => a.id === p.archetype);
  const take = scoutTake(ctx, previousRatings(ctx.me));
  const open = take && scoutOpen();
  const facts = statusFacts(ctx);
  const fans = (p.fans ?? 0).toLocaleString() + ' fans';
  return html`<section class="panel me-head lv-${p.level}" aria-labelledby="me-name">
    <div class="me-id">
      <div class="me-avatar" id="me-avatar"></div>
      <div class="me-who">
        <h1 id="me-name">${p.first_name} ${p.last_name}</h1>
        <p class="me-meta"><span>#${p.jersey} ${p.position}</span><span>${teamLabel(ctx)}</span></p>
        <p class="me-sub">${LEVELS[p.level] || p.level}${arch ? ' · ' + arch.name : ''} · ${p.public_id ? html`<a class="me-fans" href="fans.html?player=${encodeURIComponent(p.public_id)}">${fans}</a>` : html`<span class="me-fans">${fans}</span>`}</p>
        ${resultLine(ctx, facts)}
      </div>
    </div>
    ${meLinks(ctx, take, open)}
    ${statusSection(ctx, facts)}
    ${todoBlock(ctx)}
    <div class="me-more">${moodMeter(p)}${boostNote(p)}</div>
    <div class="me-talk">${take ? html`<div class="scout-wrap" ${open ? '' : 'hidden'}>${scoutCard(take)}</div>` : ''}
      <div class="colby-says" ${open ? 'hidden' : ''}><canvas class="colby-face" id="colby-face" aria-hidden="true"></canvas><p class="say"><b>Colby:</b> ${colbyLine(ctx)}</p></div></div>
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
    try { localStorage.setItem(SCOUT_KEY, open ? '1' : '0'); } catch { /* storage blocked */ }
  });
  const next = ctx.me.next_sim?.scheduled_at || ctx.universe.next_sim_at;
  // The same clock and moment the buttons lock on: the database's time, the start less the grace.
  const sync = ctx.me.next_sim?.scheduled_at ? { now: () => nowFor(ctx.me), at: lockAt(ctx.me) } : {};
  if (next) ctx.timers.push(startCountdown(root.querySelector('#me-clock'), next, sync));
}
