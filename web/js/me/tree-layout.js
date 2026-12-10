export const COLS = 4;
const cache = new Map();
const KIND_RANK = { path: 0, specialty: 1, node: 2, signature: 3 };
const MODES = ['linked', 'dfs', 'roots', 'up-linked', 'up-dfs'];
const half = (v) => Math.round(v * 2) / 2;

function pack(items, cols) {
  items.sort((a, b) => a.want - b.want || a.order - b.order);
  let prev = -Infinity;
  for (const it of items) {
    it.x = Math.max(0, it.want, prev + 1);
    prev = it.x;
  }
  let next = Infinity;
  for (let i = items.length - 1; i >= 0; i--) {
    items[i].x = Math.min(items[i].x, cols - 1, next - 1);
    next = items[i].x;
  }
  if (items.length && items[0].x < 0) items.forEach((it, i) => { it.x = i; });
  return items;
}

function layers(g, cols, mode) {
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
  const place = new Map();
  let rows = 0;
  let left = [...g.nodes];
  for (let r = 0; left.length; r++) {
    const ready = left.filter((n) => P.get(n.id).every((p) => place.has(p) && place.get(p).row < r));
    const lastRow = (n) => Math.max(...P.get(n.id).map((p) => place.get(p).row));
    const linked = ready.filter((n) => P.get(n.id).length).sort((a, b) => lastRow(a) - lastRow(b) || g.cmp(a, b));
    const roots = ready.filter((n) => !P.get(n.id).length).sort(g.cmp);
    let pool = mode.endsWith('roots') ? [...roots, ...linked] : [...linked, ...roots];
    if (mode.endsWith('dfs')) pool = pool.sort((a, b) => pre.get(a.id) - pre.get(b.id));
    const take = pool.slice(0, cols);
    const groups = new Map();
    const items = take.map((n) => {
      const ps = P.get(n.id);
      const it = { n, order: pre.get(n.id), want: ps.length ? ps.reduce((s, p) => s + place.get(p).x, 0) / ps.length : null };
      if (it.want != null) {
        const key = ps.join('|');
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(it);
      }
      return it;
    });
    for (const list of groups.values()) list.forEach((it, j) => { it.want = half(it.want + j - (list.length - 1) / 2); });
    const free = items.filter((it) => it.want == null);
    const used = items.filter((it) => it.want != null);
    free.forEach((it, j) => {
      it.want = used.length ? cols - free.length + j : half((cols - free.length) / 2 + j);
    });
    for (const it of pack(items, cols)) place.set(it.n.id, { row: r, x: it.x });
    const taken = new Set(take.map((n) => n.id));
    left = left.filter((n) => !taken.has(n.id));
    rows = r + 1;
  }
  if (up) for (const v of place.values()) v.row = rows - 1 - v.row;
  return { place, rows };
}

function segments(a, b) {
  const y = b.row - 0.5 + a.x * 0.01;
  return [[a.x, a.row, a.x, y], [a.x, y, b.x, y], [b.x, y, b.x, b.row]];
}

function hits(s, t) {
  const [h, v] = s[1] === s[3] ? [s, t] : [t, s];
  if (h[1] !== h[3] || v[0] !== v[2]) return false;
  const x = v[0];
  const y = h[1];
  return x > Math.min(h[0], h[2]) + 0.01 && x < Math.max(h[0], h[2]) - 0.01 && y > Math.min(v[1], v[3]) + 0.01 && y < Math.max(v[1], v[3]) - 0.01;
}

function cost(edges, lay) {
  let long = 0;
  let cross = 0;
  const spans = edges.map((e) => ({ e, a: lay.place.get(e.from), b: lay.place.get(e.to) }));
  const segs = spans.map(({ a, b }) => segments(a, b));
  const byRow = new Map();
  for (const v of lay.place.values()) { if (!byRow.has(v.row)) byRow.set(v.row, []); byRow.get(v.row).push(v.x); }
  const clear = (u, a, b) => { for (let r = a.row + 1; r < b.row; r++) if ((byRow.get(r) || []).some((x) => Math.abs(x - u) < 0.5)) return false; return true; };
  for (const { a, b } of spans) {
    long += b.row - a.row - 1;
    if (b.row - a.row > 1 && !clear(a.x, a, b) && !clear(b.x, a, b)) long += 2;
  }
  for (let i = 0; i < segs.length; i++) {
    for (let j = i + 1; j < segs.length; j++) {
      if (spans[i].e.from === spans[j].e.from || spans[i].e.to === spans[j].e.to) continue;
      for (const s of segs[i]) for (const t of segs[j]) if (hits(s, t)) cross++;
    }
  }
  return long * 6 + cross * 4 + lay.rows;
}

function permutations(list) {
  if (list.length < 2) return [list];
  return list.flatMap((x, i) => permutations([...list.slice(0, i), ...list.slice(i + 1)]).map((rest) => [x, ...rest]));
}

function refine(lay, edges) {
  for (let pass = 0; pass < 2; pass++) {
    for (let r = 0; r < lay.rows; r++) {
      const ids = [...lay.place].filter(([, v]) => v.row === r).map(([id]) => id);
      if (ids.length < 2) continue;
      const xs = ids.map((id) => lay.place.get(id).x);
      let best = cost(edges, lay);
      let keep = xs;
      for (const perm of permutations(xs)) {
        ids.forEach((id, i) => { lay.place.get(id).x = perm[i]; });
        const c = cost(edges, lay);
        if (c < best - 0.001) { best = c; keep = perm; }
      }
      ids.forEach((id, i) => { lay.place.get(id).x = keep[i]; });
    }
  }
  return lay;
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

function laneLayout(index, level, laneId, cols) {
  const nodes = index.tree.nodes.filter((n) => n.level === level && (n.path || 'core') === laneId);
  if (!nodes.length) return null;
  const inLane = new Set(nodes.map((n) => n.id));
  const order = new Map(nodes.map((n, i) => [n.id, i]));
  const specOrder = new Map(index.tree.specialties.map((s, i) => [s.id, i]));
  const parents = new Map(nodes.map((n) => [n.id, n.requires.filter((r) => inLane.has(r))]));
  const kids = new Map(nodes.map((n) => [n.id, []]));
  for (const n of nodes) for (const p of parents.get(n.id)) kids.get(p).push(n.id);
  const size = new Map();
  const sizeOf = (id) => {
    if (!size.has(id)) size.set(id, 1 + kids.get(id).reduce((s, k) => s + sizeOf(k), 0));
    return size.get(id);
  };
  const rank = (n) => [KIND_RANK[n.kind] ?? 2, specOrder.get(n.specialty) ?? 99, -sizeOf(n.id), order.get(n.id)];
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
    const g = { nodes: members, parents, kids, byId: index.byId, cmp };
    const lay = MODES.map((m) => refine(layers(g, cols, m), own)).reduce((a, b) => (cost(own, b) < cost(own, a) ? b : a));
    const xs = [...lay.place.values()].map((v) => v.x);
    const min = Math.min(...xs);
    for (const v of lay.place.values()) v.x -= min;
    return { lay, width: Math.max(...xs) - min + 1, lead: [...members].sort(cmp)[0], size: members.length };
  });
  blocks.sort((a, b) => (KIND_RANK[a.lead.kind] ?? 2) - (KIND_RANK[b.lead.kind] ?? 2) || (a.size === 1) - (b.size === 1) || cmp(a.lead, b.lead));

  const place = new Map();
  let top = 0;
  while (blocks.length) {
    const band = [blocks.shift()];
    let room = cols - band[0].width;
    for (let i = 0; i < blocks.length && room > 0;) {
      if (blocks[i].width <= room && (blocks[i].size === 1) === (band[0].size === 1)) {
        room -= blocks[i].width;
        band.push(...blocks.splice(i, 1));
      } else i++;
    }
    let x = half(room / 2);
    for (const b of band) {
      for (const [id, v] of b.lay.place) place.set(id, { row: top + v.row, x: x + v.x });
      x += b.width;
    }
    top += Math.max(...band.map((b) => b.lay.rows));
  }
  const rows = Array.from({ length: top }, () => []);
  for (const n of nodes) rows[place.get(n.id).row].push({ n, x: place.get(n.id).x });
  rows.forEach((r) => r.sort((a, b) => a.x - b.x));
  const outside = new Map(nodes.map((n) => [n.id, n.requires.filter((r) => !inLane.has(r))]));
  return { rows, place, edges, outside, cols };
}

export function levelLayout(index, level, cols = COLS) {
  const key = level + ':' + cols;
  if (!cache.has(key)) {
    const lanes = [{ id: 'core', name: 'Core', blurb: 'Anyone can take these.' }, ...index.tree.paths];
    cache.set(key, lanes.map((lane) => ({ ...lane, grid: laneLayout(index, level, lane.id, cols) })).filter((l) => l.grid));
  }
  return cache.get(key);
}
