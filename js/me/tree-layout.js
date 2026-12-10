export const COLS = 4;
export const TRACKS = COLS * 2;
const cache = new WeakMap();
const KIND_RANK = { path: 0, specialty: 1, node: 2, signature: 3 };
const MODES = ['linked', 'dfs', 'roots', 'up-linked', 'up-dfs', 'up-roots'];

function layers(g, mode, room) {
  const up = mode.startsWith('up');
  const P = up ? g.kids : g.parents;
  const K = up ? g.parents : g.kids;
  const pre = new Map();
  const walk = (n) => {
    if (pre.has(n.id)) return;
    pre.set(n.id, pre.size);
    K.get(n.id).map((k) => g.byId.get(k)).sort(g.cmp).forEach(walk);
  };
  g.nodes.filter((n) => !P.get(n.id).length).sort(g.cmp).forEach(walk);
  const row = new Map();
  let left = [...g.nodes];
  let r = 0;
  for (; left.length; r++) {
    const ready = left.filter((n) => P.get(n.id).every((p) => row.has(p) && row.get(p) < r));
    const lastRow = (n) => Math.max(...P.get(n.id).map((p) => row.get(p)));
    const linked = ready.filter((n) => P.get(n.id).length).sort((a, b) => lastRow(a) - lastRow(b) || g.cmp(a, b));
    const roots = ready.filter((n) => !P.get(n.id).length).sort(g.cmp);
    let pool = mode.endsWith('roots') ? [...roots, ...linked] : [...linked, ...roots];
    if (mode.endsWith('dfs')) pool = pool.sort((a, b) => pre.get(a.id) - pre.get(b.id));
    const pin = (n) => P.get(n.id).filter((p) => row.has(p)).length;
    let open = left.reduce((s, n) => s + pin(n), 0);
    const take = [];
    for (const n of pool) {
      if (take.length && 2 * (take.length + 1) + open - pin(n) > room) continue;
      take.push(n);
      open -= pin(n);
    }
    for (const n of take) row.set(n.id, r);
    const taken = new Set(take.map((n) => n.id));
    left = left.filter((n) => !taken.has(n.id));
  }
  if (up) for (const [id, v] of row) row.set(id, r - 1 - v);
  return { row, rows: r, pre };
}

function chains(nodes, edges, lay) {
  const levels = Array.from({ length: lay.rows }, () => []);
  const items = new Map();
  for (const n of nodes) {
    const it = { id: n.id, w: 2, key: lay.pre.get(n.id), up: [], down: [] };
    items.set(n.id, it);
    levels[lay.row.get(n.id)].push(it);
  }
  const links = edges.map((e) => {
    const a = items.get(e.from);
    const b = items.get(e.to);
    const path = [a];
    for (let r = lay.row.get(e.from) + 1; r < lay.row.get(e.to); r++) {
      const d = { w: 1, key: (a.key + b.key) / 2, up: [], down: [] };
      levels[r].push(d);
      path.push(d);
    }
    path.push(b);
    for (let i = 1; i < path.length; i++) { path[i - 1].down.push(path[i]); path[i].up.push(path[i - 1]); }
    return { e, path };
  });
  for (const lv of levels) {
    lv.sort((a, b) => a.key - b.key);
    lv.forEach((it, i) => { it.pos = i; });
  }
  return { levels, links };
}

function crossings(levels) {
  let c = 0;
  for (let r = 0; r + 1 < levels.length; r++) {
    const segs = [];
    for (const u of levels[r]) for (const v of u.down) segs.push([u.pos, v.pos]);
    for (let i = 0; i < segs.length; i++) {
      for (let j = i + 1; j < segs.length; j++) {
        const [a, b] = segs[i];
        const [x, y] = segs[j];
        if ((a - x) * (b - y) < 0) c++;
      }
    }
  }
  return c;
}

function pairCross(u, v) {
  let c = 0;
  for (const side of ['up', 'down']) for (const p of u[side]) for (const q of v[side]) if (p.pos > q.pos) c++;
  return c;
}

function transpose(levels) {
  for (let pass = 0, better = true; better && pass < 12; pass++) {
    better = false;
    for (const lv of levels) {
      for (let i = 0; i + 1 < lv.length; i++) {
        const u = lv[i];
        const v = lv[i + 1];
        if (pairCross(u, v) > pairCross(v, u)) {
          lv[i] = v;
          lv[i + 1] = u;
          v.pos = i;
          u.pos = i + 1;
          better = true;
        }
      }
    }
  }
}

function order(levels) {
  const snap = () => levels.map((lv) => [...lv]);
  transpose(levels);
  let best = snap();
  let low = crossings(levels);
  for (let it = 0; it < 12 && low > 0; it++) {
    const down = it % 2 === 0;
    const rs = levels.map((_, r) => r);
    if (!down) rs.reverse();
    for (const r of rs) {
      const lv = levels[r];
      const side = down ? 'up' : 'down';
      const bary = new Map(lv.map((x) => [x, x[side].length ? x[side].reduce((s, y) => s + y.pos, 0) / x[side].length : x.pos]));
      lv.sort((a, b) => bary.get(a) - bary.get(b) || a.pos - b.pos);
      lv.forEach((x, i) => { x.pos = i; });
    }
    transpose(levels);
    const c = crossings(levels);
    if (c < low) { low = c; best = snap(); }
  }
  best.forEach((lv, r) => { levels[r] = lv; lv.forEach((x, i) => { x.pos = i; }); });
  return low;
}

function fit(lv, want, room) {
  const off = [0];
  for (let i = 1; i < lv.length; i++) off.push(off[i - 1] + (lv[i - 1].w + lv[i].w) / 2);
  const blocks = [];
  lv.forEach((it, i) => {
    const wt = it.w === 1 ? 3 : 1;
    blocks.push({ v: want[i] - off[i], wt, n: 1 });
    while (blocks.length > 1 && blocks[blocks.length - 2].v > blocks[blocks.length - 1].v) {
      const b = blocks.pop();
      const a = blocks.pop();
      blocks.push({ v: (a.v * a.wt + b.v * b.wt) / (a.wt + b.wt), wt: a.wt + b.wt, n: a.n + b.n });
    }
  });
  const lo = lv[0].w / 2;
  const hi = room - lv[lv.length - 1].w / 2 - off[off.length - 1];
  const c = [];
  for (const b of blocks) for (let k = 0; k < b.n; k++) c.push(Math.min(hi, Math.max(lo, b.v)) + off[c.length]);
  const snap = (it, x) => (it.w === 2 ? Math.round(x) : Math.round(x - 0.5) + 0.5);
  lv.forEach((it, i) => {
    it.c = snap(it, c[i]);
    if (i) it.c = Math.max(it.c, lv[i - 1].c + (lv[i - 1].w + it.w) / 2);
    else it.c = Math.max(it.c, it.w / 2);
  });
  for (let i = lv.length - 1; i >= 0; i--) {
    const it = lv[i];
    it.c = Math.min(it.c, i === lv.length - 1 ? room - it.w / 2 : lv[i + 1].c - (lv[i + 1].w + it.w) / 2);
  }
}

function position(levels, room) {
  for (const lv of levels) {
    const span = lv.reduce((s, it) => s + it.w, 0);
    let x = Math.floor((room - span) / 2);
    for (const it of lv) { it.c = x + it.w / 2; x += it.w; }
  }
  const mean = (list) => list.reduce((s, y) => s + y.c, 0) / list.length;
  const sweep = (r, sides) => {
    const lv = levels[r];
    if (!lv.length) return;
    fit(lv, lv.map((it) => {
      const ns = sides.flatMap((s) => it[s]);
      return ns.length ? mean(ns) : it.c;
    }), room);
  };
  for (let it = 0; it < 6; it++) {
    for (let r = 1; r < levels.length; r++) sweep(r, ['up']);
    for (let r = levels.length - 2; r >= 0; r--) sweep(r, ['down']);
  }
  for (let r = 0; r < levels.length; r++) sweep(r, ['up', 'down']);
}

function score(levels, links, cross) {
  let bend = 0;
  let dummies = 0;
  for (const { path } of links) {
    dummies += path.length - 2;
    for (let i = 1; i < path.length; i++) bend += Math.abs(path[i].c - path[i - 1].c);
  }
  const wide = Math.max(...levels.map((lv) => lv.reduce((s, it) => s + it.w, 0)));
  return cross * 1000 + dummies * 4 + levels.length * 6 + bend + (wide > TRACKS ? 500 : 0);
}

function solve(g, edges) {
  let best = null;
  for (const room of [TRACKS, TRACKS - 2]) {
    for (const mode of MODES) {
      const lay = layers(g, mode, room);
      const { levels, links } = chains(g.nodes, edges, lay);
      const cross = order(levels);
      position(levels, TRACKS);
      const s = score(levels, links, cross);
      if (!best || s < best.s) best = { s, cross, levels, links, lay };
    }
    if (best.cross === 0) break;
  }
  return best;
}

function components(nodes, parents, kids) {
  const seen = new Set();
  const out = [];
  for (const n of nodes) {
    if (seen.has(n.id)) continue;
    const ids = [];
    const stack = [n.id];
    seen.add(n.id);
    while (stack.length) {
      const id = stack.pop();
      ids.push(id);
      for (const m of [...parents.get(id), ...kids.get(id)]) if (!seen.has(m)) { seen.add(m); stack.push(m); }
    }
    out.push(new Set(ids));
  }
  return out;
}

function laneLayout(index, level, laneId) {
  const nodes = index.tree.nodes.filter((n) => n.level === level && (n.path || 'core') === laneId);
  if (!nodes.length) return null;
  const inLane = new Set(nodes.map((n) => n.id));
  const order0 = new Map(nodes.map((n, i) => [n.id, i]));
  const specOrder = new Map(index.tree.specialties.map((s, i) => [s.id, i]));
  const parents = new Map(nodes.map((n) => [n.id, n.requires.filter((r) => inLane.has(r))]));
  const kids = new Map(nodes.map((n) => [n.id, []]));
  for (const n of nodes) for (const p of parents.get(n.id)) kids.get(p).push(n.id);
  const size = new Map();
  const sizeOf = (id) => {
    if (!size.has(id)) size.set(id, 1 + kids.get(id).reduce((s, k) => s + sizeOf(k), 0));
    return size.get(id);
  };
  const rank = (n) => [KIND_RANK[n.kind] ?? 2, specOrder.get(n.specialty) ?? 99, -sizeOf(n.id), order0.get(n.id)];
  const cmp = (a, b) => {
    const x = rank(a);
    const y = rank(b);
    for (let i = 0; i < x.length; i++) if (x[i] !== y[i]) return x[i] - y[i];
    return 0;
  };
  const edges = nodes.flatMap((n) => parents.get(n.id).map((p) => ({ from: p, to: n.id })));

  const blocks = components(nodes, parents, kids).map((ids) => {
    const members = nodes.filter((n) => ids.has(n.id));
    const own = edges.filter((e) => ids.has(e.to));
    const sol = solve({ nodes: members, parents, kids, byId: index.byId, cmp }, own);
    const all = sol.levels.flat();
    const min = Math.floor(Math.min(...all.map((it) => it.c - it.w / 2)));
    const max = Math.ceil(Math.max(...all.map((it) => it.c + it.w / 2)));
    for (const it of all) it.c -= min;
    return { sol, width: max - min, lead: [...members].sort(cmp)[0], size: members.length };
  });
  blocks.sort((a, b) => (KIND_RANK[a.lead.kind] ?? 2) - (KIND_RANK[b.lead.kind] ?? 2) || (a.size === 1) - (b.size === 1) || cmp(a.lead, b.lead));

  const place = new Map();
  const out = [];
  let top = 0;
  while (blocks.length) {
    const band = [blocks.shift()];
    let room = TRACKS - band[0].width;
    for (let i = 0; i < blocks.length && room > 0;) {
      if (blocks[i].width <= room && (blocks[i].size === 1) === (band[0].size === 1)) {
        room -= blocks[i].width;
        band.push(...blocks.splice(i, 1));
      } else i++;
    }
    let x = Math.floor(room / 2);
    for (const b of band) {
      b.sol.levels.forEach((lv, r) => lv.forEach((it) => {
        it.c += x;
        it.row = top + r;
        if (it.id) place.set(it.id, { row: it.row, x: (it.c - 1) / 2, c: it.c });
      }));
      for (const { e, path } of b.sol.links) out.push({ ...e, row: path[0].row, pts: path.map((it) => it.c) });
      x += b.width;
    }
    top += Math.max(...band.map((b) => b.sol.levels.length));
  }
  const rows = Array.from({ length: top }, () => []);
  for (const n of nodes) rows[place.get(n.id).row].push({ n, x: place.get(n.id).x });
  rows.forEach((r) => r.sort((a, b) => a.x - b.x));
  const outside = new Map(nodes.map((n) => [n.id, n.requires.filter((r) => !inLane.has(r))]));
  return { rows, place, edges: out, outside, cols: COLS, tracks: TRACKS };
}

export function edgeShape(e, X, yA, yB, gapTop, gapBot) {
  const segs = [];
  let x = X(e.pts[0]);
  let y = yA;
  for (let i = 0; i + 1 < e.pts.length; i++) {
    const t = gapTop(e.row + i);
    const b = gapBot(e.row + i);
    const nx = X(e.pts[i + 1]);
    if (t > y) segs.push(['L', x, y, x, t]);
    const m = (b - t) / 2;
    segs.push(x === nx ? ['L', x, t, x, b] : ['C', x, t, x, t + m, nx, b - m, nx, b]);
    x = nx;
    y = b;
  }
  if (yB > y) segs.push(['L', x, y, x, yB]);
  return segs;
}

export function levelLayout(index, level) {
  if (!cache.has(index)) cache.set(index, new Map());
  const memo = cache.get(index);
  if (!memo.has(level)) {
    const lanes = [{ id: 'core', name: 'Core', blurb: 'Anyone can take these.' }, ...index.tree.paths];
    memo.set(level, lanes.map((lane) => ({ ...lane, grid: laneLayout(index, level, lane.id) })).filter((l) => l.grid));
  }
  return memo.get(level);
}
