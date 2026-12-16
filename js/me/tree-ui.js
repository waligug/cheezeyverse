import { html, mount, raw, whenNear } from '../lib/dom.js?v=f1078e2427';
import { renderTabs } from '../lib/tabs.js?v=c41c697b3b';
import { BIG_KINDS, LEVEL_NAME, LEVEL_RANK, closesFor, nodeState, sideOpen, sideRules } from './rules.js?v=a92b5e133b';
import { edgeShape, levelLayout } from './tree-layout.js?v=35d7eac0c5';
import { PATH_ICON, iconUrl, nodeIcon } from './ui.js?v=08f9c71f49';
import { openNodeSheet } from './tree-sheet.js?v=010612c29b';
import { spendBlock } from './spend-ui.js?v=709882ffed';

const BADGE = {
  owned: '<svg viewBox="0 0 16 16"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  locked: '<svg viewBox="0 0 16 16"><rect x="3" y="7" width="10" height="7" rx="2" fill="currentColor"/><path d="M5 7V5a3 3 0 0 1 6 0v2" fill="none" stroke="currentColor" stroke-width="2"/></svg>',
  blocked: '<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2.6" stroke-linecap="round"/></svg>',
};
BADGE.later = BADGE.locked;

const KIND_LABEL = { path: 'Path', specialty: 'Specialty', signature: 'Signature' };
const LEGEND = [['owned', 'Yours'], ['buyable', 'Can take'], ['expensive', 'Need skill points'], ['locked', 'Locked'], ['blocked', 'Closed']];

function sideLine(player, index) {
  if (!player.path) return '';
  if (player.side_path) return ' Side path: ' + (index.paths.get(player.side_path)?.name || player.side_path) + '.';
  const opens = LEVEL_NAME[sideRules(index).opens_at];
  return sideOpen(player, index) ? ' You can open a side path now. Tap Make it my side path on one below.' : ' In ' + opens + ' you get to add a side path.';
}

function banner(level, player, index) {
  if (LEVEL_RANK[level] > LEVEL_RANK[player.level]) return 'These open when you reach ' + LEVEL_NAME[level] + '. Look around and plan ahead.';
  if (level === 'prep') return player.path ? 'You went ' + (index.paths.get(player.path)?.name || player.path) + '.' + sideLine(player, index) : 'Pick a main path. In ' + LEVEL_NAME[sideRules(index).opens_at] + ' you can add a second one on the side.';
  if (level === 'college') return (player.specialty ? 'Specialty locked in. Go deep on it.' : 'Pick one specialty inside your path. Only one.') + sideLine(player, index);
  return (player.signature ? 'Signature move: done. Now stack the rest.' : 'You get one signature move. Choose well.') + sideLine(player, index);
}

function laneRole(lane, player) {
  if (lane.id === 'core' || !player.path) return 'open';
  if (player.path === lane.id) return 'mine';
  if (player.side_path === lane.id) return 'side';
  return 'other';
}

function laneTag(role) {
  if (role === 'mine') return html`<span class="lane-tag mine">Your path</span>`;
  if (role === 'side') return html`<span class="lane-tag side">Side path</span>`;
  return '';
}

function foldedLane(lane, ctx) {
  const { player } = ctx.me;
  const rules = sideRules(ctx.index);
  const peek = ctx.treePeek === lane.id;
  let action = html`<span class="fold-note">Not your path</span>`;
  if (!player.side_path && sideOpen(player, ctx.index)) {
    action = html`<button type="button" class="btn small go" data-side="${lane.id}">Make it my side path · ${rules.open_cost} skill points</button>`;
  } else if (!player.side_path) {
    action = html`<span class="fold-note">Side path option in ${LEVEL_NAME[rules.opens_at]}</span>`;
  }
  return html`<header class="lane-head"><img src="${iconUrl(PATH_ICON[lane.id] || 'star')}" alt="" width="28" height="28"><div><b>${lane.name}</b><small>${lane.blurb}</small></div></header>
    <div class="lane-fold">${action}<button type="button" class="chip" data-peek="${lane.id}" aria-expanded="${peek ? 'true' : 'false'}">${peek ? 'Hide skills' : 'Peek at skills'}</button></div>`;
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
    <span class="ncost ${closes ? 'warn' : ''}">${st.state === 'owned' ? 'Owned' : (st.cost ?? node.cost) + ' skill points'}</span>
    ${needsTag(node, st, grid, owned, index)}
  </button>`;
}

function boardHtml(ctx, level) {
  const { index, me } = ctx;
  const owned = new Set(me.nodes);
  const order = { open: 0, mine: 1, side: 2, other: 3 };
  const lanes = levelLayout(index, level).map((lane, i) => ({ lane, i, role: laneRole(lane, me.player) }))
    .sort((a, b) => (a.lane.id === 'core' ? -1 : b.lane.id === 'core' ? 1 : order[a.role] - order[b.role] || a.i - b.i));
  ctx.states = new Map();
  ctx.lanes = lanes.filter(({ lane, role }) => role !== 'other' || ctx.treePeek === lane.id).map(({ lane }) => lane);
  const lanesHtml = lanes.map(({ lane, role }) => role === 'other' && ctx.treePeek !== lane.id
    ? html`<section class="lane folded" data-folded="${lane.id}" aria-label="${lane.name}">${foldedLane(lane, ctx)}</section>`
    : html`<section class="lane ${role === 'mine' ? 'mine' : ''} ${role === 'side' ? 'side' : ''} ${role === 'other' ? 'shut' : ''}" data-lane="${lane.id}" aria-label="${lane.name}">
    ${role === 'other' ? foldedLane(lane, ctx) : html`<header class="lane-head"><img src="${iconUrl(PATH_ICON[lane.id] || 'star')}" alt="" width="28" height="28"><div><b>${lane.name}</b><small>${lane.blurb}</small></div>${laneTag(role)}</header>`}
    <div class="lane-body" style="--cols:${lane.grid.tracks}"><svg class="edges" aria-hidden="true"></svg>
      ${lane.grid.rows.map((row, r) => html`<div class="trow" data-row="${r}">${row.map(({ n, x }) => {
        const st = nodeState(n, me.player, owned, index);
        ctx.states.set(n.id, st);
        return nodeButton(n, st, index, owned, lane.grid, x);
      })}</div>`)}
    </div></section>`);
  return html`<p class="tree-banner">${banner(level, me.player, index)}</p>
    <div class="lane-chips" role="group" aria-label="Jump to">${lanes.map(({ lane: l }) => html`<button type="button" class="chip" data-jump="${l.id}">${l.name}</button>`)}</div>
    <div class="board" id="board">${lanesHtml}</div>`;
}

function pathData(segs) {
  const f = (v) => v.toFixed(1);
  let d = `M${f(segs[0][1])} ${f(segs[0][2])}`;
  for (const s of segs) d += s[0] === 'L' ? ` L${f(s[3])} ${f(s[4])}` : ` C${f(s[3])} ${f(s[4])} ${f(s[5])} ${f(s[6])} ${f(s[7])} ${f(s[8])}`;
  return d;
}

function measureLane(laneEl, ctx) {
  const lane = ctx.lanes.find((l) => l.id === laneEl.dataset.lane);
  const body = laneEl.querySelector('.lane-body');
  const base = body.getBoundingClientRect();
  const cs = getComputedStyle(body);
  const left = parseFloat(cs.paddingLeft);
  const trackW = (body.clientWidth - left - parseFloat(cs.paddingRight)) / lane.grid.tracks;
  const spot = new Map();
  body.querySelectorAll('.tnode').forEach((el) => {
    const bub = el.querySelector('.bub').getBoundingClientRect();
    const whole = el.getBoundingClientRect();
    spot.set(el.dataset.node, { ...lane.grid.place.get(el.dataset.node), top: bub.top - base.top - 3, bottom: whole.bottom - base.top + 1 });
  });
  return { lane, body, left, trackW, spot, w: body.clientWidth, h: body.clientHeight };
}

function drawEdges(board, ctx) {
  const owned = new Set(ctx.me.nodes);
  const measured = [...board.querySelectorAll('.lane[data-lane]')].map((el) => measureLane(el, ctx));
  for (const { lane, body, left, trackW, spot, w, h } of measured) {
    const X = (c) => left + c * trackW;
    const tops = [];
    const bottoms = [];
    for (const s of spot.values()) {
      tops[s.row] = Math.min(tops[s.row] ?? Infinity, s.top);
      bottoms[s.row] = Math.max(bottoms[s.row] ?? -Infinity, s.bottom);
    }
    const paths = { off: [], next: [], on: [] };
    for (const e of lane.grid.edges) {
      const a = spot.get(e.from);
      const b = spot.get(e.to);
      if (!a || !b) continue;
      const st = ctx.states.get(e.to).state;
      const cls = owned.has(e.to) && owned.has(e.from) ? 'on' : owned.has(e.from) && (st === 'buyable' || st === 'expensive') ? 'next' : 'off';
      const d = pathData(edgeShape(e, X, a.bottom, b.top, (r) => bottoms[r] + 2, (r) => tops[r + 1]));
      paths[cls].push(`<path class="${cls}" data-from="${e.from}" data-to="${e.to}" d="${d}"/>`);
    }
    const svg = body.querySelector('.edges');
    svg.setAttribute('width', w);
    svg.setAttribute('height', h);
    svg.innerHTML = [...paths.off, ...paths.next, ...paths.on].join('');
  }
}

function fitBoard(board, lane) {
  const swipes = board.scrollWidth > board.clientWidth + 4;
  if (!swipes || !lane) { board.style.height = ''; return; }
  const cs = getComputedStyle(board);
  board.style.height = Math.ceil(lane.offsetHeight + parseFloat(cs.paddingTop) + parseFloat(cs.paddingBottom)) + 'px';
}

function centerChip(row, chip) {
  if (!row || !chip || row.scrollWidth <= row.clientWidth) return;
  const left = chip.offsetLeft - row.offsetLeft - (row.clientWidth - chip.offsetWidth) / 2;
  const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  row.scrollTo({ left: Math.max(0, left), behavior: smooth ? 'smooth' : 'auto' });
}

function trackChips(host, board) {
  const chips = [...host.querySelectorAll('[data-jump]')];
  let shown = null;
  const mark = () => {
    const lanes = [...board.querySelectorAll('.lane')];
    const left = board.scrollLeft + 8;
    let current = lanes[0];
    for (const lane of lanes) if (lane.offsetLeft - board.offsetLeft <= left) current = lane;
    const id = current?.dataset.lane || current?.dataset.folded;
    chips.forEach((c) => c.setAttribute('aria-pressed', String(c.dataset.jump === id)));
    if (id !== shown) {
      shown = id;
      centerChip(host.querySelector('.lane-chips'), chips.find((c) => c.dataset.jump === id));
    }
    fitBoard(board, current);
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
    <div class="panel-title"><h2 id="h-tree">Skill tree</h2><span class="muted">${n ? 'You own ' + n + ' skill' + (n === 1 ? '' : 's') : 'Nothing bought yet'}</span></div>
    ${spendBlock(ctx)}
    <details class="fold tree-fold" id="tree-fold" ${ctx.treeOpen ? raw('open') : ''}>
      <summary><span>${ctx.me.player.path ? 'See the whole tree' : 'Pick your path in the whole tree'}</span><small>Paths, specialties, every skill</small></summary>
      <div id="tree-tabs"></div>
      <div class="legend">${LEGEND.map(([k, label]) => html`<span class="lg st-${k}"><i></i>${label}</span>`)}</div>
      <div id="tree-host" role="tabpanel"></div>
    </details>
  </section>`;
}

export function wireTree(root, ctx, { buy, pickSide }) {
  const host = root.querySelector('#tree-host');
  const levels = ['prep', 'college', 'pro'];
  const show = (level) => {
    ctx.treeLevel = level;
    ctx.treeHiddenDraw = !host.offsetWidth;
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
  ctx.treeShow = show;
  const start = () => renderTabs(root.querySelector('#tree-tabs'), levels.map((l) => ({ id: l, label: LEVEL_NAME[l], className: 'lv-' + l })),
    ctx.treeLevel || ctx.me.player.level || 'prep', show, { label: 'Tree level', panelId: 'tree-host', className: 'sub' });
  ctx.treeStart = () => { if (!ctx.treeReady) { ctx.treeReady = true; start(); } };
  const fold = root.querySelector('#tree-fold');
  fold?.addEventListener('toggle', () => {
    ctx.treeOpen = fold.open;
    if (!fold.open) return;
    if (!ctx.treeReady) ctx.treeStart();
    else if (ctx.treeHiddenDraw) show(ctx.treeLevel);
  });
  if (ctx.treeReady) start();
  else if (fold?.open) whenNear(host, ctx.treeStart, '600px', false);
  root.querySelector('#spend')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-node]');
    if (!btn) return;
    const node = ctx.index.byId.get(btn.dataset.node);
    openNodeSheet(ctx, node, nodeState(node, ctx.me.player, new Set(ctx.me.nodes), ctx.index), buy);
  });
  host.addEventListener('click', (e) => {
    const peek = e.target.closest('[data-peek]');
    if (peek) {
      ctx.treePeek = ctx.treePeek === peek.dataset.peek ? null : peek.dataset.peek;
      ctx.treeScroll = { ...ctx.treeScroll, [ctx.treeLevel]: host.querySelector('#board').scrollLeft };
      show(ctx.treeLevel);
      return;
    }
    const side = e.target.closest('[data-side]');
    if (side) return pickSide(side.dataset.side);
    const jump = e.target.closest('[data-jump]');
    if (jump) {
      const board = host.querySelector('#board');
      const lane = board.querySelector(`[data-lane="${jump.dataset.jump}"], [data-folded="${jump.dataset.jump}"]`);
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

/** Open the tree on the lane that holds this skill and put it in front of him. */
export function focusNode(root, ctx, nodeId) {
  const node = ctx.index.byId.get(nodeId);
  if (!node) return;
  const fold = root.querySelector('#tree-fold');
  if (fold && !fold.open) {
    ctx.treeOpen = true;
    fold.open = true;
  }
  ctx.treeStart?.();
  if (node.path && node.path !== 'core' && ctx.me.player.path && ![ctx.me.player.path, ctx.me.player.side_path].includes(node.path)) ctx.treePeek = node.path;
  const tab = root.querySelector(`#tree-tabs [data-id="${node.level}"]`);
  if (ctx.treeLevel !== node.level && tab) tab.click();
  else ctx.treeShow?.(node.level);
  const btn = root.querySelector(`#board [data-node="${CSS.escape(node.id)}"]`);
  if (!btn) return;
  const board = btn.closest('.board');
  const lane = btn.closest('.lane');
  board.scrollLeft = lane.offsetLeft - board.offsetLeft - 8;
  fitBoard(board, lane);
  const smooth = !matchMedia('(prefers-reduced-motion: reduce)').matches;
  btn.scrollIntoView({ block: 'center', inline: 'nearest', behavior: smooth ? 'smooth' : 'auto' });
  btn.focus({ preventScroll: true });
  btn.classList.add('ping');
  setTimeout(() => btn.classList.remove('ping'), 1800);
}
