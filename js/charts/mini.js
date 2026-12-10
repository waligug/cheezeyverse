import { html, raw } from '../lib/dom.js?v=fe694eb2db';

export function sparkline(values, { w = 64, h = 18, cls = '' } = {}) {
  if (values.length < 2) return '';
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  const pts = values.map((v, i) => [((i / (values.length - 1)) * (w - 4) + 2).toFixed(1), (h - 3 - ((v - lo) / span) * (h - 6)).toFixed(1)]);
  const last = pts[pts.length - 1];
  return raw(`<svg class="spark ${cls}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true"><polyline points="${pts.map((p) => p.join(',')).join(' ')}"/><circle cx="${last[0]}" cy="${last[1]}" r="2"/></svg>`);
}

export function meter(value, { max = 100, compare = null, label = '', text = '' } = {}) {
  const w = Math.max(0, Math.min(100, (value / max) * 100));
  const c = compare == null ? null : Math.max(0, Math.min(100, (compare / max) * 100));
  return html`<div class="meter" role="img" aria-label="${label} ${text}">
    <span class="meter-fill" style="--w:${w.toFixed(1)}%"></span>${c == null ? '' : html`<span class="meter-mark" style="--at:${c.toFixed(1)}%"></span>`}</div>`;
}

export function delta(now, before, { digits = 1, scale = 1, suffix = '' } = {}) {
  if (now == null || before == null) return html`<span class="delta flat">first season</span>`;
  const diff = (now - before) * scale;
  const shown = Math.abs(diff).toFixed(digits);
  if (Number(shown) === 0) return html`<span class="delta flat">same as last season</span>`;
  const up = diff > 0;
  return html`<span class="delta ${up ? 'up' : 'down'}"><span aria-hidden="true">${up ? '▲' : '▼'}</span><span class="sr-only">${up ? 'up' : 'down'}</span> ${shown}${suffix}</span>`;
}
