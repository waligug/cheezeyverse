const COLS = 3;
const cache = new Map();

function laneLayout(index, level, laneId) {
  const nodes = index.tree.nodes.filter((n) => n.level === level && (n.path || 'core') === laneId);
  const inLane = new Set(nodes.map((n) => n.id));
  const depth = new Map();
  const depthOf = (n) => {
    if (depth.has(n.id)) return depth.get(n.id);
    depth.set(n.id, 0);
    const parents = n.requires.filter((r) => inLane.has(r));
    const d = parents.length ? Math.max(...parents.map((r) => depthOf(index.byId.get(r)) + 1)) : 0;
    depth.set(n.id, d);
    return d;
  };
  nodes.forEach(depthOf);
  const specOrder = new Map(index.tree.specialties.map((s, i) => [s.id, i]));
  const x = new Map();
  const rows = [];
  const maxDepth = Math.max(-1, ...depth.values());
  for (let d = 0; d <= maxDepth; d++) {
    const list = nodes.filter((n) => depth.get(n.id) === d).map((n, i) => {
      const parents = n.requires.filter((r) => x.has(r));
      const bary = parents.length ? parents.reduce((s, r) => s + x.get(r), 0) / parents.length : i / 100;
      return { n, key: [n.kind === 'signature' ? 50 : specOrder.get(n.specialty) ?? 99, bary] };
    });
    list.sort((a, b) => a.key[0] - b.key[0] || a.key[1] - b.key[1]);
    for (let i = 0; i < list.length; i += COLS) {
      const chunk = list.slice(i, i + COLS).map((e) => e.n);
      chunk.forEach((n, c) => x.set(n.id, (c + 0.5) / chunk.length));
      rows.push({ nodes: chunk, depthStart: i === 0 && d > 0 });
    }
  }
  return rows;
}

export function levelLayout(index, level) {
  if (!cache.has(level)) {
    const lanes = [{ id: 'core', name: 'Core', blurb: 'Anyone can take these.' }, ...index.tree.paths];
    cache.set(level, lanes.map((lane) => ({ ...lane, rows: laneLayout(index, level, lane.id) })).filter((l) => l.rows.length));
  }
  return cache.get(level);
}
