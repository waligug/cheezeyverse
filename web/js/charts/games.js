import { esc } from '../lib/dom.js';

const NS = 'http://www.w3.org/2000/svg';

function el(tag, attrs, parent) {
  const node = document.createElementNS(NS, tag);
  for (const k in attrs) if (attrs[k] != null) node.setAttribute(k, attrs[k]);
  if (parent) parent.append(node);
  return node;
}

export function gameChart(root, { games, value, avg, label = 'Games', format = (v) => String(Math.round(v)), high = () => false, height = 170 }) {
  root.classList.add('gc');
  const draw = () => {
    const width = Math.max(260, Math.round(root.clientWidth || 320));
    const pad = { l: 6, r: 30, t: 14, b: 22 };
    const vals = games.map(value);
    const top = Math.max(1, ...vals, ...avg) * 1.08;
    const inner = width - pad.l - pad.r;
    const slot = inner / Math.max(games.length, 1);
    const barW = Math.max(2, Math.min(16, slot * 0.68));
    const y = (v) => pad.t + (1 - v / top) * (height - pad.t - pad.b);
    const x = (i) => pad.l + slot * i + slot / 2;
    const svg = el('svg', { viewBox: `0 0 ${width} ${height}`, width, height, role: 'img', 'aria-label': label, class: 'gc-svg' });
    for (const f of [0.5, 1]) {
      const v = (top / 1.08) * f;
      el('line', { x1: pad.l, x2: width - pad.r + 4, y1: y(v), y2: y(v), class: 'gc-grid' }, svg);
      el('text', { x: width - 2, y: y(v) + 4, 'text-anchor': 'end', class: 'gc-axis' }, svg).textContent = format(v);
    }
    el('line', { x1: pad.l, x2: width - pad.r + 4, y1: y(0), y2: y(0), class: 'gc-base' }, svg);
    let bars = '';
    games.forEach((g, i) => {
      const h = Math.max(1.5, y(0) - y(vals[i]));
      const cls = high(g) ? 'gc-bar hi' : g.tm > g.op ? 'gc-bar w' : 'gc-bar l';
      bars += `<rect class="${cls}" x="${(x(i) - barW / 2).toFixed(1)}" y="${(y(0) - h).toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="${Math.min(3, barW / 3).toFixed(1)}"><title>${esc(g.label)}: ${esc(format(vals[i]))}</title></rect>`;
    });
    const group = el('g', {}, svg);
    group.innerHTML = bars;
    if (avg.length > 1) {
      el('path', { d: 'M' + avg.map((v, i) => x(i).toFixed(1) + ',' + y(v).toFixed(1)).join(' L'), class: 'gc-avg' }, svg);
    }
    const ticks = Math.min(games.length, Math.max(2, Math.floor(inner / 90)));
    for (let k = 0; k < ticks; k++) {
      const i = Math.round((k * (games.length - 1)) / Math.max(ticks - 1, 1));
      el('text', { x: x(i), y: height - 6, 'text-anchor': k === 0 ? 'start' : k === ticks - 1 ? 'end' : 'middle', class: 'gc-x' }, svg).textContent = games[i].short;
    }
    root.replaceChildren(svg);
  };
  draw();
  let lastW = root.clientWidth;
  root._ro?.disconnect();
  root._ro = new ResizeObserver(() => {
    if (Math.abs(root.clientWidth - lastW) > 4) { lastW = root.clientWidth; requestAnimationFrame(draw); }
  });
  root._ro.observe(root);
}

export function stackBar(parts, label) {
  const total = parts.reduce((a, p) => a + p.value, 0) || 1;
  return `<div class="stack-bar" role="img" aria-label="${esc(label)}">${parts.map((p) => `<span class="sb-${p.key}" style="flex-grow:${(p.value / total).toFixed(4)}"></span>`).join('')}</div>`;
}
