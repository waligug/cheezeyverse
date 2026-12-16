import { shade } from './pixel.js?v=0d6f0f46e0';
import { ramp } from './avatar-palette.js?v=0b2b25e484';
import { earAnchors, headRow } from './avatar-parts.js?v=ee26a4f724';
import { ellipse } from './avatar-hair.js?v=c6a87c7df6';

export const COVERS_HAIR = new Set(['durag', 'beanie', 'capback']);

function band(p, hx, hy, y, h, col) {
  const r = ramp(col);
  p.rect(hx - 1, hy + y, 16, h, col);
  p.rect(hx, hy + y, 9, 1, r.light);
  p.rect(hx + 2, hy + y, 4, 1, r.shine);
  p.rect(hx + 12, hy + y, 3, h, r.dark);
  p.set(hx + 14, hy + y + h - 1, r.deep);
}

function dome(p, hx, hy, top, to, colFn) {
  for (let r = top; r <= to; r++) {
    const row = r < 0 ? [-r, 13 + r] : headRow(r);
    if (!row) continue;
    const a = r >= 0 ? -1 : row[0];
    const b = r >= 0 ? 14 : row[1];
    for (let i = a; i <= b; i++) p.set(hx + i, hy + r, colFn(i, r));
  }
}

export const HEADWEAR = {
  none() {},
  band(p, hx, hy, col) { band(p, hx, hy, 2, 2, col); },
  wide(p, hx, hy, col) { band(p, hx, hy, 1, 3, col); p.rect(hx - 1, hy + 3, 16, 1, shade(col, -0.12)); },
  thin(p, hx, hy, col) { p.rect(hx - 1, hy + 3, 16, 1, col); p.rect(hx + 13, hy + 3, 2, 1, shade(col, -0.2)); },
  tied(p, hx, hy, col) {
    band(p, hx, hy, 2, 2, col);
    [[15, 3], [16, 2], [17, 2], [18, 1], [16, 4], [17, 5], [18, 5], [19, 6]].forEach(([x, y]) => p.set(hx + x, hy + y, shade(col, -0.1)));
    p.set(hx + 15, hy + 2, shade(col, -0.3));
  },
  striped(p, hx, hy, col) {
    band(p, hx, hy, 1, 3, col);
    const stripe = col === '#f4f7fa' ? '#23272e' : '#f4f7fa';
    p.rect(hx - 1, hy + 2, 15, 1, stripe);
  },
  logo(p, hx, hy, col) {
    band(p, hx, hy, 1, 3, col);
    p.art(hx + 5, hy + 1, ['..yy', '.yyy', 'yoyy'], { y: '#ffcf5a', o: '#f5a623' });
  },
  visor(p, hx, hy, col) {
    band(p, hx, hy, 1, 2, col);
    p.rect(hx - 2, hy + 3, 18, 1, shade(col, -0.25));
    p.rect(hx, hy + 3, 14, 1, shade(col, -0.1));
  },
  durag(p, hx, hy, col) {
    const t = ramp(col);
    dome(p, hx, hy, -2, 3, (i, r) => i > 10 ? t.dark : i === 7 ? t.deep : i + r < 4 ? t.light : col);
    p.rect(hx - 1, hy + 3, 16, 1, shade(col, -0.2));
    for (let j = 0; j < 9; j++) p.rect(hx + 14 + (j > 4 ? 1 : 0), hy + 3 + j, 2, 1, j % 2 ? shade(col, -0.2) : col);
  },
  bandana(p, hx, hy, col) {
    dome(p, hx, hy, -1, 3, (i, r) => ((i + r * 2) % 4 === 0 ? '#f4f7fa' : col));
    p.rect(hx - 1, hy + 3, 16, 1, shade(col, -0.2));
    [[15, 2], [16, 1], [16, 3], [17, 4]].forEach(([x, y]) => p.set(hx + x, hy + y, col));
  },
  capback(p, hx, hy, col) {
    const t = ramp(col);
    dome(p, hx, hy, -2, 2, (i) => i < 4 ? t.light : i > 10 ? t.dark : col);
    p.rect(hx + 15, hy + 1, 3, 1, col);
    p.rect(hx + 14, hy + 2, 5, 1, t.deep);
    p.rect(hx - 1, hy + 2, 16, 1, shade(col, -0.25));
    p.recolor(hx + 5, hy + 1, 4, 2, () => '#2a2f38');
    p.rect(hx + 5, hy + 2, 4, 1, '#c3ccd5');
    p.set(hx + 6, hy - 3, shade(col, -0.2)); p.set(hx + 7, hy - 3, shade(col, -0.2));
  },
  beanie(p, hx, hy, col) {
    const t = ramp(col);
    dome(p, hx, hy, -3, 3, (i, y) => i > 10 ? t.dark : i + y < 4 ? t.light : col);
    p.rect(hx - 1, hy + 2, 16, 2, shade(col, -0.25));
    for (let i = 0; i < 13; i += 2) p.set(hx + i, hy + 2, col);
    ellipse(p, hx + 6.5, hy - 5, 2.2, 1.8, (x, y) => x + y > 2 ? '#b3c2dd' : '#f4f7fa');
  },
};

const LENS = '#9fdcff';
export const EYEWEAR = {
  none() {},
  goggles(p, hx, hy) {
    const f = '#2a3442';
    p.rect(hx - 1, hy + 6, 16, 1, f);
    p.rect(hx + 2, hy + 5, 4, 4, f); p.rect(hx + 8, hy + 5, 4, 4, f);
    p.rect(hx + 3, hy + 6, 2, 2, LENS); p.rect(hx + 9, hy + 6, 2, 2, LENS);
    p.set(hx + 3, hy + 6, '#ffffff'); p.set(hx + 9, hy + 6, '#ffffff');
  },
  sport(p, hx, hy) {
    p.rect(hx - 1, hy + 6, 16, 1, '#23272e');
    p.rect(hx + 1, hy + 5, 12, 3, '#23272e');
    p.rect(hx + 2, hy + 6, 10, 1, '#3fc7e8'); p.rect(hx + 2, hy + 6, 3, 1, '#b9f0ff');
  },
  specs(p, hx, hy) {
    const f = '#3a3f4a';
    [[2, 5], [8, 5]].forEach(([x, y]) => {
      p.rect(hx + x, hy + y, 4, 1, f); p.rect(hx + x, hy + y + 3, 4, 1, f);
      p.rect(hx + x, hy + y, 1, 4, f); p.rect(hx + x + 3, hy + y, 1, 4, f);
    });
    p.rect(hx + 6, hy + 6, 2, 1, f); p.set(hx, hy + 6, f); p.set(hx + 1, hy + 6, f); p.set(hx + 12, hy + 6, f); p.set(hx + 13, hy + 6, f);
  },
  round(p, hx, hy) {
    const f = '#b98a3a';
    [[2, 5], [8, 5]].forEach(([x, y]) => {
      p.rect(hx + x + 1, hy + y, 2, 1, f); p.rect(hx + x + 1, hy + y + 3, 2, 1, f);
      p.rect(hx + x, hy + y + 1, 1, 2, f); p.rect(hx + x + 3, hy + y + 1, 1, 2, f);
    });
    p.rect(hx + 6, hy + 6, 2, 1, f); p.set(hx + 1, hy + 6, f); p.set(hx + 12, hy + 6, f);
  },
  thick(p, hx, hy) {
    EYEWEAR.specs(p, hx, hy);
    p.rect(hx + 2, hy + 4, 4, 1, '#14161b'); p.rect(hx + 8, hy + 4, 4, 1, '#14161b');
    p.rect(hx + 2, hy + 5, 4, 1, '#14161b'); p.rect(hx + 8, hy + 5, 4, 1, '#14161b');
  },
  shades(p, hx, hy) {
    const f = '#14161b';
    p.rect(hx + 2, hy + 5, 4, 3, f); p.rect(hx + 8, hy + 5, 4, 3, f); p.rect(hx + 6, hy + 5, 2, 1, f);
    p.rect(hx, hy + 5, 2, 1, f); p.rect(hx + 12, hy + 5, 2, 1, f);
    p.set(hx + 3, hy + 6, '#5a6475'); p.set(hx + 9, hy + 6, '#5a6475');
  },
  laser(p, hx, hy) {
    p.rect(hx, hy + 5, 14, 3, '#14161b');
    ['#e0408a', '#f5a623', '#f3d23c', '#3fc7e8'].forEach((c, i) => p.rect(hx + 1 + i * 3, hy + 6, 3, 1, c));
  },
};

const METAL = { silver: ['#e6ecf2', '#9aa6b2'], gold: ['#ffd76a', '#c4902c'] };

export function drawEarrings(p, hx, hy, id) {
  if (!id || id === 'none') return;
  const metal = METAL[id.startsWith('gold') ? 'gold' : 'silver'];
  const hoop = id.includes('hoop');
  const pair = id.endsWith('s');
  const { lx, rx, y } = earAnchors(hx, hy);
  const one = (x, dir) => {
    if (hoop) { p.set(x, y + 1, metal[0]); p.set(x + dir, y + 2, metal[1]); p.set(x, y + 3, metal[0]); p.set(x - dir, y + 2, metal[1]); }
    else { p.set(x, y + 1, metal[0]); }
  };
  one(lx, -1);
  if (pair) one(rx, 1);
}

export function drawChain(p, cx, top, id) {
  if (!id || id === 'none') return;
  const pts = [[-5, 0], [-5, 1], [-4, 2], [-3, 2], [-2, 3], [-1, 3], [0, 3], [1, 3], [2, 2], [3, 2], [4, 1], [4, 0]];
  const metal = id === 'silver' || id === 'ball' || id === 'ice' ? METAL.silver : METAL.gold;
  pts.forEach(([x, y], i) => {
    let col = i % 2 ? metal[0] : metal[1];
    if (id === 'beads') col = ['#e0408a', '#3fc7e8', '#f3d23c', '#9ad13a'][i % 4];
    if (id === 'ice') col = i % 3 === 0 ? '#ffffff' : '#bfe8ff';
    p.set(cx + x, top + y, col);
    if (id === 'cuban') p.set(cx + x, top + y - 1, metal[1]);
  });
  if (id === 'cheese') p.art(cx - 2, top + 1, ['..y', '.yy', 'yoy'], { y: '#ffcf5a', o: '#f5a623' });
  if (id === 'ball') p.art(cx - 1, top + 2, ['ho', 'od'], { h: '#ffa25a', o: '#e8742a', d: '#a23b20' });
  if (id === 'ice') p.art(cx - 1, top + 2, ['ww', 'wb'], { w: '#ffffff', b: '#9fdcff' });
  if (id === 'gold') p.set(cx - 1, top + 3, '#fff1a4');
}
