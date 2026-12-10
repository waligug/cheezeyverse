import { html, mount, raw, whenNear } from '../lib/dom.js';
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

function needsTag(node, st, grid, owned, index) {
  if (st.state !== 'locked') return '';
  const miss = grid.outside.get(node.id).filter((id) => !owned.has(id)).map((id) => index.byId.get(id)?.name || id);
  if (!miss.length) return '';
  return html`<span class="needs">Needs ${miss[0]}${miss.length > 1 ? ' +' + (miss.length - 1) : ''}</span>`;
}

function nodeButton(node, st, index, owned, grid, x) {
  const big = BIG_KINDS.has(node.kind);
  const closes = st.state === 'buyable' && closesFor(node, owned, index).length;
  return html`<button type="button" class="tnode st-${st.state} ${big ? 'big kind-' + node.kind : ''}" data-node="${node.id}" style="grid-column:${x * 2 + 1} / span 2"
    aria-label="${node.name}. ${st.reason} ${node.cost} points.">
    <span class="bub"><img src="${iconUrl(nodeIcon(node))}" alt="" width="32" height="32">${BADGE[st.state] ? html`<span class="nb">${raw(BADGE[st.state])}</span>` : ''}</span>
    ${big ? html`<span class="kind-tag">${KIND_LABEL[node.kind]}</span>` : ''}
    <span class="nname">${node.name}</span>
    <span class="ncost ${closes ? 'warn' : ''}">${st.state === 'owned' ? 'Owned' : node.cost + ' pts'}</span>
    ${needsTag(node, st, grid, owned, index)}
  </button>`;
}

function boardHtml(ctx, level) {
  const { index, me } = ctx;
  const owned = new Set(me.nodes);
  const lanes = levelLayout(index, level);
  ctx.states = new Map();
  ctx.lanes = lanes;
  const lanesHtml = lanes.map((lane) => html`<section class="lane ${me.player.path === lane.id ? 'mine' : ''} ${me.player.path && lane.id !== 'core' && me.player.path !== lane.id ? 'shut' : ''}" data-lane="${lane.id}" aria-label="${lane.name}">
    <header class="lane-head"><img src="${iconUrl(PATH_ICON[lane.id] || 'star')}" alt="" width="28" height="28"><div><b>${lane.name}</b><small>${lane.blurb}</small></div>${laneTag(lane, me.player)}</header>
    <div class="lane-body" style="--cols:${lane.grid.cols * 2}"><svg class="edges" aria-hidden="true"></svg>
      ${lane.grid.rows.map((row, r) => html`<div class="trow" data-row="${r}">${row.map(({ n, x }) => {
        const st = nodeState(n, me.player, owned, index);
        ctx.states.set(n.id, st);
        return nodeButton(n, st, index, owned, lane.grid, x);
      })}</div>`)}
    </div></section>`);
  return html`<p class="tree-banner">${banner(level, me.player)}</p>
    <div class="lane-chips" role="group" aria-label="Jump to">${lanes.map((l) => html`<button type="button" class="chip" data-jump="${l.id}">${l.name}</button>`)}</div>
    <div class="board" id="board">${lanesHtml}</div>`;
}

const R = 8;

function roundPath(pts) {
  const p = pts.filter((q, i) => i === 0 || q[0] !== pts[i - 1][0] || q[1] !== pts[i - 1][1]);
  let d = `M${p[0][0].toFixed(1)} ${p[0][1].toFixed(1)}`;
  for (let i = 1; i < p.length - 1; i++) {
    const [ax, ay] = p[i - 1];
    const [bx, by] = p[i];
    const [cx, cy] = p[i + 1];
    const r1 = Math.min(R, Math.hypot(bx - ax, by - ay) / 2);
    const r2 = Math.min(R, Math.hypot(cx - bx, cy - by) / 2);
    const u = [Math.sign(bx - ax), Math.sign(by - ay)];
    const v = [Math.sign(cx - bx), Math.sign(cy - by)];
    d += ` L${(bx - u[0] * r1).toFixed(1)} ${(by - u[1] * r1).toFixed(1)} Q${bx.toFixed(1)} ${by.toFixed(1)} ${(bx + v[0] * r2).toFixed(1)} ${(by + v[1] * r2).toFixed(1)}`;
  }
  const last = p[p.length - 1];
  return d + ` L${last[0].toFixed(1)} ${last[1].toFixed(1)}`;
}

function route(a, b, grid, X, gap, merge) {
  const clear = (u) => {
    for (let r = a.row + 1; r < b.row; r++) if (grid.rows[r].some((c) => Math.abs(c.x - u) < 0.5)) return false;
    return true;
  };
  const off = merge ? 5 : (a.x - (grid.cols - 1) / 2) * 2 - 4;
  const start = [X(a.x), a.bottom];
  const end = [X(b.x), b.top];
  if (a.x === b.x && clear(a.x)) return [start, end];
  if (b.row === a.row + 1 || clear(a.x)) {
    const y = gap(b.row - 1) + off;
    return [start, [X(a.x), y], [X(b.x), y], end];
  }
  if (clear(b.x)) {
    const y = gap(a.row) + off;
    return [start, [X(a.x), y], [X(b.x), y], end];
  }
  let lane = -0.5;
  for (let u = -0.5; u <= grid.cols - 0.5; u += 0.5) {
    if (clear(u) && Math.abs(u - a.x) + Math.abs(u - b.x) < Math.abs(lane - a.x) + Math.abs(lane - b.x)) lane = u;
  }
  const y1 = gap(a.row) + off;
  const y2 = gap(b.row - 1) + off;
  return [start, [X(a.x), y1], [X(lane), y1], [X(lane), y2], [X(b.x), y2], end];
}

function measureLane(laneEl, ctx) {
  const lane = ctx.lanes.find((l) => l.id === laneEl.dataset.lane);
  const body = laneEl.querySelector('.lane-body');
  const base = body.getBoundingClientRect();
  const cs = getComputedStyle(body);
  const left = parseFloat(cs.paddingLeft);
  const colW = (body.clientWidth - left - parseFloat(cs.paddingRight)) / lane.grid.cols;
  const spot = new Map();
  body.querySelectorAll('.tnode').forEach((el) => {
    const bub = el.querySelector('.bub').getBoundingClientRect();
    const whole = el.getBoundingClientRect();
    spot.set(el.dataset.node, { ...lane.grid.place.get(el.dataset.node), top: bub.top - base.top - 3, bottom: whole.bottom - base.top + 1 });
  });
  return { lane, body, left, colW, spot, w: body.clientWidth, h: body.clientHeight };
}

function drawEdges(board, ctx) {
  const owned = new Set(ctx.me.nodes);
  const measured = [...board.querySelectorAll('.lane')].map((el) => measureLane(el, ctx));
  for (const { lane, body, left, colW, spot, w, h } of measured) {
    const X = (u) => left + (u + 0.5) * colW;
    const tops = [];
    const bottoms = [];
    for (const s of spot.values()) {
      tops[s.row] = Math.min(tops[s.row] ?? Infinity, s.top);
      bottoms[s.row] = Math.max(bottoms[s.row] ?? -Infinity, s.bottom);
    }
    const gap = (r) => (bottoms[r] + tops[r + 1]) / 2;
    const paths = { off: [], next: [], on: [] };
    const into = new Map();
    for (const e of lane.grid.edges) into.set(e.to, (into.get(e.to) || 0) + 1);
    for (const e of lane.grid.edges) {
      const a = spot.get(e.from);
      const b = spot.get(e.to);
      if (!a || !b) continue;
      const st = ctx.states.get(e.to).state;
      const cls = owned.has(e.to) && owned.has(e.from) ? 'on' : owned.has(e.from) && (st === 'buyable' || st === 'expensive') ? 'next' : 'off';
      paths[cls].push(`<path class="${cls}" d="${roundPath(route(a, b, lane.grid, X, gap, into.get(e.to) > 1))}"/>`);
    }
    const svg = body.querySelector('.edges');
    svg.setAttribute('width', w);
    svg.setAttribute('height', h);
    svg.innerHTML = [...paths.off, ...paths.next, ...paths.on].join('');
  }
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
  const start = () => renderTabs(root.querySelector('#tree-tabs'), levels.map((l) => ({ id: l, label: LEVEL_NAME[l], className: 'lv-' + l })),
    ctx.treeLevel || ctx.me.player.level || 'prep', show, { label: 'Tree level', panelId: 'tree-host', className: 'sub' });
  if (ctx.treeReady) start();
  else whenNear(host, () => { ctx.treeReady = true; start(); }, '600px', false);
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
