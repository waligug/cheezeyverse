import { shade } from './pixel.js?v=676662ff72';
import { headRow } from './avatar-parts.js?v=568dd07d2b';

export function fillHeadRows(p, hx, hy, from, to, colFn) {
  for (let r = from; r <= to; r++) {
    const row = headRow(r);
    if (!row) continue;
    for (let i = row[0]; i <= row[1]; i++) p.set(hx + i, hy + r, colFn(i, r));
  }
}

export function ellipse(p, cx, cy, rx, ry, colFn) {
  for (let y = Math.floor(cy - ry); y <= Math.ceil(cy + ry); y++) {
    for (let x = Math.floor(cx - rx); x <= Math.ceil(cx + rx); x++) {
      const d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2;
      if (d <= 1) p.set(x, y, colFn(x, y, d));
    }
  }
}

function box(p, x, y, w, h, colFn) {
  for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) p.set(x + i, y + j, colFn(i, j));
}

const tex = (c) => (i, r) => ((i + r) % 3 === 0 ? shade(c, -0.22) : c);
const curl = (c) => (x, y) => ((x * 3 + y * 5) % 7 === 0 ? shade(c, -0.25) : (x * 5 + y * 3) % 11 === 0 ? shade(c, 0.18) : c);
const hairline = (p, hx, hy, c, to = 2) => fillHeadRows(p, hx, hy, 0, to, tex(c));

function fadeSides(p, hx, hy, c, skin, from = 2, to = 5) {
  for (let r = from; r <= to; r++) {
    const col = r % 2 ? shade(skin, -0.25) : c;
    p.set(hx, hy + r, col); p.set(hx + 13, hy + r, col);
  }
}

function shavedSides(p, hx, hy, skin, cols, to = 3) {
  fillHeadRows(p, hx, hy, 0, to, (i, r) => {
    if (!cols(i)) return null;
    return (i + r) % 2 ? shade(skin, -0.2) : shade(skin, -0.1);
  });
}

function sideburns(p, hx, hy, c, to = 5) {
  p.rect(hx, hy + 3, 1, to - 2, c); p.rect(hx + 13, hy + 3, 1, to - 2, c);
}

function strands(p, hx, hy, c, from, to, len, step = 1) {
  for (let x = from; x <= to; x += step) {
    const l = len + ((x * 7) % 3);
    for (let y = 0; y < l; y++) p.set(hx + x, hy + y, (x + Math.floor(y / 2)) % 2 ? shade(c, -0.3) : c);
  }
}

export const HAIR = {
  bald: { front(p, hx, hy, c, skin) { p.rect(hx + 3, hy + 1, 2, 1, shade(skin, 0.35)); } },
  shaved: {
    front(p, hx, hy, c, skin) {
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => ((i * 2 + r) % 3 === 0 ? shade(skin, -0.22) : null));
      p.rect(hx + 3, hy + 1, 2, 1, shade(skin, 0.3));
    },
  },
  buzz: {
    front(p, hx, hy, c, skin) {
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => ((i + r) % 2 ? c : shade(skin, -0.25)));
      p.set(hx, hy + 3, shade(c, 0.1)); p.set(hx + 13, hy + 3, shade(c, 0.1));
    },
  },
  crew: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 2, hy - 1, 10, 1, c); hairline(p, hx, hy, c);
      p.rect(hx + 4, hy - 1, 4, 1, shade(c, 0.25));
      fadeSides(p, hx, hy, c, skin, 3, 5);
    },
  },
  short: {
    front(p, hx, hy, c) {
      p.rect(hx + 2, hy - 1, 10, 1, c); hairline(p, hx, hy, c);
      p.rect(hx, hy + 3, 2, 1, c); p.rect(hx + 12, hy + 3, 2, 1, c);
      p.rect(hx, hy + 4, 1, 2, c); p.rect(hx + 13, hy + 4, 1, 2, c);
      p.rect(hx + 3, hy, 3, 1, shade(c, 0.25));
    },
  },
  fade: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 2, hy - 2, 10, 2, c); hairline(p, hx, hy, c, 1);
      p.rect(hx + 3, hy - 2, 3, 1, shade(c, 0.25));
      fadeSides(p, hx, hy, c, skin);
    },
  },
  highfade: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 2 || i > 11, 5);
      box(p, hx + 2, hy - 3, 10, 5, tex(c));
      p.rect(hx + 3, hy - 3, 4, 1, shade(c, 0.25));
    },
  },
  waves: {
    front(p, hx, hy, c, skin) {
      const wave = (i, r) => ((i + Math.floor(r * 1.5) * 2) % 4 === 0 ? shade(c, 0.28) : c);
      box(p, hx + 2, hy - 1, 10, 1, (i) => wave(i + 2, -1));
      fillHeadRows(p, hx, hy, 0, 2, wave);
      fadeSides(p, hx, hy, c, skin, 3, 5);
    },
  },
  caesar: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 2, hy - 1, 10, 1, c); hairline(p, hx, hy, c);
      p.rect(hx + 2, hy + 3, 10, 1, shade(c, -0.15));
      fadeSides(p, hx, hy, c, skin, 4, 6);
    },
  },
  flattop: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 1, hy - 5, 12, 6, c); p.rect(hx + 1, hy - 5, 12, 1, shade(c, 0.3));
      hairline(p, hx, hy, c, 1);
      for (let r = 2; r <= 5; r++) { p.set(hx, hy + r, shade(skin, -0.25)); p.set(hx + 13, hy + r, shade(skin, -0.25)); }
    },
  },
  hightop: {
    front(p, hx, hy, c, skin) {
      box(p, hx + 1, hy - 9, 12, 10, (i, j) => ((i * 3 + j * 5) % 7 === 0 ? shade(c, -0.22) : c));
      p.rect(hx + 1, hy - 9, 12, 1, shade(c, 0.3)); p.rect(hx + 2, hy - 8, 2, 6, shade(c, 0.15));
      hairline(p, hx, hy, c, 1);
      for (let r = 2; r <= 5; r++) { p.set(hx, hy + r, shade(skin, -0.25)); p.set(hx + 13, hy + r, shade(skin, -0.25)); }
    },
  },
  frohawk: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy - 2, 4.5, 6.5, curl(c)); },
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 4 || i > 9, 3);
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => (i >= 4 && i <= 9 ? curl(c)(i, r) : null));
      p.rect(hx + 5, hy - 7, 2, 1, shade(c, 0.25));
    },
  },
  mohawk: {
    front(p, hx, hy, c, skin) {
      fillHeadRows(p, hx, hy, 0, 3, (i, r) => ((i + r) % 2 ? shade(skin, -0.2) : shade(skin, -0.08)));
      p.rect(hx + 5, hy - 5, 4, 8, c); p.rect(hx + 5, hy - 5, 2, 8, shade(c, 0.25));
    },
  },
  fauxhawk: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 3 || i > 10, 4);
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => (i >= 3 && i <= 10 ? tex(c)(i, r) : null));
      p.rect(hx + 3, hy - 2, 8, 2, c); p.rect(hx + 5, hy - 4, 4, 2, c); p.rect(hx + 6, hy - 5, 2, 1, c);
      p.rect(hx + 5, hy - 4, 1, 3, shade(c, 0.25));
    },
  },
  spiky: {
    front(p, hx, hy, c) {
      HAIR.short.front(p, hx, hy, c);
      [1, 4, 7, 10].forEach((x, n) => {
        const h = n % 2 ? 4 : 3;
        for (let j = 0; j < h; j++) p.rect(hx + x + Math.floor(j / 2), hy - 1 - j, Math.max(1, 3 - j), 1, c);
      });
    },
  },
  frosted: {
    front(p, hx, hy, c) {
      HAIR.spiky.front(p, hx, hy, c);
      p.recolor(hx, hy - 6, 14, 4, (cur) => (cur === c ? '#f4e7b8' : cur));
      p.recolor(hx, hy - 2, 14, 1, (cur, i) => (cur === c && i % 2 ? '#e8d590' : cur));
    },
  },
  minifro: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy + 1.5, 8.2, 6.8, curl(c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c); p.rect(hx + 3, hy - 3, 3, 1, shade(c, 0.25)); },
  },
  afro: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy + 2, 10, 8.5, curl(c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c); p.rect(hx + 2, hy - 4, 3, 1, shade(c, 0.25)); },
  },
  megafro: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy + 1, 12.5, 10.5, curl(c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c, 3); p.rect(hx + 1, hy - 7, 4, 1, shade(c, 0.25)); p.rect(hx, hy - 6, 2, 1, shade(c, 0.2)); },
  },
  puff: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy - 1, 8, 5.5, curl(c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c, 1); p.rect(hx + 3, hy - 5, 3, 1, shade(c, 0.25)); },
  },
  puffs: {
    back(p, hx, hy, c) { ellipse(p, hx + 0.5, hy - 1.5, 4.5, 4.2, curl(c)); ellipse(p, hx + 12.5, hy - 1.5, 4.5, 4.2, curl(c)); },
    front(p, hx, hy, c, skin) {
      hairline(p, hx, hy, c, 1);
      p.set(hx + 6, hy, shade(skin, -0.12)); p.set(hx + 7, hy, shade(skin, -0.12)); p.set(hx + 6, hy + 1, shade(skin, -0.12));
      p.rect(hx - 2, hy - 4, 2, 1, shade(c, 0.25)); p.rect(hx + 10, hy - 4, 2, 1, shade(c, 0.25));
    },
  },
  curly: {
    front(p, hx, hy, c) {
      const dot = (x, y) => ((x * 5 + y * 3) % 4 === 0 ? shade(c, -0.3) : c);
      ellipse(p, hx + 6.5, hy, 8.5, 3.8, dot);
      p.rect(hx - 1, hy + 2, 2, 3, c); p.rect(hx + 13, hy + 2, 2, 3, c);
      p.rect(hx + 3, hy - 3, 3, 1, shade(c, 0.25));
    },
  },
  curltop: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 2 || i > 11, 5);
      ellipse(p, hx + 6.5, hy - 1, 6.5, 3.3, (x, y) => ((x * 5 + y * 3) % 4 === 0 ? shade(c, -0.3) : c));
      fillHeadRows(p, hx, hy, 0, 1, (i, r) => (i >= 2 && i <= 11 ? tex(c)(i, r) : null));
      p.rect(hx + 3, hy - 3, 3, 1, shade(c, 0.25));
    },
  },
  sponge: {
    front(p, hx, hy, c, skin) {
      hairline(p, hx, hy, c);
      for (let x = 1; x <= 12; x++) {
        const tall = (x * 3) % 4 === 0 ? 3 : 2;
        for (let j = 1; j <= tall; j++) p.set(hx + x, hy - j, j === tall ? shade(c, 0.2) : (x % 2 ? c : shade(c, -0.25)));
      }
      fadeSides(p, hx, hy, c, skin, 3, 5);
    },
  },
  twists: {
    front(p, hx, hy, c) {
      hairline(p, hx, hy, c);
      for (let x = 1; x <= 12; x++) {
        const h = 3 + (x % 2);
        for (let j = 1; j <= h; j++) p.set(hx + x, hy - j + 1, (j + x) % 2 ? c : shade(c, -0.3));
      }
    },
  },
  cornrows: {
    front(p, hx, hy, c) {
      fillHeadRows(p, hx, hy, 0, 3, (i) => (i % 2 ? shade(c, -0.35) : c));
      p.rect(hx + 2, hy - 1, 10, 1, c);
    },
  },
  zigzag: {
    front(p, hx, hy, c, skin) {
      fillHeadRows(p, hx, hy, 0, 3, (i, r) => ((i + (r % 2)) % 3 === 0 ? shade(skin, -0.15) : c));
      box(p, hx + 2, hy - 1, 10, 1, (i) => (i % 3 === 0 ? shade(skin, -0.15) : c));
    },
  },
  braids: {
    back(p, hx, hy, c) {
      strands(p, hx, hy, c, -1, 14, 16);
      for (let x = -1; x <= 14; x += 2) p.set(hx + x, hy + 16 + ((x * 7) % 3), '#f5a623');
    },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); fillHeadRows(p, hx, hy, 0, 2, (i) => (i % 2 ? shade(c, -0.35) : c));
      p.set(hx + 6, hy - 2, shade(c, 0.3)); p.set(hx + 6, hy - 1, shade(c, 0.3));
      for (let r = 3; r <= 11; r++) { p.set(hx, hy + r, r % 2 ? c : shade(c, -0.3)); p.set(hx + 13, hy + r, r % 2 ? shade(c, -0.3) : c); }
    },
  },
  shortlocs: {
    back(p, hx, hy, c) { strands(p, hx, hy - 1, c, -2, 15, 9); },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      for (let x = 1; x <= 12; x += 2) p.set(hx + x, hy - 2, shade(c, 0.2));
      for (let r = 3; r <= 6; r++) { p.set(hx, hy + r, r % 2 ? c : shade(c, -0.3)); p.set(hx + 13, hy + r, r % 2 ? shade(c, -0.3) : c); }
    },
  },
  locs: {
    back(p, hx, hy, c) { strands(p, hx, hy, c, -2, 15, 13); },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      for (let r = 3; r <= 10; r++) { p.set(hx, hy + r, r % 2 ? c : shade(c, -0.3)); p.set(hx + 13, hy + r, r % 2 ? shade(c, -0.3) : c); }
    },
  },
  locknot: {
    front(p, hx, hy, c) {
      fillHeadRows(p, hx, hy, 0, 2, (i) => (i % 2 ? shade(c, -0.3) : c));
      p.rect(hx + 2, hy - 1, 10, 1, c);
      ellipse(p, hx + 6.5, hy - 4, 4, 3, (x, y) => ((x + y) % 2 ? shade(c, -0.3) : c));
      p.rect(hx + 4, hy - 2, 6, 1, shade(c, -0.4));
      for (let r = 3; r <= 9; r++) { p.set(hx, hy + r, r % 2 ? c : shade(c, -0.3)); }
      p.rect(hx + 5, hy - 6, 2, 1, shade(c, 0.3));
    },
  },
  curtains: {
    back(p, hx, hy, c) { p.rect(hx - 1, hy + 1, 16, 9, shade(c, -0.15)); },
    front(p, hx, hy, c, skin) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c, 3);
      p.set(hx + 6, hy - 2, shade(skin, -0.1)); p.set(hx + 7, hy - 1, shade(skin, -0.1)); p.set(hx + 6, hy, shade(skin, -0.1));
      fillHeadRows(p, hx, hy, 1, 3, (i) => (i === 6 || i === 7 ? skin : null));
      p.rect(hx, hy + 4, 2, 5, c); p.rect(hx + 12, hy + 4, 2, 5, c); p.set(hx + 2, hy + 4, c); p.set(hx + 11, hy + 4, c);
      p.rect(hx + 2, hy - 2, 3, 1, shade(c, 0.3)); p.rect(hx + 9, hy - 2, 3, 1, shade(c, 0.3));
    },
  },
  sidepart: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      p.set(hx + 4, hy - 2, shade(skin, -0.1)); p.set(hx + 4, hy - 1, shade(skin, -0.1)); p.set(hx + 4, hy, shade(skin, -0.1));
      p.rect(hx + 5, hy + 3, 7, 1, c); p.rect(hx + 5, hy - 2, 5, 1, shade(c, 0.3));
      sideburns(p, hx, hy, c, 5);
    },
  },
  slick: {
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c, 1);
      for (let x = 2; x <= 11; x += 3) { p.set(hx + x, hy - 2, shade(c, 0.35)); p.set(hx + x + 1, hy - 1, shade(c, 0.2)); }
      sideburns(p, hx, hy, c, 5);
      p.set(hx, hy + 2, c); p.set(hx + 13, hy + 2, c);
    },
  },
  pomp: {
    front(p, hx, hy, c, skin) {
      box(p, hx + 2, hy - 4, 10, 4, tex(c)); p.rect(hx + 1, hy - 5, 7, 2, c); p.rect(hx + 1, hy - 5, 5, 1, shade(c, 0.35));
      hairline(p, hx, hy, c, 1);
      fadeSides(p, hx, hy, c, skin, 2, 5);
    },
  },
  swoop: {
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      p.rect(hx + 2, hy + 3, 6, 1, c);
      p.rect(hx + 1, hy + 3, 4, 1, c); p.set(hx + 1, hy + 4, c);
      p.rect(hx + 3, hy - 2, 5, 1, shade(c, 0.3));
      p.set(hx + 10, hy - 1, shade(c, -0.4)); p.set(hx + 10, hy, shade(c, -0.4));
      p.rect(hx, hy + 3, 1, 3, c); p.rect(hx + 13, hy + 3, 1, 3, c);
    },
  },
  mop: {
    back(p, hx, hy, c) { p.rect(hx - 1, hy + 1, 16, 8, shade(c, -0.15)); },
    front(p, hx, hy, c) {
      ellipse(p, hx + 6.5, hy + 0.5, 8.4, 4.5, tex(c));
      for (let x = 0; x <= 13; x++) if (x % 3 !== 1) p.set(hx + x, hy + 5, c);
      p.rect(hx - 1, hy + 5, 2, 4, c); p.rect(hx + 13, hy + 5, 2, 4, c);
      p.rect(hx + 2, hy - 3, 4, 1, shade(c, 0.3));
    },
  },
  bowl: {
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); fillHeadRows(p, hx, hy, 0, 4, tex(c));
      p.rect(hx - 1, hy + 3, 2, 5, c); p.rect(hx + 13, hy + 3, 2, 5, c);
      p.rect(hx + 1, hy + 4, 12, 1, shade(c, -0.2));
      p.rect(hx + 3, hy - 2, 5, 1, shade(c, 0.3));
    },
  },
  mullet: {
    back(p, hx, hy, c) { box(p, hx - 1, hy + 4, 16, 11, (i, j) => (j > 8 && (i % 3) === 1 ? null : (i + j) % 4 ? c : shade(c, -0.25))); },
    front(p, hx, hy, c) { HAIR.short.front(p, hx, hy, c); p.rect(hx + 3, hy - 1, 6, 1, shade(c, 0.25)); },
  },
  ponytail: {
    back(p, hx, hy, c) {
      for (let j = 0; j < 12; j++) p.rect(hx + 14 + (j > 7 ? 1 : 0), hy + 3 + j, j < 2 ? 2 : 3, 1, j % 3 ? c : shade(c, -0.25));
    },
    front(p, hx, hy, c) {
      p.rect(hx + 2, hy - 1, 10, 1, c); hairline(p, hx, hy, c);
      for (let x = 2; x <= 11; x += 2) p.set(hx + x, hy, shade(c, 0.2));
      p.rect(hx + 13, hy + 2, 2, 2, '#e0408a');
    },
  },
  bun: {
    front(p, hx, hy, c) {
      HAIR.short.front(p, hx, hy, c);
      ellipse(p, hx + 6.5, hy - 4, 3, 2.5, () => c);
      p.rect(hx + 5, hy - 6, 2, 1, shade(c, 0.3));
    },
  },
  long: {
    back(p, hx, hy, c) { p.rect(hx - 1, hy, 16, 17, c); p.rect(hx + 13, hy, 2, 17, shade(c, -0.25)); },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c, 3);
      p.rect(hx, hy + 4, 2, 7, c); p.rect(hx + 12, hy + 4, 2, 7, c);
      p.rect(hx + 3, hy - 2, 4, 1, shade(c, 0.3));
    },
  },
  shaggy: {
    back(p, hx, hy, c) { box(p, hx - 2, hy, 18, 12, (i, j) => (j >= 10 && i % 2 ? null : (i + j) % 3 ? c : shade(c, -0.22))); },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c, 3);
      for (let x = 1; x <= 12; x++) if (x % 3) p.set(hx + x, hy + 4, x % 2 ? c : shade(c, -0.2));
      p.rect(hx, hy + 4, 1, 5, c); p.rect(hx + 13, hy + 4, 1, 5, c);
      p.rect(hx + 2, hy - 2, 4, 1, shade(c, 0.3));
    },
  },
  receding: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 4, hy + 1, 4, 1, shade(skin, 0.3));
      fillHeadRows(p, hx, hy, 1, 5, (i, r) => (i <= 1 || i >= 12 ? tex(c)(i, r) : null));
      p.set(hx + 2, hy + 1, c); p.set(hx + 11, hy + 1, c);
    },
  },
  hardpart: {
    front(p, hx, hy, c, skin) {
      HAIR.fade.front(p, hx, hy, c, skin);
      for (let y = -2; y <= 1; y++) p.set(hx + 4, hy + y, shade(skin, 0.15));
    },
  },
};

export const BEARD = {
  none() {},
  stubble(p, hx, hy, c, skin) {
    for (let r = 9; r <= 12; r++) {
      const row = headRow(r);
      for (let i = row[0]; i <= row[1]; i++) if ((i + r) % 2 === 0 && (r !== 10 || i < 5 || i > 8)) p.set(hx + i, hy + r, shade(skin, -0.3));
    }
  },
  shadow(p, hx, hy, c, skin) {
    const sh = shade(skin, -0.22);
    fillHeadRows(p, hx, hy, 9, 12, (i, r) => (r === 10 && i >= 5 && i <= 8 ? null : (i + r) % 3 ? sh : shade(skin, -0.32)));
    p.rect(hx, hy + 6, 1, 3, sh); p.rect(hx + 13, hy + 6, 1, 3, sh);
  },
  mustache(p, hx, hy, c) { p.rect(hx + 4, hy + 9, 6, 1, c); },
  pencil(p, hx, hy, c) { p.rect(hx + 5, hy + 9, 4, 1, shade(c, 0.1)); },
  biker(p, hx, hy, c) { p.rect(hx + 4, hy + 9, 6, 1, c); p.rect(hx + 4, hy + 10, 1, 3, c); p.rect(hx + 9, hy + 10, 1, 3, c); },
  goatee(p, hx, hy, c) {
    p.rect(hx + 4, hy + 9, 6, 1, c); p.set(hx + 4, hy + 10, c); p.set(hx + 9, hy + 10, c);
    p.rect(hx + 5, hy + 11, 4, 2, c);
  },
  chinpuff(p, hx, hy, c) { p.rect(hx + 5, hy + 11, 4, 2, c); p.rect(hx + 6, hy + 13, 2, 1, c); },
  soulpatch(p, hx, hy, c) { p.rect(hx + 6, hy + 11, 2, 1, c); },
  chinstrap(p, hx, hy, c) {
    p.rect(hx, hy + 5, 1, 5, c); p.rect(hx + 13, hy + 5, 1, 5, c);
    p.set(hx + 1, hy + 10, c); p.set(hx + 12, hy + 10, c); p.set(hx + 2, hy + 11, c); p.set(hx + 11, hy + 11, c);
    p.rect(hx + 3, hy + 12, 8, 1, c);
  },
  strapstache(p, hx, hy, c) { BEARD.chinstrap(p, hx, hy, c); p.rect(hx + 4, hy + 9, 6, 1, c); },
  beard(p, hx, hy, c) {
    fillHeadRows(p, hx, hy, 9, 12, (i, r) => (r === 10 && i >= 5 && i <= 8 ? null : (i + r) % 4 ? c : shade(c, -0.25)));
    p.rect(hx + 5, hy + 10, 4, 1, shade(c, -0.5));
    p.rect(hx, hy + 4, 1, 5, c); p.rect(hx + 13, hy + 4, 1, 5, c);
  },
  shortbeard(p, hx, hy, c, skin) {
    const mix = shade(c, 0.12);
    fillHeadRows(p, hx, hy, 10, 12, (i, r) => (r === 10 && i >= 5 && i <= 8 ? null : (i + r) % 2 ? mix : shade(skin, -0.2)));
    p.rect(hx + 4, hy + 9, 6, 1, c);
    p.rect(hx, hy + 6, 1, 3, mix); p.rect(hx + 13, hy + 6, 1, 3, mix);
  },
  longbeard(p, hx, hy, c) {
    BEARD.beard(p, hx, hy, c);
    for (let j = 0; j < 5; j++) p.rect(hx + 3 + j, hy + 13 + j, 8 - j * 2, 1, j % 2 ? shade(c, -0.2) : c);
  },
  muttonchops(p, hx, hy, c) {
    p.rect(hx, hy + 4, 2, 7, c); p.rect(hx + 12, hy + 4, 2, 7, c);
    p.rect(hx + 2, hy + 9, 3, 2, c); p.rect(hx + 9, hy + 9, 3, 2, c); p.rect(hx + 4, hy + 9, 6, 1, c);
  },
  sideburns(p, hx, hy, c) { p.rect(hx, hy + 3, 1, 6, c); p.rect(hx + 13, hy + 3, 1, 6, c); p.set(hx + 1, hy + 7, c); p.set(hx + 12, hy + 7, c); },
  anchor(p, hx, hy, c) { p.rect(hx + 4, hy + 9, 6, 1, c); p.rect(hx + 6, hy + 11, 2, 2, c); p.rect(hx + 5, hy + 12, 4, 1, c); },
};
