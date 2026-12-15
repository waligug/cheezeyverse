const NS = 'http://www.w3.org/2000/svg';
const LEVEL_COLOR = { prep: 'var(--prep)', college: 'var(--college)', pro: 'var(--pro)' };
const LEVEL_NAME = { prep: 'PREP', college: 'COLLEGE', pro: 'PRO' };

function el(tag, attrs = {}, parent) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) node.setAttribute(k, v);
  if (parent) parent.append(node);
  return node;
}

function niceRange(values, floorZero) {
  let lo = Math.min(...values);
  let hi = Math.max(...values);
  if (floorZero) lo = 0;
  if (hi === lo) { hi += 1; lo = Math.max(0, lo - 1); }
  const pad = (hi - lo) * 0.12;
  return [floorZero ? 0 : Math.max(0, lo - pad), hi + pad];
}

export function axisTicks(lo, hi, format) {
  const base = 10 ** Math.floor(Math.log10((hi - lo) / 3 || 1));
  for (const m of [1, 2, 2.5, 5, 10, 20, 25, 50, 100]) {
    const step = base * m;
    if (step < (hi - lo) / 4) continue;
    const ticks = [];
    const first = Math.ceil(lo / step - 1e-9);
    for (let k = first; k * step <= hi + 1e-9; k++) {
      const v = Number((k * step).toPrecision(12)) + 0;
      ticks.push({ v, text: String(format(v, true)) });
    }
    if (ticks.length && new Set(ticks.map((t) => t.text)).size === ticks.length) return ticks;
  }
  return [{ v: lo, text: String(format(lo, true)) }];
}

function runs(points) {
  const out = [];
  points.forEach((p, i) => {
    const last = out[out.length - 1];
    if (last && last.level === p.level) last.to = i; else out.push({ level: p.level, from: i, to: i });
  });
  return out;
}

export function lineChart(root, { points, format = (v) => v, selected = points.length - 1, onSelect = () => {}, height = 190, floorZero = true, label = 'Chart', animate = true }) {
  root.classList.add('lc');
  let current = selected;
  let drawn = false;
  const draw = () => {
    const width = Math.max(240, Math.round(root.clientWidth || 320));
    const pad = { l: 10, r: 38, t: 26, b: 28 };
    const values = points.map((p) => p.value);
    const [lo, hi] = niceRange(values, floorZero);
    const step = points.length > 1 ? (width - pad.l - pad.r) / (points.length - 1) : 0;
    const x = (i) => (points.length > 1 ? pad.l + 14 + i * ((width - pad.l - pad.r - 28) / (points.length - 1)) : width / 2);
    const y = (v) => pad.t + (1 - (v - lo) / (hi - lo)) * (height - pad.t - pad.b);
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: animate && !drawn ? 'lc-svg lc-intro' : 'lc-svg' });
    const defs = el('defs', {}, svg);
    for (const lv of Object.keys(LEVEL_COLOR)) {
      const g = el('linearGradient', { id: 'lc-fill-' + lv, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
      el('stop', { offset: '0', 'stop-color': LEVEL_COLOR[lv], 'stop-opacity': '.28' }, g);
      el('stop', { offset: '1', 'stop-color': LEVEL_COLOR[lv], 'stop-opacity': '0' }, g);
    }
    const half = points.length > 1 ? (x(1) - x(0)) / 2 : width / 2;
    for (const r of runs(points)) {
      const left = r.from === 0 ? 0 : x(r.from) - half;
      const right = r.to === points.length - 1 ? width - pad.r + 8 : x(r.to) + half;
      el('rect', { x: left, y: 0, width: right - left, height: height - pad.b + 6, class: 'lc-band lv-' + r.level }, svg);
      const t = el('text', { x: left + 8, y: 13, class: 'lc-band-label' }, svg);
      t.textContent = LEVEL_NAME[r.level] || r.level;
    }
    for (const { v, text } of axisTicks(lo, hi, format)) {
      el('line', { x1: pad.l, x2: width - pad.r + 4, y1: y(v), y2: y(v), class: 'lc-grid' }, svg);
      const t = el('text', { x: width - 4, y: y(v) + 4, class: 'lc-axis', 'text-anchor': 'end' }, svg);
      t.textContent = text;
    }
    const list = runs(points);
    list.forEach((r, ri) => {
      if (ri > 0) {
        const a = r.from - 1;
        el('line', { x1: x(a), y1: y(points[a].value), x2: x(r.from), y2: y(points[r.from].value), class: 'lc-bridge', pathLength: 1 }, svg);
      }
      const seg = points.slice(r.from, r.to + 1).map((p, i) => [x(r.from + i), y(p.value)]);
      if (seg.length > 1) {
        const base = y(lo);
        el('path', { d: `M${seg[0][0]},${base} L${seg.map((s) => s.join(',')).join(' L')} L${seg[seg.length - 1][0]},${base} Z`, fill: `url(#lc-fill-${r.level})`, class: 'lc-area' }, svg);
        el('path', { d: 'M' + seg.map((s) => s.join(',')).join(' L'), class: 'lc-line lv-' + r.level, pathLength: 1 }, svg);
      }
    });
    points.forEach((p, i) => {
      const t = el('text', { x: x(i), y: height - 8, class: 'lc-x' + (i === current ? ' on' : ''), 'text-anchor': 'middle' }, svg);
      t.textContent = p.tick ?? p.label;
      if (p.mark) {
        const star = el('g', { class: 'lc-star', transform: `translate(${x(i)},${y(p.value) - 15})` }, svg);
        el('path', { d: 'M0,-5 L1.5,-1.5 L5,-1.5 L2.2,.8 L3.2,4.5 L0,2.3 L-3.2,4.5 L-2.2,.8 L-5,-1.5 L-1.5,-1.5 Z' }, star);
      }
    });
    if (points[current]) {
      el('line', { x1: x(current), x2: x(current), y1: pad.t - 6, y2: height - pad.b + 4, class: 'lc-cursor' }, svg);
    }
    points.forEach((p, i) => {
      el('circle', { cx: x(i), cy: y(p.value), r: i === current ? 6.5 : 4, class: 'lc-dot lv-' + p.level + (i === current ? ' on' : ''), style: `--d:${i * 60}ms` }, svg);
    });
    points.forEach((p, i) => {
      const w = points.length > 1 ? Math.max(step, 28) : width;
      const hit = el('rect', { x: x(i) - w / 2, y: 0, width: w, height, class: 'lc-hit', 'data-i': i }, svg);
      const title = el('title', {}, hit);
      title.textContent = p.label + ': ' + format(p.value);
    });
    root.replaceChildren(svg);
    drawn = true;
  };
  const pick = (i) => {
    if (i === current || i == null || Number.isNaN(i)) return;
    current = i;
    draw();
    onSelect(current, points[current]);
  };
  root.onpointerover = (e) => { if (e.pointerType === 'mouse' && e.target.dataset?.i) pick(Number(e.target.dataset.i)); };
  root.onclick = (e) => { if (e.target.dataset?.i) pick(Number(e.target.dataset.i)); };
  root.tabIndex = 0;
  root.onkeydown = (e) => {
    const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!d) return;
    e.preventDefault();
    pick(Math.min(points.length - 1, Math.max(0, current + d)));
  };
  draw();
  let lastW = root.clientWidth;
  root._ro?.disconnect();
  const ro = new ResizeObserver(() => { if (Math.abs(root.clientWidth - lastW) > 4) { lastW = root.clientWidth; draw(); } });
  ro.observe(root);
  root._ro = ro;
  onSelect(current, points[current]);
  return { select: pick };
}
