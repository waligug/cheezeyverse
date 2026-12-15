import { esc } from '../lib/dom.js?v=fe694eb2db';

const NS = 'http://www.w3.org/2000/svg';

function el(tag, attrs, parent) {
  const node = document.createElementNS(NS, tag);
  for (const k in attrs) if (attrs[k] != null) node.setAttribute(k, attrs[k]);
  if (parent) parent.append(node);
  return node;
}

export function gameChart(root, { games, value, avg, label = 'Games', name = '', format = (v) => String(Math.round(v)), high = () => false, height = 170 }) {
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
    const step = Math.max(1, Math.ceil(games.length / Math.max(2, Math.floor(inner / 96))));
    for (let i = games.length - 1; i >= 0; i -= step) {
      const at = x(i);
      el('text', { x: at < 22 ? pad.l : at, y: height - 6, 'text-anchor': at < 22 ? 'start' : 'middle', class: 'gc-x' }, svg).textContent = games[i].short;
    }
    const mark = el('line', { y1: pad.t, y2: y(0), class: 'gc-mark', visibility: 'hidden' }, svg);
    const tip = document.createElement('div');
    tip.className = 'gc-tip';
    tip.hidden = true;
    root.replaceChildren(svg, tip);
    const show = (event) => {
      const box = svg.getBoundingClientRect();
      const px = ((event.clientX - box.left) / box.width) * width;
      const i = Math.min(games.length - 1, Math.max(0, Math.floor((px - pad.l) / slot)));
      const g = games[i];
      if (!g) return;
      mark.setAttribute('x1', x(i)); mark.setAttribute('x2', x(i)); mark.setAttribute('visibility', 'visible');
      const result = g.tm != null && g.op != null ? (g.tm > g.op ? 'W ' : 'L ') + g.tm + '-' + g.op : '';
      tip.innerHTML = `<b>${esc(g.label)}</b>${result ? `<span class="muted">${esc(result)}</span>` : ''}<span>${esc(name)} <b>${esc(format(vals[i]))}</b>${high(g) ? ' <em>Career high</em>' : ''}</span>${avg[i] != null ? `<span class="muted">5 game avg ${esc(avg[i].toFixed(1))}</span>` : ''}`;
      tip.hidden = false;
      const left = (x(i) / width) * box.width;
      const tw = tip.offsetWidth;
      tip.style.left = Math.min(Math.max(0, left - tw / 2), box.width - tw) + 'px';
    };
    const hide = () => { tip.hidden = true; mark.setAttribute('visibility', 'hidden'); };
    svg.addEventListener('pointermove', show);
    svg.addEventListener('pointerdown', show);
    svg.addEventListener('pointerleave', (e) => { if (e.pointerType === 'mouse') hide(); });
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
