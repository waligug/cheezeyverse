import { shade } from './pixel.js';

export const SKIN = {
  s1: '#ffe0c4', s2: '#f6c9a0', s3: '#e8b088', s4: '#d39a6a',
  s5: '#b97c4f', s6: '#9a6239', s7: '#7a4a2a', s8: '#5a3520',
};

export const HAIR_COLOR = {
  black: '#1f1a17', espresso: '#3d2a1e', brown: '#6b4428', auburn: '#8a3b1e',
  ginger: '#cf6a2c', blond: '#e2b85a', platinum: '#f1e6c2', gray: '#9aa0a6',
  sky: '#3a9fd8', cheddar: '#f5a623', pink: '#e889b5', mint: '#5fd6c4',
};

export const GEAR_COLOR = {
  white: '#f4f7fa', black: '#23272e', red: '#d6453d', sky: '#3a9fd8', navy: '#1b3a6b',
  cheddar: '#f5a623', green: '#3f9a2e', purple: '#6b4bb3', pink: '#e889b5', aqua: '#1a9c8c',
};

export const OUTLINE = '#1b2230';

const HEAD = [[2, 11], [1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [3, 10]];

export function headRow(r) {
  return HEAD[r] || null;
}

export function drawHead(p, hx, hy, skin) {
  const dark = shade(skin, -0.14);
  HEAD.forEach(([a, b], r) => {
    for (let i = a; i <= b; i++) p.set(hx + i, hy + r, i >= b - 1 ? dark : skin);
  });
  for (let r = 6; r <= 8; r++) {
    p.set(hx - 1, hy + r, skin);
    p.set(hx + 14, hy + r, dark);
  }
  p.set(hx - 1, hy + 7, dark);
  p.set(hx + 14, hy + 7, shade(skin, -0.28));
}

function fillHeadRows(p, hx, hy, from, to, colFn) {
  for (let r = from; r <= to; r++) {
    const row = headRow(r);
    if (!row) continue;
    for (let i = row[0]; i <= row[1]; i++) p.set(hx + i, hy + r, colFn(i, r));
  }
}

function ellipse(p, cx, cy, rx, ry, colFn) {
  for (let y = Math.floor(cy - ry); y <= Math.ceil(cy + ry); y++) {
    for (let x = Math.floor(cx - rx); x <= Math.ceil(cx + rx); x++) {
      const d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2;
      if (d <= 1) p.set(x, y, colFn(x, y, d));
    }
  }
}

export const FACES = {
  chill(p, hx, hy, k) { eyes(p, hx, hy, k); brows(p, hx, hy, k); p.rect(hx + 5, hy + 10, 4, 1, k.lip); },
  smile(p, hx, hy, k) {
    eyes(p, hx, hy, k); brows(p, hx, hy, k);
    p.set(hx + 4, hy + 9, k.lip); p.set(hx + 9, hy + 9, k.lip); p.rect(hx + 5, hy + 10, 4, 1, k.lip);
  },
  grin(p, hx, hy, k) {
    eyes(p, hx, hy, k); brows(p, hx, hy, k);
    p.rect(hx + 4, hy + 9, 6, 1, k.mouth); p.rect(hx + 5, hy + 9, 4, 1, '#ffffff'); p.rect(hx + 5, hy + 10, 4, 1, k.mouth);
  },
  focused(p, hx, hy, k) {
    eyes(p, hx, hy, k);
    [[3, 4], [4, 4], [5, 5], [8, 5], [9, 4], [10, 4]].forEach(([x, y]) => p.set(hx + x, hy + y, k.brow));
    p.rect(hx + 6, hy + 10, 2, 1, k.lip);
  },
  sleepy(p, hx, hy, k) {
    p.rect(hx + 3, hy + 7, 2, 1, k.eye); p.rect(hx + 9, hy + 7, 2, 1, k.eye);
    p.rect(hx + 3, hy + 6, 2, 1, k.lid); p.rect(hx + 9, hy + 6, 2, 1, k.lid);
    brows(p, hx, hy, k); p.rect(hx + 6, hy + 10, 3, 1, k.lip);
  },
  wide(p, hx, hy, k) {
    p.rect(hx + 3, hy + 6, 2, 2, k.eye); p.rect(hx + 9, hy + 6, 2, 2, k.eye);
    p.set(hx + 3, hy + 6, '#ffffff'); p.set(hx + 9, hy + 6, '#ffffff');
    brows(p, hx, hy, k, -1); p.rect(hx + 6, hy + 10, 2, 2, k.mouth);
  },
  smirk(p, hx, hy, k) {
    eyes(p, hx, hy, k);
    p.rect(hx + 3, hy + 3, 3, 1, k.brow); p.rect(hx + 8, hy + 4, 3, 1, k.brow);
    p.rect(hx + 6, hy + 10, 3, 1, k.lip); p.set(hx + 9, hy + 9, k.lip);
  },
  freckles(p, hx, hy, k) {
    FACES.smile(p, hx, hy, k);
    [[2, 8], [3, 9], [4, 8], [9, 8], [10, 9], [11, 8]].forEach(([x, y]) => p.set(hx + x, hy + y, k.freckle));
  },
};

function eyes(p, hx, hy, k) {
  p.rect(hx + 4, hy + 6, 1, 2, k.eye);
  p.rect(hx + 9, hy + 6, 1, 2, k.eye);
  p.set(hx + 3, hy + 6, '#ffffff');
  p.set(hx + 10, hy + 6, '#ffffff');
}

function brows(p, hx, hy, k, lift = 0) {
  p.rect(hx + 3, hy + 4 + lift, 3, 1, k.brow);
  p.rect(hx + 8, hy + 4 + lift, 3, 1, k.brow);
}

export function faceKit(skin, hair) {
  return {
    eye: '#1b2230', brow: shade(hair, -0.25), lip: shade(skin, -0.38), mouth: '#5b1f24',
    lid: shade(skin, -0.2), freckle: shade(skin, -0.25),
  };
}

const tex = (c) => (i, r) => ((i + r) % 3 === 0 ? shade(c, -0.22) : c);
const hairline = (p, hx, hy, c, to = 2) => fillHeadRows(p, hx, hy, 0, to, tex(c));

export const HAIR = {
  bald: { front(p, hx, hy, c, skin) { p.rect(hx + 3, hy + 1, 2, 1, shade(skin, 0.35)); } },
  buzz: {
    front(p, hx, hy, c, skin) {
      const mix = shade(c, 0.5 * 0.2);
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => ((i + r) % 2 ? c : shade(skin, -0.25)));
      p.set(hx, hy + 3, mix); p.set(hx + 13, hy + 3, mix);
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
      for (let r = 2; r <= 5; r++) {
        const col = r % 2 ? shade(skin, -0.25) : c;
        p.set(hx, hy + r, col); p.set(hx + 13, hy + r, col);
      }
    },
  },
  flattop: {
    front(p, hx, hy, c, skin) {
      p.rect(hx + 1, hy - 5, 12, 6, c); p.rect(hx + 1, hy - 5, 12, 1, shade(c, 0.3));
      hairline(p, hx, hy, c, 1);
      for (let r = 2; r <= 5; r++) { p.set(hx, hy + r, shade(skin, -0.25)); p.set(hx + 13, hy + r, shade(skin, -0.25)); }
    },
  },
  afro: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy + 2, 10, 8.5, (x, y) => ((x * 3 + y * 5) % 7 === 0 ? shade(c, -0.25) : c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c); p.rect(hx + 2, hy - 4, 3, 1, shade(c, 0.25)); },
  },
  puff: {
    back(p, hx, hy, c) { ellipse(p, hx + 6.5, hy - 1, 8, 5.5, (x, y) => ((x * 3 + y * 5) % 7 === 0 ? shade(c, -0.25) : c)); },
    front(p, hx, hy, c) { hairline(p, hx, hy, c, 1); p.rect(hx + 3, hy - 5, 3, 1, shade(c, 0.25)); },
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
  mohawk: {
    front(p, hx, hy, c, skin) {
      fillHeadRows(p, hx, hy, 0, 3, (i, r) => ((i + r) % 2 ? shade(skin, -0.2) : shade(skin, -0.08)));
      p.rect(hx + 5, hy - 5, 4, 8, c); p.rect(hx + 5, hy - 5, 2, 8, shade(c, 0.25));
    },
  },
  cornrows: {
    front(p, hx, hy, c) {
      fillHeadRows(p, hx, hy, 0, 3, (i) => (i % 2 ? shade(c, -0.35) : c));
      p.rect(hx + 2, hy - 1, 10, 1, c);
    },
  },
  locs: {
    back(p, hx, hy, c) {
      for (let x = -2; x <= 15; x++) {
        const len = 13 + (x % 3);
        for (let y = 0; y < len; y++) p.set(hx + x, hy + y, (x + Math.floor(y / 2)) % 2 ? shade(c, -0.3) : c);
      }
    },
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      for (let r = 3; r <= 10; r++) { p.set(hx, hy + r, r % 2 ? c : shade(c, -0.3)); p.set(hx + 13, hy + r, r % 2 ? shade(c, -0.3) : c); }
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
  bun: {
    front(p, hx, hy, c) {
      HAIR.short.front(p, hx, hy, c);
      ellipse(p, hx + 6.5, hy - 4, 3, 2.5, () => c);
      p.rect(hx + 5, hy - 6, 2, 1, shade(c, 0.3));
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
  swoop: {
    front(p, hx, hy, c) {
      p.rect(hx + 1, hy - 2, 12, 2, c); hairline(p, hx, hy, c);
      for (let i = 0; i < 6; i++) p.set(hx + 2 + i, hy + 3 + Math.floor(i / 3) * 0, c);
      p.rect(hx + 1, hy + 3, 4, 1, c); p.set(hx + 1, hy + 4, c);
      p.rect(hx + 3, hy - 2, 5, 1, shade(c, 0.3));
      p.set(hx + 10, hy - 1, shade(c, -0.4)); p.set(hx + 10, hy, shade(c, -0.4));
      p.rect(hx, hy + 3, 1, 3, c); p.rect(hx + 13, hy + 3, 1, 3, c);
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
};

export const BEARD = {
  none() {},
  stubble(p, hx, hy, c, skin) {
    for (let r = 9; r <= 12; r++) {
      const row = headRow(r);
      for (let i = row[0]; i <= row[1]; i++) if ((i + r) % 2 === 0 && (r !== 10 || i < 5 || i > 8)) p.set(hx + i, hy + r, shade(skin, -0.3));
    }
  },
  mustache(p, hx, hy, c) { p.rect(hx + 4, hy + 9, 6, 1, c); },
  goatee(p, hx, hy, c) {
    p.rect(hx + 4, hy + 9, 6, 1, c); p.set(hx + 4, hy + 10, c); p.set(hx + 9, hy + 10, c);
    p.rect(hx + 5, hy + 11, 4, 2, c);
  },
  chinstrap(p, hx, hy, c) {
    p.rect(hx, hy + 5, 1, 5, c); p.rect(hx + 13, hy + 5, 1, 5, c);
    p.set(hx + 1, hy + 10, c); p.set(hx + 12, hy + 10, c); p.set(hx + 2, hy + 11, c); p.set(hx + 11, hy + 11, c);
    p.rect(hx + 3, hy + 12, 8, 1, c);
  },
  beard(p, hx, hy, c) {
    fillHeadRows(p, hx, hy, 9, 12, (i, r) => (r === 10 && i >= 5 && i <= 8 ? null : (i + r) % 4 ? c : shade(c, -0.25)));
    p.rect(hx + 5, hy + 10, 4, 1, shade(c, -0.5));
    p.rect(hx, hy + 4, 1, 5, c); p.rect(hx + 13, hy + 4, 1, 5, c);
  },
  soulpatch(p, hx, hy, c) { p.rect(hx + 6, hy + 11, 2, 1, c); },
};

export function drawHeadwear(p, hx, hy, id) {
  if (id === 'goggles') {
    const f = '#2a3442';
    p.rect(hx - 1, hy + 6, 15 + 1, 1, f);
    p.rect(hx + 2, hy + 5, 4, 4, f); p.rect(hx + 8, hy + 5, 4, 4, f);
    p.rect(hx + 3, hy + 6, 2, 2, '#9fdcff'); p.rect(hx + 9, hy + 6, 2, 2, '#9fdcff');
    p.set(hx + 3, hy + 6, '#ffffff'); p.set(hx + 9, hy + 6, '#ffffff');
    return;
  }
  if (!id || !id.startsWith('band-')) return;
  const col = GEAR_COLOR[id.slice(5)] || GEAR_COLOR.white;
  p.rect(hx - 1, hy + 2, 16, 2, col);
  p.rect(hx - 1, hy + 2, 16, 1, shade(col, 0.3));
  p.rect(hx + 13, hy + 2, 2, 2, shade(col, -0.2));
}
