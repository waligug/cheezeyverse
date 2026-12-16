import { complexion, mix, ramp } from './avatar-palette.js?v=0b2b25e484';

export const SKIN = {
  s1: '#ffe0c4', s9: '#fbe3d0', s10: '#f9d6b6', s2: '#f6c9a0', s11: '#f0c08e', s12: '#eab98f',
  s3: '#e8b088', s13: '#dca575', s14: '#d9a07a', s4: '#d39a6a', s15: '#c98d5c', s16: '#c08562',
  s5: '#b97c4f', s17: '#a97046', s18: '#a5694a', s6: '#9a6239', s19: '#8c5a3c', s20: '#86532f',
  s7: '#7a4a2a', s21: '#6e4228', s22: '#643c25', s8: '#5a3520', s23: '#4b2c1c', s24: '#3e2418',
};

export const HAIR_COLOR = {
  black: '#1f1a17', jet: '#1a1f2e', espresso: '#3d2a1e', brown: '#6b4428', chestnut: '#7d4a2a',
  auburn: '#8a3b1e', copper: '#b3532a', ginger: '#cf6a2c', strawberry: '#d98a5f', dirty: '#a3835a',
  honey: '#c9963f', blond: '#e2b85a', platinum: '#f1e6c2', white: '#eef0f2', salt: '#77736f', gray: '#9aa0a6',
  fire: '#d93a2b', cheddar: '#f5a623', lemon: '#f2dc4b', slime: '#7ccf3a', mint: '#5fd6c4', teal: '#1f9c9c',
  sky: '#3a9fd8', electric: '#2b4fd8', lavender: '#b39ae8', purple: '#7a43c4', pink: '#e889b5', hotpink: '#e0408a',
};

export const GEAR_COLOR = {
  white: '#f4f7fa', silver: '#c3ccd5', gray: '#7d8794', black: '#23272e', red: '#d6453d', maroon: '#7d2230',
  coral: '#f2776b', orange: '#ef7d22', cheddar: '#f5a623', gold: '#d9a53a', yellow: '#f3d23c', lime: '#9ad13a',
  green: '#3f9a2e', forest: '#245a33', aqua: '#1a9c8c', mint: '#6fe0c8', sky: '#3a9fd8', royal: '#2b55c9',
  navy: '#1b3a6b', purple: '#6b4bb3', lavender: '#b49be6', pink: '#e889b5', magenta: '#c43a8f', tan: '#c8a77a',
};

export const EYE_COLOR = {
  dark: '#1b2230', brown: '#5a3420', hazel: '#7a5a2a', amber: '#a8661c', green: '#2f7a4a',
  blue: '#2f6fb3', ice: '#6fa8d6', gray: '#6b7a88',
};

export const OUTLINE = '#1b2230';

const SHAPES = {
  round: [[2, 11], [1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [3, 10]],
  oval: [[3, 10], [1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [3, 10], [4, 9]],
  square: [[1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11]],
  long: [[2, 11], [1, 12], [1, 12], [1, 12], [1, 12], [1, 12], [0, 13], [0, 13], [0, 13], [1, 12], [1, 12], [2, 11], [4, 9]],
  heart: [[1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [3, 10], [5, 8]],
  wide: [[2, 11], [1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11]],
  chiseled: [[1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [4, 9]],
  diamond: [[4, 9], [2, 11], [1, 12], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [0, 13], [1, 12], [2, 11], [3, 10], [4, 9]],
};
export const FACE_SHAPES = Object.keys(SHAPES);

let HEAD = SHAPES.round;

export function setHeadShape(id) {
  HEAD = SHAPES[id] || SHAPES.round;
}

export function headRow(r) {
  return HEAD[r] || null;
}

export function drawHead(p, hx, hy, skin, shape) {
  const t = complexion(skin);
  HEAD.forEach(([a, b], r) => {
    const y = hy + r;
    p.rect(hx + a, y, b - a + 1, 1, r === 12 ? t.dark : t.base);
    if (r < 10) p.rect(hx + a, y, r <= 5 ? 4 : 2, 1, t.light);
    if (r >= 9) p.set(hx + a, y, t.dark);
    p.rect(hx + b - (r >= 8 ? 2 : 1), y, r >= 8 ? 3 : 2, 1, t.dark);
    p.set(hx + b, y, t.deep);
    if (r >= 10) p.set(hx + b - 1, y, t.deep);
  });
  p.rect(hx + 2, hy + 8, 2, 1, t.shine);
  p.set(hx + 10, hy + 8, t.light);
  p.rect(hx + 5, hy + 11, 3, 1, t.light);
  p.rect(hx + 3, hy + 2, 4, 1, t.light);
  p.set(hx + 6, hy + 7, t.shine);
  if (shape === 'chiseled') {
    p.rect(hx + 5, hy + 12, 4, 1, t.deep);
    p.set(hx + 2, hy + 10, t.dark);
    p.set(hx + 11, hy + 10, t.deep);
  }
  if (shape === 'wide') p.rect(hx + 2, hy + 9, 2, 1, t.light);
}

export const EARS = {
  normal(p, hx, hy, skin) { ear(p, hx, hy, skin, 6, 8, 1); },
  small(p, hx, hy, skin) { ear(p, hx, hy, skin, 7, 8, 1); },
  big(p, hx, hy, skin) { ear(p, hx, hy, skin, 5, 9, 1); ear(p, hx, hy, skin, 6, 8, 2); },
  round(p, hx, hy, skin) { ear(p, hx, hy, skin, 6, 8, 2); },
  low(p, hx, hy, skin) { ear(p, hx, hy, skin, 7, 9, 1); },
  pointy(p, hx, hy, skin) { ear(p, hx, hy, skin, 6, 8, 1); ear(p, hx, hy, skin, 5, 6, 1, -1); },
};

function ear(p, hx, hy, skin, from, to, w, inset = 0) {
  const t = complexion(skin);
  const row = headRow(7) || [0, 13];
  for (let r = from; r <= to; r++) {
    for (let k = 1; k <= w; k++) {
      const fold = k === 1 && r === 7;
      p.set(hx + row[0] - k + inset, hy + r, fold ? t.deep : r === from ? t.shine : t.dark);
      p.set(hx + row[1] + k - inset, hy + r, fold ? t.ink : r === from ? t.base : t.dark);
    }
  }
}

export function earAnchors(hx, hy) {
  const row = headRow(7) || [0, 13];
  return { lx: hx + row[0] - 1, rx: hx + row[1] + 1, y: hy + 8 };
}

const L = (p, hx, hy, pts, col) => pts.forEach(([x, y]) => p.set(hx + x, hy + y, col));
const both = (p, hx, hy, pts, col) => { L(p, hx, hy, pts, col); L(p, hx, hy, pts.map(([x, y]) => [13 - x, y]), col); };

export const EYES = {
  classic(p, hx, hy, k) {
    for (const x of [3, 9]) {
      p.rect(hx + x, hy + 6, 2, 2, '#fff9eb');
      const iris = hx + (x === 3 ? 4 : 9);
      p.set(iris, hy + 6, '#141328');
      p.set(iris, hy + 7, k.eye);
    }
  },
  dots(p, hx, hy, k) { p.set(hx + 4, hy + 7, k.eye); p.set(hx + 9, hy + 7, k.eye); },
  big(p, hx, hy, k) {
    for (const x of [3, 9]) {
      p.rect(hx + x, hy + 6, 2, 2, k.eye);
      p.set(hx + x, hy + 6, '#ffffff');
      p.set(hx + x + 1, hy + 6, '#141328');
      p.rect(hx + (x === 3 ? 2 : 11), hy + 6, 1, 2, '#fff9eb');
    }
  },
  wide(p, hx, hy, k) {
    p.rect(hx + 3, hy + 6, 2, 2, '#ffffff'); p.rect(hx + 9, hy + 6, 2, 2, '#ffffff');
    p.set(hx + 4, hy + 7, k.eye); p.set(hx + 9, hy + 7, k.eye);
    p.rect(hx + 3, hy + 5, 2, 1, k.lid); p.rect(hx + 9, hy + 5, 2, 1, k.lid);
  },
  sleepy(p, hx, hy, k) {
    p.rect(hx + 3, hy + 7, 2, 1, k.eye); p.rect(hx + 9, hy + 7, 2, 1, k.eye);
    p.rect(hx + 3, hy + 6, 2, 1, k.lid); p.rect(hx + 9, hy + 6, 2, 1, k.lid);
  },
  squint(p, hx, hy, k) { p.rect(hx + 3, hy + 7, 2, 1, k.eye); p.rect(hx + 9, hy + 7, 2, 1, k.eye); },
  happy(p, hx, hy, k) { both(p, hx, hy, [[3, 7], [4, 6], [5, 7]], k.eye); },
  wink(p, hx, hy, k) { p.rect(hx + 4, hy + 6, 1, 2, k.eye); p.set(hx + 3, hy + 6, '#ffffff'); L(p, hx, hy, [[8, 7], [9, 7], [10, 7]], k.eye); },
  lashes(p, hx, hy, k) { EYES.classic(p, hx, hy, k); p.set(hx + 2, hy + 6, k.eye); p.set(hx + 11, hy + 6, k.eye); },
  side(p, hx, hy, k) { p.rect(hx + 5, hy + 6, 1, 2, k.eye); p.rect(hx + 10, hy + 6, 1, 2, k.eye); p.set(hx + 4, hy + 6, '#ffffff'); p.set(hx + 9, hy + 6, '#ffffff'); },
  tired(p, hx, hy, k) { EYES.classic(p, hx, hy, k); p.rect(hx + 3, hy + 8, 2, 1, k.lid); p.rect(hx + 9, hy + 8, 2, 1, k.lid); },
  glare(p, hx, hy, k) { EYES.classic(p, hx, hy, k); p.set(hx + 3, hy + 6, k.lid); p.set(hx + 10, hy + 6, k.lid); p.set(hx + 5, hy + 6, k.lid); p.set(hx + 8, hy + 6, k.lid); },
};

export const BROWS = {
  straight(p, hx, hy, k) { p.rect(hx + 3, hy + 4, 3, 1, k.brow); p.rect(hx + 8, hy + 4, 3, 1, k.brow); },
  thick(p, hx, hy, k) { p.rect(hx + 3, hy + 4, 3, 1, k.brow); p.rect(hx + 8, hy + 4, 3, 1, k.brow); p.rect(hx + 3, hy + 3, 3, 1, k.brow2); p.rect(hx + 8, hy + 3, 3, 1, k.brow2); },
  thin(p, hx, hy, k) { p.rect(hx + 3, hy + 4, 3, 1, k.browSoft); p.rect(hx + 8, hy + 4, 3, 1, k.browSoft); },
  arched(p, hx, hy, k) { both(p, hx, hy, [[3, 5], [4, 4], [5, 4]], k.brow); p.set(hx + 4, hy + 3, k.brow2); p.set(hx + 9, hy + 3, k.brow2); },
  angry(p, hx, hy, k) { both(p, hx, hy, [[3, 4], [4, 4], [5, 5]], k.brow); },
  worried(p, hx, hy, k) { both(p, hx, hy, [[3, 5], [4, 5], [5, 4]], k.brow); },
  raised(p, hx, hy, k) { p.rect(hx + 3, hy + 3, 3, 1, k.brow); p.rect(hx + 8, hy + 3, 3, 1, k.brow); },
  cocky(p, hx, hy, k) { p.rect(hx + 3, hy + 3, 3, 1, k.brow); p.rect(hx + 8, hy + 4, 3, 1, k.brow); },
  unibrow(p, hx, hy, k) { p.rect(hx + 3, hy + 4, 8, 1, k.brow); p.rect(hx + 6, hy + 4, 2, 1, k.brow2); },
  cut(p, hx, hy, k) { p.set(hx + 3, hy + 4, k.brow); p.set(hx + 5, hy + 4, k.brow); p.rect(hx + 8, hy + 4, 3, 1, k.brow); },
  bushy(p, hx, hy, k) { BROWS.thick(p, hx, hy, k); p.set(hx + 2, hy + 4, k.brow); p.set(hx + 11, hy + 4, k.brow); },
};

export const NOSES = {
  button(p, hx, hy, k) { p.rect(hx + 6, hy + 8, 2, 1, k.nose); },
  small(p, hx, hy, k) { p.rect(hx + 6, hy + 8, 2, 1, k.noseSoft); },
  wide(p, hx, hy, k) { p.rect(hx + 5, hy + 8, 4, 1, k.noseSoft); p.set(hx + 5, hy + 8, k.nose); p.set(hx + 8, hy + 8, k.nose); },
  long(p, hx, hy, k) { p.set(hx + 7, hy + 6, k.noseSoft); p.set(hx + 7, hy + 7, k.noseSoft); p.rect(hx + 6, hy + 8, 2, 1, k.nose); },
  round(p, hx, hy, k) { p.rect(hx + 6, hy + 7, 2, 2, k.noseSoft); p.set(hx + 6, hy + 7, k.noseHi); p.set(hx + 7, hy + 8, k.nose); },
  pointy(p, hx, hy, k) { p.set(hx + 7, hy + 7, k.nose); p.rect(hx + 6, hy + 8, 2, 1, k.nose); p.set(hx + 8, hy + 8, k.noseSoft); },
  flat(p, hx, hy, k) { p.rect(hx + 5, hy + 8, 4, 1, k.noseSoft); p.rect(hx + 6, hy + 8, 2, 1, k.nose); },
};

export const MOUTHS = {
  neutral(p, hx, hy, k) { p.rect(hx + 5, hy + 10, 4, 1, k.lip); },
  smile(p, hx, hy, k) { p.set(hx + 4, hy + 9, k.lip); p.set(hx + 9, hy + 9, k.lip); p.rect(hx + 5, hy + 10, 4, 1, k.lip); },
  grin(p, hx, hy, k) { p.rect(hx + 4, hy + 9, 6, 1, k.mouth); p.rect(hx + 5, hy + 9, 4, 1, '#ffffff'); p.rect(hx + 5, hy + 10, 4, 1, k.mouth); },
  laugh(p, hx, hy, k) { p.rect(hx + 4, hy + 9, 6, 1, '#ffffff'); p.rect(hx + 4, hy + 10, 6, 1, k.mouth); p.rect(hx + 5, hy + 11, 4, 1, k.mouth); p.rect(hx + 6, hy + 11, 2, 1, '#e86a7a'); },
  smirk(p, hx, hy, k) { p.rect(hx + 6, hy + 10, 3, 1, k.lip); p.set(hx + 9, hy + 9, k.lip); },
  frown(p, hx, hy, k) { p.rect(hx + 5, hy + 10, 4, 1, k.lip); p.set(hx + 4, hy + 11, k.lip); p.set(hx + 9, hy + 11, k.lip); },
  ooh(p, hx, hy, k) { p.rect(hx + 6, hy + 10, 2, 2, k.mouth); },
  tongue(p, hx, hy, k) { p.rect(hx + 4, hy + 10, 6, 1, k.mouth); p.rect(hx + 6, hy + 10, 2, 2, '#e86a7a'); p.set(hx + 7, hy + 11, '#c94d60'); },
  small(p, hx, hy, k) { p.rect(hx + 6, hy + 10, 2, 1, k.lip); },
  grit(p, hx, hy, k) { p.rect(hx + 4, hy + 10, 6, 1, '#ffffff'); p.rect(hx + 4, hy + 9, 6, 1, k.mouth); p.rect(hx + 4, hy + 11, 6, 1, k.mouth); p.set(hx + 6, hy + 10, '#c9cfd6'); p.set(hx + 8, hy + 10, '#c9cfd6'); },
  guard(p, hx, hy, k) { p.rect(hx + 4, hy + 9, 6, 1, k.mouth); p.rect(hx + 5, hy + 9, 4, 1, '#f5a623'); p.set(hx + 6, hy + 9, '#ffcf5a'); p.rect(hx + 5, hy + 10, 4, 1, k.mouth); },
  gap(p, hx, hy, k) { MOUTHS.grin(p, hx, hy, k); p.set(hx + 7, hy + 9, k.mouth); },
  whistle(p, hx, hy, k) { p.rect(hx + 6, hy + 10, 2, 1, k.mouth); p.set(hx + 6, hy + 9, k.lip); p.set(hx + 7, hy + 11, k.lip); },
};

export const MARKS = {
  none() {},
  freckles(p, hx, hy, k) { [[2, 8], [3, 9], [4, 8], [9, 8], [10, 9], [11, 8]].forEach(([x, y]) => p.set(hx + x, hy + y, k.freckle)); },
  blush(p, hx, hy, k) { p.rect(hx + 2, hy + 8, 2, 1, k.blush); p.rect(hx + 10, hy + 8, 2, 1, k.blush); },
  mole(p, hx, hy, k) { p.set(hx + 10, hy + 9, k.mole); },
  scar(p, hx, hy, k) { p.set(hx + 10, hy + 3, k.scar); p.set(hx + 10, hy + 4, k.scar); p.set(hx + 11, hy + 5, k.scar); },
  cheekscar(p, hx, hy, k) { p.set(hx + 2, hy + 8, k.scar); p.set(hx + 3, hy + 9, k.scar); p.set(hx + 2, hy + 10, k.scar); },
  eyeblack(p, hx, hy) { p.rect(hx + 2, hy + 8, 3, 1, '#1b1b1f'); p.rect(hx + 9, hy + 8, 3, 1, '#1b1b1f'); },
  strip(p, hx, hy) { p.rect(hx + 5, hy + 7, 4, 1, '#f1ece4'); p.set(hx + 5, hy + 7, '#d9d1c4'); p.set(hx + 8, hy + 7, '#d9d1c4'); },
  bandaid(p, hx, hy) { p.rect(hx + 10, hy + 8, 3, 2, '#e9b98c'); p.set(hx + 11, hy + 8, '#d29a6d'); p.set(hx + 11, hy + 9, '#d29a6d'); },
  dimples(p, hx, hy, k) { p.set(hx + 3, hy + 10, k.freckle); p.set(hx + 10, hy + 10, k.freckle); },
  paint(p, hx, hy) { p.rect(hx + 2, hy + 8, 2, 1, '#f5a623'); p.rect(hx + 2, hy + 9, 2, 1, '#3a9fd8'); p.rect(hx + 10, hy + 8, 2, 1, '#f5a623'); p.rect(hx + 10, hy + 9, 2, 1, '#3a9fd8'); },
};

export const FACE_PRESETS = {
  chill: { eyes: 'classic', brows: 'straight', mouth: 'neutral', marks: 'none' },
  smile: { eyes: 'classic', brows: 'straight', mouth: 'smile', marks: 'none' },
  grin: { eyes: 'classic', brows: 'straight', mouth: 'grin', marks: 'none' },
  focused: { eyes: 'classic', brows: 'angry', mouth: 'small', marks: 'none' },
  sleepy: { eyes: 'sleepy', brows: 'straight', mouth: 'small', marks: 'none' },
  wide: { eyes: 'wide', brows: 'raised', mouth: 'ooh', marks: 'none' },
  smirk: { eyes: 'classic', brows: 'cocky', mouth: 'smirk', marks: 'none' },
  freckles: { eyes: 'classic', brows: 'straight', mouth: 'smile', marks: 'freckles' },
};

export function faceKit(skin, hair, brow, eye) {
  const t = complexion(skin);
  const h = ramp(brow || hair);
  return {
    eye: eye || '#141328', brow: h.dark, brow2: h.base, browSoft: mix(h.base, skin, 0.3),
    lip: t.ink, mouth: '#311424', lid: t.deep, freckle: t.deep,
    nose: mix(t.deep, t.base, 0.22), noseSoft: t.dark, noseHi: t.shine,
    blush: mix(t.base, '#f35769', 0.53), mole: t.ink, scar: t.shine,
  };
}
