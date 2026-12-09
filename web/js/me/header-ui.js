import { html } from '../lib/dom.js';
import { height, pixelLevel } from '../lib/format.js';
import { startCountdown } from '../lib/countdown.js';
import { renderAvatar } from '../join/avatar.js';
import { colbyPix } from '../join/colby.js';
import { toCanvas } from '../join/pixel.js';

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

export function headerSection(ctx) {
  const p = ctx.me.player;
  const arch = ctx.data.archetypes.archetypes.find((a) => a.id === p.archetype);
  const next = ctx.me.next_sim?.scheduled_at || ctx.universe.next_sim_at;
  return html`<section class="panel me-head lv-${p.level}" aria-labelledby="me-name">
    <div class="me-id">
      <div class="me-avatar" id="me-avatar"></div>
      <div class="me-who">
        <div class="me-badges">${pixelLevel(p.level)}${arch ? html`<span class="arch-chip">${arch.name}</span>` : ''}</div>
        <h1 id="me-name">${p.first_name} ${p.last_name}</h1>
        <p class="me-meta"><span>#${p.jersey}</span><span>${p.position}</span><span>${height(p.height_in)}</span><span>${teamLabel(ctx)}</span></p>
      </div>
    </div>
    <div class="me-tiles">
      <div class="tile points"><span class="label">Points</span><b class="num" id="me-points">${p.points ?? 0}</b></div>
      <div class="tile"><span class="label">Next sim in</span><b class="clock" id="me-clock">${next ? '--:--:--' : 'Not set'}</b></div>
    </div>
    <div class="colby-says"><canvas class="colby-face" id="colby-face" aria-hidden="true"></canvas><p class="say"><b>Colby:</b> ${colbyLine(ctx)}</p></div>
  </section>`;
}

export function wireHeader(root, ctx) {
  const p = ctx.me.player;
  renderAvatar(root.querySelector('#me-avatar'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 96, { crop: 'bust', label: p.first_name + ' ' + p.last_name });
  toCanvas(colbyPix({ mouth: 'smile' }).crop(3, 0, 30, 26), root.querySelector('#colby-face'));
  const next = ctx.me.next_sim?.scheduled_at || ctx.universe.next_sim_at;
  if (next) ctx.timers.push(startCountdown(root.querySelector('#me-clock'), next));
}
