import { html, mount, raw } from '../lib/dom.js';
import { renderTabs } from '../lib/tabs.js';
import { BIG_KINDS, LEVEL_NAME, LEVEL_RANK, closesFor, nodeState } from './rules.js';
import { levelLayout } from './tree-layout.js';
import { PATH_ICON, iconUrl, nodeIcon } from './ui.js';
import { openNodeSheet } from './tree-sheet.js';

const BADGE = {
  owned: '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  locked: '<svg viewBox="0 0 16 16"><rect x="3" y="7" width="10" height="7" rx="2" fill="currentColor"/><path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
  blocked: '<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>',
};
BADGE.later = BADGE.locked;

const KIND_LABEL = { path: 'Path', specialty: 'Specialty', signature: 'Signature' };
const LEGEND = [['owned', 'Yours'], ['buyable', 'Can take'], ['expensive', 'Need points'], ['locked', 'Locked'], ['blocked', 'Closed']];

function banner(level, player) {
  if (LEVEL_RANK[level] > LEVEL_RANK[player.level]) return 'These open when you reach ' + LEVEL_NAME[level] + '. Look around and plan ahead.';
  if (level === 'prep') return player.path ? 'You went ' + player.path[0].toUpperCase() + player.path.slice(1) + '. Keep building.' : 'Your path is the big one. Pick one of five and the other four close for good.';
  if (level === 'college') return player.specialty ? 'Specialty locked in. Go deep on it.' : 'Pick one specialty inside your path. Only one.';
  return player.signature ? 'Signature move: done. Now stack the rest.' : 'You get one signature move. Choose well.';
}

function laneTag(lane, player) {
  if (lane.id === 'core') return '';
  if (player.path === lane.id) return html`<span class="lane-tag mine">Your path</span>`;
  if (player.path) return html`<span class="lane-tag shut">Closed</span>`;
  return '';
}

function nodeButton(node, st, index, owned) {
  const big = BIG_KINDS.has(node.kind);
  const closes = st.state === 'buyable' && closesFor(node, owned, index).length;
  return html`<button type="button" class="tnode st-${st.state} ${big ? 'big kind-' + node.kind : ''}" data-node="${node.id}"
    aria-label="${node.name}. ${st.reason} ${node.cost} points.">
    <span class="bub"><img src="${iconUrl(nodeIcon(node))}" alt="" width="32" height="32">${BADGE[st.state] ? html`<span class="nb">${raw(BADGE[st.state])}</span>` : ''}</span>
    ${big ? html`<span class="kind-tag">${KIND_LABEL[node.kind]}</span>` : ''}
    <span class="nname">${node.name}</span>
    <span class="ncost ${closes ? 'warn' : ''}">${st.state === 'owned' ? 'Owned' : node.cost + ' pts'}</span>
  </button>`;
}

function boardHtml(ctx, level) {
  const { index, me } = ctx;
  const owned = new Set(me.nodes);
  const lanes = levelLayout(index, level);
  ctx.states = new Map();
  const lanesHtml = lanes.map((lane) => html`<section class="lane ${me.player.path === lane.id ? 'mine' : ''} ${me.player.path && lane.id !== 'core' && me.player.path !== lane.id ? 'shut' : ''}" data-lane="${lane.id}" aria-label="${lane.name}">
    <header class="lane-head"><img src="${iconUrl(PATH_ICON[lane.id] || 'star')}" alt="" width="28" height="28"><div><b>${lane.name}</b><small>${lane.blurb}</small></div>${laneTag(lane, me.player)}</header>
    <div class="lane-body"><svg class="edges" aria-hidden="true"></svg>
      ${lane.rows.map((row) => html`<div class="trow ${row.depthStart ? 'deeper' : ''}">${row.nodes.map((n) => {
        const st = nodeState(n, me.player, owned, index);
        ctx.states.set(n.id, st);
        return nodeButton(n, st, index, owned);
      })}</div>`)}
    </div></section>`);
  return html`<p class="tree-banner">${banner(level, me.player)}</p>
    <div class="lane-chips" role="group" aria-label="Jump to">${lanes.map((l) => html`<button type="button" class="chip" data-jump="${l.id}">${l.name}</button>`)}</div>
    <div class="board" id="board">${lanesHtml}</div>`;
}

function drawEdges(board, ctx) {
  const owned = new Set(ctx.me.nodes);
  board.querySelectorAll('.lane-body').forEach((body) => {
    const svg = body.querySelector('.edges');
    const base = body.getBoundingClientRect();
    const spot = new Map();
    body.querySelectorAll('.tnode').forEach((el) => {
      const r = el.querySelector('.bub').getBoundingClientRect();
      const whole = el.getBoundingClientRect();
      spot.set(el.dataset.node, { x: r.left - base.left + r.width / 2, top: r.top - base.top, bottom: whole.bottom - base.top - 2 });
    });
    const paths = { off: [], next: [], on: [] };
    for (const [id, to] of spot) {
      for (const req of ctx.index.byId.get(id).requires) {
        const from = spot.get(req);
        if (!from) continue;
        const st = ctx.states.get(id).state;
        const cls = owned.has(id) && owned.has(req) ? 'on' : owned.has(req) && (st === 'buyable' || st === 'expensive') ? 'next' : 'off';
        const mid = (from.bottom + to.top) / 2;
        paths[cls].push(`<path class="${cls}" d="M${from.x.toFixed(1)} ${from.bottom.toFixed(1)} C${from.x.toFixed(1)} ${mid.toFixed(1)} ${to.x.toFixed(1)} ${mid.toFixed(1)} ${to.x.toFixed(1)} ${to.top.toFixed(1)}"/>`);
      }
    }
    svg.setAttribute('width', body.scrollWidth);
    svg.setAttribute('height', body.scrollHeight);
    svg.innerHTML = [...paths.off, ...paths.next, ...paths.on].join('');
  });
}

function trackChips(host, board) {
  const chips = [...host.querySelectorAll('[data-jump]')];
  const mark = () => {
    const lanes = [...board.querySelectorAll('.lane')];
    const left = board.scrollLeft + 8;
    let current = lanes[0];
    for (const lane of lanes) if (lane.offsetLeft - board.offsetLeft <= left) current = lane;
    chips.forEach((c) => c.setAttribute('aria-pressed', String(c.dataset.jump === current?.dataset.lane)));
  };
  let ticking = false;
  board.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => { ticking = false; mark(); });
  }, { passive: true });
  mark();
}

export function treeSection(ctx) {
  const n = ctx.me.nodes.length;
  return html`<section class="panel tree-panel" aria-labelledby="h-tree" id="tree">
    <div class="panel-title"><h2 id="h-tree">Skill tree</h2><span class="muted"><b class="num">${ctx.me.player.points ?? 0}</b> points to spend</span></div>
    <p class="muted tree-sub">${n ? 'You own ' + n + ' skill' + (n === 1 ? '' : 's') + '.' : 'Tap any bubble to see what it does.'}</p>
    <div id="tree-tabs"></div>
    <div class="legend">${LEGEND.map(([k, label]) => html`<span class="lg st-${k}"><i></i>${label}</span>`)}</div>
    <div id="tree-host" role="tabpanel"></div>
  </section>`;
}

export function wireTree(root, ctx, { buy }) {
  const host = root.querySelector('#tree-host');
  const levels = ['prep', 'college', 'pro'];
  const show = (level) => {
    ctx.treeLevel = level;
    mount(host, boardHtml(ctx, level));
    const board = host.querySelector('#board');
    const keep = ctx.treeScroll?.[level];
    requestAnimationFrame(() => {
      drawEdges(board, ctx);
      if (keep != null) board.scrollLeft = keep;
      else if (ctx.me.player.path) {
        const lane = board.querySelector(`[data-lane="${ctx.me.player.path}"]`);
        const offscreen = lane && lane.offsetLeft - board.offsetLeft + lane.offsetWidth > board.clientWidth;
        if (offscreen) board.scrollLeft = lane.offsetLeft - board.offsetLeft - 8;
      }
      trackChips(host, board);
    });
    board.addEventListener('scroll', () => { ctx.treeScroll = { ...ctx.treeScroll, [level]: board.scrollLeft }; }, { passive: true });
  };
  renderTabs(root.querySelector('#tree-tabs'), levels.map((l) => ({ id: l, label: LEVEL_NAME[l], className: 'lv-' + l })),
    ctx.treeLevel || ctx.me.player.level || 'prep', show, { label: 'Tree level', panelId: 'tree-host', className: 'sub' });
  host.addEventListener('click', (e) => {
    const jump = e.target.closest('[data-jump]');
    if (jump) {
      const board = host.querySelector('#board');
      const lane = board.querySelector(`[data-lane="${jump.dataset.jump}"]`);
      board.scrollTo({ left: lane.offsetLeft - board.offsetLeft - 8, behavior: 'smooth' });
      return;
    }
    const btn = e.target.closest('[data-node]');
    if (btn) openNodeSheet(ctx, ctx.index.byId.get(btn.dataset.node), ctx.states.get(btn.dataset.node), buy);
  });
  if (ctx.resizeObserver) ctx.resizeObserver.disconnect();
  let last = 0;
  ctx.resizeObserver = new ResizeObserver(() => {
    const w = host.clientWidth;
    if (w === last) return;
    last = w;
    const board = host.querySelector('#board');
    if (board) drawEdges(board, ctx);
  });
  ctx.resizeObserver.observe(host);
}
