import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { indexTree, BIG_KINDS } from './rules.js';
import { levelLayout, edgeShape, TRACKS } from './tree-layout.js';

const tree = JSON.parse(readFileSync(new URL('../../../game/tree.json', import.meta.url), 'utf8'));
const index = indexTree(tree);
let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };
const fails = [];
const soft = (cond, msg) => { if (!cond) fails.push(msg); checks++; };

function sample(seg) {
  if (seg[0] === 'L') {
    const steps = Math.max(1, Math.ceil(Math.hypot(seg[3] - seg[1], seg[4] - seg[2]) / 3));
    return Array.from({ length: steps + 1 }, (_, i) => [seg[1] + (seg[3] - seg[1]) * i / steps, seg[2] + (seg[4] - seg[2]) * i / steps]);
  }
  const [, x0, y0, x1, y1, x2, y2, x3, y3] = seg;
  const pts = [];
  for (let i = 0; i <= 24; i++) {
    const t = i / 24;
    const a = (1 - t) ** 3;
    const b = 3 * (1 - t) ** 2 * t;
    const c = 3 * (1 - t) * t * t;
    const d = t ** 3;
    pts.push([a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3]);
  }
  return pts;
}

const orient = (p, q, r) => (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]);
const segHit = (a, b, c, d) => orient(a, b, c) * orient(a, b, d) < 0 && orient(c, d, a) * orient(c, d, b) < 0;

function geometry(grid, laneW) {
  const tw = laneW / TRACKS;
  const X = (c) => c * tw;
  const boxes = new Map();
  const tops = [];
  const bottoms = [];
  let y = 0;
  grid.rows.forEach((row, r) => {
    tops[r] = y;
    let h = 0;
    for (const { n } of row) {
      const big = BIG_KINDS.has(n.kind);
      const lines = Math.ceil(n.name.length / (laneW < 340 ? 9 : 11));
      const nh = (big ? 70 + 12 : 58) + lines * 13 + 12 + (n.requires.some((q) => !grid.place.has(q)) ? 16 : 0);
      const c = grid.place.get(n.id).c;
      boxes.set(n.id, { x1: X(c) - tw + 3, x2: X(c) + tw - 3, y1: y, y2: y + nh, row: r });
      h = Math.max(h, nh);
    }
    bottoms[r] = y + h;
    y += h + 30;
  });
  const paths = grid.edges.map((e) => {
    const segs = edgeShape(e, X, boxes.get(e.from).y2 + 1, boxes.get(e.to).y1, (r) => bottoms[r] + 2, (r) => tops[r + 1]);
    const pts = [];
    for (const s of segs) for (const p of sample(s)) if (!pts.length || pts[pts.length - 1][0] !== p[0] || pts[pts.length - 1][1] !== p[1]) pts.push(p);
    return { e, pts };
  });
  return { boxes, paths };
}

function audit(grid, laneW) {
  const { boxes, paths } = geometry(grid, laneW);
  let cross = 0;
  let behind = 0;
  let overlap = 0;
  const list = [...boxes.entries()];
  for (let i = 0; i < list.length; i++) {
    for (let j = i + 1; j < list.length; j++) {
      const a = list[i][1];
      const b = list[j][1];
      if (a.x1 < b.x2 && b.x1 < a.x2 && a.y1 < b.y2 && b.y1 < a.y2) overlap++;
    }
  }
  for (const n of list) {
    const b = n[1];
    if (b.x1 < -0.01 || b.x2 > laneW + 0.01) overlap++;
  }
  for (let i = 0; i < paths.length; i++) {
    for (let j = i + 1; j < paths.length; j++) {
      const A = paths[i];
      const B = paths[j];
      const shared = [A.e.from, A.e.to].filter((id) => id === B.e.from || id === B.e.to);
      const nearShared = (p) => shared.some((id) => {
        const b = boxes.get(id);
        return p[0] > b.x1 - 8 && p[0] < b.x2 + 8 && p[1] > b.y1 - 8 && p[1] < b.y2 + 8;
      });
      let hit = false;
      for (let a = 1; a < A.pts.length && !hit; a++) {
        if (nearShared(A.pts[a])) continue;
        for (let b = 1; b < B.pts.length; b++) {
          if (segHit(A.pts[a - 1], A.pts[a], B.pts[b - 1], B.pts[b])) { hit = true; break; }
        }
      }
      if (hit) cross++;
    }
  }
  for (const { e, pts } of paths) {
    for (const [id, b] of boxes) {
      if (id === e.from || id === e.to) continue;
      if (pts.some((p) => p[0] > b.x1 - 8 && p[0] < b.x2 + 8 && p[1] > b.y1 && p[1] < b.y2)) { behind++; break; }
    }
  }
  return { cross, behind, overlap };
}

const levels = ['prep', 'college', 'pro'];
const t0 = performance.now();
const views = levels.map((lv) => [lv, levelLayout(index, lv)]);
const ms = performance.now() - t0;
let lanes = 0;
for (const [lv, lanesOf] of views) {
  for (const lane of lanesOf) {
    const g = lane.grid;
    lanes++;
    const want = tree.nodes.filter((n) => n.level === lv && (n.path || 'core') === lane.id);
    ok(g.place.size === want.length, `${lv}/${lane.id} places every node`);
    const inLane = new Set(want.map((n) => n.id));
    ok(g.edges.length === want.reduce((s, n) => s + n.requires.filter((r) => inLane.has(r)).length, 0), `${lv}/${lane.id} draws every edge`);
    for (const e of g.edges) {
      ok(g.place.get(e.from).row < g.place.get(e.to).row, `${lv}/${lane.id} ${e.from} above ${e.to}`);
      ok(e.pts.length === g.place.get(e.to).row - g.place.get(e.from).row + 1, `${lv}/${lane.id} ${e.from} route spans rows`);
    }
    for (const row of g.rows) for (const { n, x } of row) ok(Number.isInteger(x * 2) && x >= 0 && x * 2 + 2 <= TRACKS, `${lv}/${lane.id} ${n.id} on grid`);
    for (const w of [322, 380]) {
      const r = audit(g, w);
      soft(r.cross === 0, `${lv}/${lane.id} at ${w}px: ${r.cross} crossings`);
      soft(r.behind === 0, `${lv}/${lane.id} at ${w}px: ${r.behind} edges behind nodes`);
      soft(r.overlap === 0, `${lv}/${lane.id} at ${w}px: ${r.overlap} node overlaps`);
    }
  }
}
ok(lanes === 18, 'eighteen lane views');
const again = JSON.stringify(levelLayout(indexTree(tree), 'pro').map((l) => l.grid.edges));
ok(again === JSON.stringify(views[2][1].map((l) => l.grid.edges)), 'deterministic');
console.log(`tree-layout: ${checks} checks ok, layout ${ms.toFixed(1)}ms for all levels`);
assert.deepEqual(fails, []);
