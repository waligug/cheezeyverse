import { axisTicks } from './line.js?v=889e4fb822';

const NS = 'http://www.w3.org/2000/svg';

function el(tag, attrs = {}, parent) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) node.setAttribute(k, v);
  if (parent) parent.append(node);
  return node;
}

export function barLayout(rows, keys, { width = 320, height = 200, pad = { l: 8, r: 44, t: 12, b: 26 }, gap = 0.28, format = String } = {}) {
  const ups = rows.map((r) => keys.reduce((s, k) => s + Math.max(0, Number(r.values?.[k]) || 0), 0));
  const downs = rows.map((r) => keys.reduce((s, k) => s + Math.min(0, Number(r.values?.[k]) || 0), 0));
  let hi = Math.max(1, ...ups);
  let lo = Math.min(0, ...downs);
  hi *= 1.08;
  if (lo < 0) lo *= 1.15;
  const ticks = axisTicks(lo, hi, format);
  lo = Math.min(lo, ticks[0]?.v ?? lo);
  hi = Math.max(hi, ticks[ticks.length - 1]?.v ?? hi);
  const plotW = width - pad.l - pad.r;
  const plotH = height - pad.t - pad.b;
  const y = (v) => pad.t + ((hi - v) / (hi - lo)) * plotH;
  const slot = rows.length ? plotW / rows.length : plotW;
  const w = Math.max(4, slot * (1 - gap));
  const bars = rows.map((r, i) => {
    let up = 0;
    let down = 0;
    const segs = [];
    for (const k of keys) {
      const v = Number(r.values?.[k]) || 0;
      if (!v) continue;
      const from = v > 0 ? up : down;
      const to = from + v;
      if (v > 0) up = to; else down = to;
      const top = y(Math.max(from, to));
      segs.push({ key: k, value: v, y: top, h: Math.max(0.5, Math.abs(y(from) - y(to))) });
    }
    return { x: pad.l + i * slot + (slot - w) / 2, w, label: r.label, total: up + down, up, down, segs, row: r };
  });
  return { bars, zeroY: y(0), ticks: ticks.map((t) => ({ ...t, y: y(t.v) })), lo, hi, width, height, pad };
}

export function stackedBars(root, { rows, keys, labels = {}, format = (v) => String(v), height = 210, label = 'Bar chart', onSelect = () => {} }) {
  root.classList.add('bc');
  let current = rows.length - 1;
  const draw = () => {
    const width = Math.max(260, Math.round(root.clientWidth || 320));
    const L = barLayout(rows, keys, { width, height, format });
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: 'bc-svg' });
    for (const t of L.ticks) {
      el('line', { x1: L.pad.l, x2: width - L.pad.r + 4, y1: t.y, y2: t.y, class: 'bc-grid' }, svg);
      const tx = el('text', { x: width - 4, y: t.y + 4, class: 'bc-axis', 'text-anchor': 'end' }, svg);
      tx.textContent = t.text;
    }
    el('line', { x1: L.pad.l, x2: width - L.pad.r + 4, y1: L.zeroY, y2: L.zeroY, class: 'bc-zero' }, svg);
    const every = Math.max(1, Math.ceil(rows.length / Math.max(1, Math.floor((width - 60) / 56))));
    L.bars.forEach((b, i) => {
      const g = el('g', { class: 'bc-bar' + (i === current ? ' on' : ''), 'data-i': i }, svg);
      for (const s of b.segs) el('rect', { x: b.x, y: s.y, width: b.w, height: s.h, rx: 1.5, class: 'bc-seg src-' + s.key }, g);
      el('rect', { x: b.x - 3, y: L.pad.t, width: b.w + 6, height: height - L.pad.t - 4, class: 'bc-hit', 'data-i': i }, g);
      const title = el('title', {}, g);
      title.textContent = b.label + ': ' + (b.total >= 0 ? '+' : '') + format(b.total) + ' fans';
      if ((rows.length - 1 - i) % every === 0) {
        const t = el('text', { x: b.x + b.w / 2, y: height - 8, class: 'bc-x' + (i === current ? ' on' : ''), 'text-anchor': 'middle' }, svg);
        t.textContent = b.label;
      }
    });
    root.replaceChildren(svg);
  };
  const pick = (i) => {
    if (i == null || Number.isNaN(i) || i === current) return;
    current = i;
    draw();
    onSelect(current, rows[current]);
  };
  root.onclick = (e) => { const i = e.target.closest('[data-i]')?.dataset.i; if (i != null) pick(Number(i)); };
  root.onpointerover = (e) => { if (e.pointerType === 'mouse') { const i = e.target.closest('[data-i]')?.dataset.i; if (i != null) pick(Number(i)); } };
  root.tabIndex = 0;
  root.onkeydown = (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    pick(Math.min(rows.length - 1, Math.max(0, current + d)));
  };
  draw();
  root._ro?.disconnect();
  let lastW = root.clientWidth;
  const ro = new ResizeObserver(() => { if (Math.abs(root.clientWidth - lastW) > 4) { lastW = root.clientWidth; draw(); } });
  ro.observe(root);
  root._ro = ro;
  onSelect(current, rows[current]);
  return { select: pick, labels };
}
