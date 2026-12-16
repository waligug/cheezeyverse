import { shade } from './pixel.js?v=0d6f0f46e0';
import { mix, ramp } from './avatar-palette.js?v=0b2b25e484';
import { headRow } from './avatar-parts.js?v=ee26a4f724';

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

function locks(c) {
  const r = ramp(c);
  return { h: r.shine, l: r.light, b: c, d: r.dark, k: r.deep };
}

const tex = (c) => {
  const r = ramp(c);
  return (i, y) => i > 10 || y >= 2 ? r.dark : i < 4 && y < 1 ? r.light : c;
};
const hairline = (p, hx, hy, c, to = 2) => fillHeadRows(p, hx, hy, 0, to, tex(c));

function fadeSides(p, hx, hy, c, skin, from = 2, to = 5) {
  for (let r = from; r <= to; r++) {
    const col = mix(c, skin, (r - from + 1) / (to - from + 2));
    p.set(hx, hy + r, col);
    p.set(hx + 13, hy + r, ramp(col).dark);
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

function curls(p, cx, cy, rx, ry, c) {
  const r = ramp(c);
  ellipse(p, cx + 0.5, cy, rx, ry, (x, y) => x + y > cx + cy + 1 ? r.deep : c);
  for (let y = -ry + 2; y <= ry - 1; y += 3) {
    for (let x = -rx + 2 + (y & 1); x <= rx; x += 4) {
      if ((x / rx) ** 2 + (y / ry) ** 2 > 0.95) continue;
      const lit = y + x * 0.45 < -ry * 0.3;
      p.art(cx + x - 1, cy + y - 2, ['.aa.', 'abbb', 'bbbd', '.dd.'], {
        a: lit ? r.light : c, b: lit ? c : r.dark, d: lit ? r.dark : r.deep,
      });
    }
  }
}

function fro(rx, ry, dy, fringe) {
  return {
    back(p, hx, hy, c) { curls(p, hx + 6, hy + dy, rx, ry, c); },
    front(p, hx, hy, c) {
      hairline(p, hx, hy, c, fringe - 1);
      p.art(hx, hy + fringe - 1, ['bbbbbbdbbbdbdd', 'dbdd.bbd.ddbdk', 'dd....d.....dk'], locks(c));
    },
  };
}

function strands(p, hx, hy, c, from, to, len) {
  const r = ramp(c);
  for (let x = from; x <= to; x++) {
    const l = len + (x + 3) % 3;
    for (let y = 0; y < l; y++) {
      const lit = (x + 3) % 3 === 1 && y % 6 < 3;
      p.set(hx + x, hy + y, lit ? r.light : x % 2 ? r.deep : c);
    }
  }
}

function locs(length) {
  return {
    back(p, hx, hy, c) { strands(p, hx, hy, c, -2, 15, length); },
    front(p, hx, hy, c) {
      p.art(hx - 2, hy - 4, [
        '......llb..bb', '...lllhbbblbbbd', '..lhbbblbblbbdbd',
        '.llbbllbdbbdbdbbd', 'blbblbbdbbdbbdbbdk', 'bbdbbdbdbbdbbddbdk',
        'bbdbbddbbddbdkdbdk', 'bddbd.ddb..bd..bdk', 'bd.d...d....d..bdk',
      ], locks(c));
      for (let y = 4; y < length - 2; y++) {
        p.set(hx, hy + y, y % 4 ? c : ramp(c).light);
        p.set(hx + 13, hy + y, ramp(c).dark);
      }
    },
  };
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
      const stubble = mix(c, skin, 0.42);
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => ((i + r) % 2 ? c : stubble));
      fadeSides(p, hx, hy, c, skin, 3, 4);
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
      p.art(hx, hy - 3, [
        '....lllbbb',
        '..lhhllbbbbd',
        '.lllbbblbbddd',
        'blbbblbbbdbbdk',
        'bbbdbbbdddbddk',
        'dbdddbdd..ddkk',
        'bd..d.......dk',
        'd............k',
        'd............k',
      ], locks(c));
    },
  },
  fade: {
    front(p, hx, hy, c, skin) {
      fadeSides(p, hx, hy, c, skin, 3, 5);
      p.art(hx, hy - 2, [
        '...lllbllbb',
        '.llhhllbbbbbd',
        '.lbbbbbbbbbdd',
        'bbbddddddddddk',
        'dd..........kk',
      ], locks(c));
    },
  },
  highfade: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 2 || i > 11, 5);
      p.art(hx, hy - 3, [
        '...llbllbb',
        '.llhhllbbbbd',
        '.blbbbbbdbbdd',
        '.bbdbbbdbbbdd',
        '..dddddddddd',
      ], locks(c));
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
      fadeSides(p, hx, hy, c, skin);
      p.art(hx + 1, hy - 5, [
        'lhhhhhlllllb',
        'llbbbblbbbbd',
        'lbbbbbbbbbbd',
        'bbbbbbbbbbdd',
        'bbbbbbbbbbdd',
        'bdbbbdddbddk',
        'dddddddddddk',
      ], locks(c));
    },
  },
  hightop: {
    front(p, hx, hy, c, skin) {
      fadeSides(p, hx, hy, c, skin);
      p.art(hx + 1, hy - 7, [
        'lhhhhhlllllb',
        'lllbllllbbbd',
        'blbbbbbbbbbd',
        'blbbbbbbbbdd',
        'lbbbbbbbbbbd',
        'bbbbbbbbbbdd',
        'bbbbbbbbbbdk',
        'bdbbbdddbddk',
        'dddddddddddk',
      ], locks(c));
    },
  },
  frohawk: {
    back(p, hx, hy, c) { curls(p, hx + 6, hy - 2, 4, 5, c); },
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 4 || i > 9, 3);
      fillHeadRows(p, hx, hy, 0, 2, (i, r) => (i >= 4 && i <= 9 ? tex(c)(i, r) : null));
      p.rect(hx + 5, hy - 7, 2, 1, shade(c, 0.25));
    },
  },
  mohawk: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, () => true, 3);
      p.art(hx + 4, hy - 7, [
        '...l.',
        '..hlb',
        '.lhbbd',
        '.llbbd',
        'llbbbd',
        'blbbdd',
        'blbbdk',
        '.bbddk',
        '.bdbdk',
        '..ddk',
        '...k',
      ], locks(c));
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
      p.art(hx, hy - 5, [
        '......l',
        '...h..ll..b',
        'l..ll.lbb.bb.b',
        'll.llblbbdbbdb',
        'blblbbblbdbbbd',
        'bbbbbdbbbdbbdd',
        '.bbdbbbdbbdddk',
        '.dddbdddddbddk',
        'dd..d...d..ddk',
        'd............k',
        'd............k',
      ], locks(c));
    },
  },
  frosted: {
    front(p, hx, hy, c) {
      HAIR.spiky.front(p, hx, hy, c);
      p.recolor(hx, hy - 5, 14, 3, () => '#f4e7b8');
      p.recolor(hx, hy - 2, 14, 1, (cur, i) => i % 3 ? cur : '#d6ac68');
    },
  },
  minifro: fro(8, 6, 1, 2),
  afro: fro(10, 8, 2, 2),
  megafro: fro(12, 9, 2, 3),
  puff: fro(8, 5, -1, 1),
  puffs: {
    back(p, hx, hy, c) {
      curls(p, hx, hy - 2, 4, 4, c);
      curls(p, hx + 13, hy - 2, 4, 4, c);
    },
    front(p, hx, hy, c, skin) {
      hairline(p, hx, hy, c, 1);
      p.set(hx + 6, hy, shade(skin, -0.12)); p.set(hx + 7, hy, shade(skin, -0.12)); p.set(hx + 6, hy + 1, shade(skin, -0.12));
      p.rect(hx - 2, hy - 4, 2, 1, shade(c, 0.25)); p.rect(hx + 10, hy - 4, 2, 1, shade(c, 0.25));
    },
  },
  curly: {
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 5, [
        '......lll..bb',
        '...lllhhblbbbb',
        '.llhhbbblblbbbd',
        '.hlbblbblbbbbddd',
        'llbllbbdbbbdbbbdk',
        'lbblbbdbbbdbbdddk',
        'bbbdbbbdbdbbddbdk',
        'dbddbdd.bdd.dddkk',
        '.dd..d..dd...ddk',
        '.d............dk',
      ], locks(c));
    },
  },
  curltop: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, (i) => i < 2 || i > 11, 5);
      p.art(hx + 1, hy - 4, [
        '..lll..bb',
        '.lhhlblbbbd',
        'llbblblbbbdd',
        'lbllbbbbdbbd',
        'bbdbbbdbdbdk',
        'dbbbddbbdddk',
        '.ddd.ddd.dd',
      ], locks(c));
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
      p.art(hx, hy - 4, [
        '.....l..b',
        '..l..ll.b..bb',
        '.hll.blbdb.bl',
        '.lbblbbbbbdbdd',
        'blbdbbdbbdkbbd',
        'bbbdbbbddbddbd',
        'dbdbdbbddbdbdk',
        '.bd.d..dd.d.d',
        '.d...........',
      ], locks(c));
    },
  },
  cornrows: {
    front(p, hx, hy, c, skin) {
      shavedSides(p, hx, hy, skin, () => true);
      p.art(hx, hy - 2, [
        '...lb.lb.bb',
        '.llbb.lbd.bbd',
        '.blbd.blb.bdb',
        'bl.bb.bbdb.dbk',
        'bd.db.dbdd.bdk',
        'd..dd.dd.d..dk',
      ], locks(c));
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
      strands(p, hx, hy, c, -2, 15, 14);
    },
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 3, [
        '....lblbblbb', '..llbdbbbdbdbb', '.llbdbdbbdbdbbd', 'lbdbdbdbdbdbdbdk',
        'blbdbdbdbdbdbddk', 'bdbdbdbdkdkdkdbk', 'db.d.d....d.d.dk',
      ], locks(c));
      for (let y = 4; y < 14; y++) {
        p.set(hx - 1 + y % 2, hy + y, ramp(c).light);
        p.set(hx + 13 + y % 2, hy + y, c);
      }
      for (const x of [-1, 14]) {
        p.set(hx + x, hy + 13, '#ffda63');
        p.set(hx + x, hy + 14, '#ce7528');
      }
    },
  },
  shortlocs: locs(8),
  locs: locs(14),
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
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 3, [
        '...llll..llbb',
        '..lhhlbdbllbbd',
        '.llhlbbdbbllbbd',
        '.llbbbd..dbbbbdk',
        'lbbbbd....dbbbdk',
        'lbbbd......dbbdk',
        'lbbd........dbdk',
        'bbd..........bdk',
        'bbd..........bdk',
        'bd...........bdk',
        'bd...........bdk',
        'bd...........bdk',
        '.d............d',
      ], locks(c));
    },
  },
  sidepart: {
    front(p, hx, hy, c) {
      sideburns(p, hx, hy, c);
      p.art(hx, hy - 3, [
        '.....llllbb',
        '..ll.lhhllbb',
        '.llldbbllbbbd',
        'lbbddbbbbbdbbd',
        'bbbd.ddbbbbdbd',
        'bb....ddbbbddd',
        'd.......ddd..k',
      ], locks(c));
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
      fadeSides(p, hx, hy, c, skin);
      p.art(hx, hy - 6, [
        '..llllll',
        '.lhhhllbbbb',
        'lllbbbbbbblbb',
        'lbbbbllllbbbd',
        '.bllllbbbbbdd',
        '.bbbbbbbbbddd',
        '.dbbbbbbbdddk',
        '..dddddddddk',
      ], locks(c));
    },
  },
  swoop: {
    front(p, hx, hy, c) {
      p.art(hx, hy - 4, [
        '.....llllbbb',
        '...lhhhllbbbd',
        '..llllbbbbbdbb',
        '.llbbbbllbddbd',
        '.bbbllbbbdkdbd',
        'lbblbbbbddd.bk',
        'bbbbdddd....dk',
        'bbddd........k',
        'bd...........k',
        'd............k',
      ], locks(c));
    },
  },
  mop: {
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 4, [
        '.....llbbbbb',
        '...lhhhllbbbbd',
        '..lllbbblbblbbd',
        '.llbbblblbbbdbbd',
        'llbbllbbbbbdbbbd',
        'lbblbbdbbbdbbdbd',
        'bbbbbbdbbdbbdddk',
        'bdbdbdbdddbdddbk',
        'bbd.d..dd..d.bdk',
        'bd.....d......dk',
        'bd............dk',
        'bd............dk',
        '.d............d',
      ], locks(c));
    },
  },
  bowl: {
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 3, [
        '....llllbbbb',
        '..llhhllllbbbd',
        '.lhhllblbbbbbbd',
        '.llblbbbbbbbbbdk',
        'llbbbbbbbbbbbddk',
        'bbbbbbbbbbbbbddk',
        'dbddddddddddddkk',
        'db............dk',
        'db............dk',
        '.d............k',
      ], locks(c));
    },
  },
  mullet: {
    back(p, hx, hy, c) { box(p, hx - 1, hy + 4, 16, 11, (i, j) => (j > 8 && (i % 3) === 1 ? null : (i + j) % 4 ? c : shade(c, -0.25))); },
    front(p, hx, hy, c) { HAIR.short.front(p, hx, hy, c); p.rect(hx + 3, hy - 1, 6, 1, shade(c, 0.25)); },
  },
  ponytail: {
    back(p, hx, hy, c) {
      p.art(hx + 14, hy + 2, [
        '.ll', 'llbb', 'blbbd', '.lbbd', '.lbbd', '.lbbd', '.bbbd',
        '.bbbd', '..bbdk', '..dbbd', '...dbbd', '....dbd', '.....d',
      ], locks(c));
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
    back(p, hx, hy, c) {
      p.rect(hx - 1, hy + 2, 16, 15, ramp(c).deep);
      p.art(hx - 2, hy + 9, ['.lb', '.lb', '.bb', 'lbb', 'lbd', 'bbd', 'bdk', '.dk'], locks(c));
      p.rect(hx + 14, hy + 6, 2, 11, ramp(c).dark);
    },
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 4, [
        '.....llllbb',
        '...lhhhlllbbbd',
        '..llbbbbbbblbbd',
        '.llbbbbbblbbbddd',
        '.blbbblbbbbbdbdd',
        'lbbblbbbbbddbbdk',
        'lbblbbdddddddbdk',
        'lbbdd........bdk',
        'lbb..........bdk',
        'lbb..........bdk',
        'bbb..........bdk',
        'bbd..........bdk',
        'bbd..........bdk',
        'bbd..........bdk',
        'bbd..........bdk',
        'db............dk',
      ], locks(c));
    },
  },
  shaggy: {
    back(p, hx, hy, c) { strands(p, hx, hy + 2, c, -2, 15, 9); },
    front(p, hx, hy, c) {
      p.art(hx - 1, hy - 4, [
        '.....llllb..b',
        '...lhhllbbbbbd',
        '..llbbbbbllbbbd',
        '.llbblblbbbbbdbb',
        'lbbblbbbdbbbdbbd',
        '.blbbdbbdbddbbdk',
        'bbbdbbbdddbdbdbdk',
        'bbd.bd.dd.bd.bdk',
        'bd..d...d..d.bdk',
        'bd............dk',
        '.d............d',
      ], locks(c));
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
    const r = ramp(c);
    fillHeadRows(p, hx, hy, 9, 12, (i, y) => (i < 4 && y < 11 ? r.light : i >= 10 || y === 12 ? r.dark : c));
    p.rect(hx + 5, hy + 11, 2, 1, r.light);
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
