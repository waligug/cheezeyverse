import { Pix, shade, toCanvas, rng, hash, drawNumber } from './pixel.js?v=676662ff72';
import {
  SKIN, HAIR_COLOR, GEAR_COLOR, EYE_COLOR, OUTLINE, FACE_SHAPES, EARS, EYES, BROWS, NOSES, MOUTHS, MARKS, FACE_PRESETS,
  drawHead, faceKit, setHeadShape,
} from './avatar-parts.js?v=568dd07d2b';
import { HAIR, BEARD } from './avatar-hair.js?v=b02b5a8750';
import { HEADWEAR, EYEWEAR, COVERS_HAIR, drawEarrings, drawChain } from './avatar-gear.js?v=143b3c5bb7';
import { POSES, POSE_LIST, POSE_FRAMES, LEGS, drawArm, drawBall } from './avatar-poses.js?v=042abfbe82';

export const W = 36;
export const H = 62;
const SIDES = ['none', 'left', 'right', 'both'];
const HEX = /^#[0-9a-f]{6}$/i;
const gear = Object.keys(GEAR_COLOR);

export const PARTS = {
  skin: Object.keys(SKIN),
  face_shape: FACE_SHAPES,
  eyes: Object.keys(EYES),
  eye_color: Object.keys(EYE_COLOR),
  brows: Object.keys(BROWS),
  nose: Object.keys(NOSES),
  ears: Object.keys(EARS),
  mouth: Object.keys(MOUTHS),
  marks: Object.keys(MARKS),
  face: Object.keys(FACE_PRESETS),
  hair: Object.keys(HAIR),
  hair_color: Object.keys(HAIR_COLOR),
  facial_hair: Object.keys(BEARD),
  facial_hair_color: ['match', ...Object.keys(HAIR_COLOR)],
  headwear: Object.keys(HEADWEAR),
  headwear_color: gear,
  eyewear: Object.keys(EYEWEAR),
  earrings: ['none', 'stud', 'studs', 'gold-stud', 'gold-studs', 'hoop', 'hoops', 'gold-hoop', 'gold-hoops'],
  chain: ['none', 'silver', 'gold', 'cuban', 'cheese', 'ball', 'beads', 'ice'],
  undershirt: ['none', 'tee', 'long'],
  undershirt_color: gear,
  sleeve: SIDES,
  sleeve_color: gear,
  wristband: SIDES,
  wristband_color: gear,
  tape: SIDES,
  leg_sleeve: SIDES,
  leg_sleeve_color: gear,
  knee_pad: SIDES,
  knee_pad_color: gear,
  socks: ['none', 'ankle', 'crew', 'crew-stripe', 'tall', 'tall-stripe'],
  sock_color: gear,
  shoe_style: ['low', 'mid', 'high', 'retro', 'runner', 'laced'],
  shoes: gear,
  shoe_accent: gear,
  jersey_color: gear,
  pose: POSE_LIST.filter((p) => p !== 'sit'),
};
export const COLORS = { skin: SKIN, hair_color: HAIR_COLOR, gear: GEAR_COLOR, eye_color: EYE_COLOR };
export { POSE_LIST, POSE_FRAMES };

const BUILDS = {
  lean: { jw: 12, aw: 3, lw: 4 },
  athletic: { jw: 14, aw: 3, lw: 4 },
  strong: { jw: 16, aw: 4, lw: 5 },
};

export const DEFAULT_AVATAR = {
  skin: 's4', face_shape: 'round', eyes: 'classic', eye_color: 'dark', brows: 'straight', nose: 'button', ears: 'normal',
  mouth: 'smile', marks: 'none', face: 'smile', hair: 'fade', hair_color: 'black', facial_hair: 'none', facial_hair_color: 'match',
  headwear: 'none', headwear_color: 'white', eyewear: 'none', earrings: 'none', chain: 'none',
  undershirt: 'none', undershirt_color: 'white', sleeve: 'none', sleeve_color: 'white', wristband: 'none', wristband_color: 'white',
  tape: 'none', leg_sleeve: 'none', leg_sleeve_color: 'black', knee_pad: 'none', knee_pad_color: 'black',
  socks: 'crew', sock_color: 'white', shoe_style: 'low', shoes: 'white', shoe_accent: 'white',
  jersey_color: 'sky', number: 7, height_in: 74, build: 'athletic', pose: 'stand',
};

const LEGACY_ORDER = {
  face: ['chill', 'smile', 'grin', 'focused', 'sleepy', 'wide', 'smirk', 'freckles'],
  hair: ['bald', 'buzz', 'short', 'fade', 'flattop', 'afro', 'puff', 'spiky', 'mohawk', 'cornrows', 'locs', 'long', 'bun', 'twists', 'swoop', 'curly'],
  shoes: ['white', 'black', 'red', 'sky', 'cheddar', 'green', 'purple', 'pink'],
  skin: ['s1', 's2', 's3', 's4', 's5', 's6', 's7', 's8'],
};
const ALIASES = {
  hair_color: { blonde: 'blond', red: 'ginger', grey: 'gray', silver: 'platinum' },
  sleeve: { short: 'right', long: 'both', yes: 'right' },
  shoes: { grey: 'gray', blue: 'sky', yellow: 'yellow' },
  jersey_color: { blue: 'sky', grey: 'gray' },
};

export function normalizeAvatar(raw) {
  const src = raw && typeof raw === 'object' ? raw : {};
  const s = { ...DEFAULT_AVATAR };
  const preset = FACE_PRESETS[typeof src.face === 'number' ? LEGACY_ORDER.face[Math.abs(src.face) % 8] : src.face];
  if (preset && !('mouth' in src)) Object.assign(s, preset);
  const hw = src.headwear;
  if (typeof hw === 'string' && hw.startsWith('band-')) { s.headwear = 'band'; s.headwear_color = hw.slice(5); }
  else if (hw === 'goggles') { s.headwear = 'none'; if (!src.eyewear) s.eyewear = 'goggles'; }
  for (const [k, v] of Object.entries(src)) {
    if (v == null) continue;
    if (k === 'number' || k === 'height_in') { if (Number.isFinite(Number(v))) s[k] = Number(v); continue; }
    if (k === 'build') { s.build = BUILDS[v] ? v : s.build; continue; }
    if (k === 'headwear' && typeof v === 'string' && (v.startsWith('band-') || v === 'goggles')) continue;
    const list = PARTS[k];
    if (!list) continue;
    if (typeof v === 'number') {
      const order = LEGACY_ORDER[k] || list;
      s[k] = order[Math.abs(Math.floor(v)) % order.length];
      if (k === 'face' && !('mouth' in src)) Object.assign(s, FACE_PRESETS[s.face]);
      continue;
    }
    const id = ALIASES[k]?.[v] || v;
    if (list.includes(id) || (k === 'jersey_color' && HEX.test(id))) s[k] = id;
    else if (k === 'headwear' && String(v).startsWith('band')) s.headwear = 'band';
  }
  if (!GEAR_COLOR[s.headwear_color]) s.headwear_color = 'white';
  return s;
}

function stretch(heightIn) {
  const t = Math.min(1, Math.max(0, ((heightIn || 74) - 64) / 22));
  const total = Math.round(t * 10);
  const torso = Math.floor(total / 3);
  return { torso, leg: total - torso };
}

function trimFor(jersey) {
  if (HEX.test(jersey)) {
    const n = parseInt(jersey.slice(1), 16);
    const lum = 0.299 * (n >> 16) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255);
    return lum > 170 ? GEAR_COLOR.navy : GEAR_COLOR.white;
  }
  if (jersey === 'white' || jersey === 'silver' || jersey === 'yellow' || jersey === 'mint') return GEAR_COLOR.navy;
  if (jersey === 'cheddar' || jersey === 'gold' || jersey === 'lime') return GEAR_COLOR.white;
  if (jersey === 'black' || jersey === 'navy' || jersey === 'forest') return GEAR_COLOR.cheddar;
  return GEAR_COLOR.white;
}

const onSide = (val, side) => val === 'both' || (side === 'L' ? val === 'left' : val === 'right');
const SOCK_H = { none: 0, ankle: 1, crew: 3, 'crew-stripe': 3, tall: 5, 'tall-stripe': 5 };

function drawLeg(p, s, o) {
  const { x, legTop, shoeTop, lw, skin, n } = o;
  const side = n ? 'R' : 'L';
  const skinDark = shade(skin, -0.16);
  const len = shoeTop - legTop;
  p.rect(x, legTop, lw, len, skin);
  p.rect(x + lw - 1, legTop, 1, len, skinDark);
  if (onSide(s.leg_sleeve, side)) {
    const c = GEAR_COLOR[s.leg_sleeve_color];
    p.rect(x, legTop, lw, len, c);
    p.rect(n ? x + lw - 1 : x, legTop, 1, len, shade(c, c === GEAR_COLOR.white ? -0.12 : 0.18));
  }
  const sh = Math.min(SOCK_H[s.socks] ?? 3, len);
  if (sh) {
    const sc = GEAR_COLOR[s.sock_color];
    p.rect(x, shoeTop - sh, lw, sh, sc);
    p.rect(n ? x + lw - 1 : x, shoeTop - sh, 1, sh, shade(sc, sc === GEAR_COLOR.white ? -0.1 : 0.15));
    if (s.socks.endsWith('stripe')) {
      const st = sc === o.jersey ? GEAR_COLOR.white : o.jersey;
      p.rect(x, shoeTop - sh, lw, 1, st);
      if (sh >= 5) p.rect(x, shoeTop - sh + 2, lw, 1, st);
    }
  }
  if (onSide(s.knee_pad, side) && len >= 4) {
    const kc = GEAR_COLOR[s.knee_pad_color];
    const ky = legTop + Math.max(2, Math.floor((len - sh) / 2) - 1);
    p.rect(x, ky, lw, 3, kc);
    p.rect(x, ky, lw, 1, shade(kc, 0.25));
    p.rect(n ? x + lw - 1 : x, ky, 1, 3, shade(kc, -0.2));
  }
  drawShoe(p, s, { x, shoeTop, lw, n, splay: o.splay });
}

function drawShoe(p, s, { x, shoeTop, lw, n, splay }) {
  const shoe = GEAR_COLOR[s.shoes] || GEAR_COLOR.white;
  const accent = GEAR_COLOR[s.shoe_accent] || GEAR_COLOR.white;
  const sole = s.shoe_style === 'runner' ? accent : '#f4f7fa';
  const out = n ? splay : -splay;
  const sx = (n ? x : x - 1) + out;
  const wide = n ? sx : sx - 1;
  if (s.shoe_style === 'mid' || s.shoe_style === 'high' || s.shoe_style === 'laced') {
    const tall = s.shoe_style === 'mid' ? 1 : 2;
    p.rect(x + out, shoeTop - tall, lw, tall, shoe);
    p.rect(x + out, shoeTop - tall, lw, 1, shade(shoe, s.shoes === 'white' ? -0.12 : 0.2));
    if (s.shoe_style === 'high') p.rect(x + out, shoeTop - 1, lw, 1, accent);
    if (s.shoe_style === 'laced') for (let j = 0; j < tall; j++) p.set(x + out + Math.floor(lw / 2), shoeTop - tall + j, '#f4f7fa');
  }
  p.rect(sx, shoeTop, lw + 1, 1, shoe);
  p.rect(wide, shoeTop + 1, lw + 2, 2, shoe);
  p.rect(wide, shoeTop + 2, lw + 2, 1, sole);
  p.set(n ? sx + lw : sx, shoeTop + 1, shade(shoe, s.shoes === 'white' ? -0.35 : 0.45));
  if (s.shoe_style === 'retro') { p.rect(wide + 1, shoeTop + 1, lw, 1, accent); p.set(n ? wide + lw : wide + 1, shoeTop, accent); }
  if (s.shoe_style === 'runner') p.set(n ? wide + lw + 1 : wide, shoeTop + 1, accent);
  if (s.shoe_style === 'low' && s.shoe_accent !== 'white') p.set(n ? sx + 1 : sx + lw - 1, shoeTop + 1, accent);
}

export function avatarPix(raw, { pose = 'stand', blink = false, frame = 0 } = {}) {
  const s = normalizeAvatar(raw);
  const b = BUILDS[s.build] || BUILDS.athletic;
  const skin = SKIN[s.skin] || SKIN.s4;
  const skinDark = shade(skin, -0.16);
  const hairCol = HAIR_COLOR[s.hair_color] || HAIR_COLOR.black;
  const beardCol = HAIR_COLOR[s.facial_hair_color] || hairCol;
  const jersey = GEAR_COLOR[s.jersey_color] || (HEX.test(s.jersey_color) ? s.jersey_color : GEAR_COLOR.sky);
  const jerseyDark = shade(jersey, -0.2);
  const trim = trimFor(s.jersey_color);
  const { torso: tx, leg: lx } = stretch(s.height_in);
  const poseFn = POSES[pose] || POSES.stand;
  const legsId = poseFn({ sxL: 0, sxR: 0, sy: 0, A: 0, x0: 0, x1: 0, aw: 0, hx: 0, hy: 0, waist: 0, floor: 0, frame }).legs;
  const legs = LEGS[legsId] || LEGS.stand;
  const sit = legsId === 'sit';
  const p = new Pix(W, H);

  const lift = legs.lift || 0;
  const shoeTop = H - 4 - lift;
  const legLen = legs.len + lx;
  const legTop = shoeTop - 3 - legLen;
  const shortsH = legs.shorts;
  const shortsTop = legTop - shortsH + 2;
  const torsoH = 11 + tx;
  const torsoTop = shortsTop - torsoH + 1;
  const hy = torsoTop - 14;
  const hx = 11;
  const x0 = 18 - b.jw / 2;
  const x1 = x0 + b.jw - 1;
  const armLen = torsoH + 4;
  const ctx = {
    sxL: x0 - b.aw - 1, sxR: x1 + 2, sy: torsoTop, A: armLen - b.aw, x0, x1, aw: b.aw, hx, hy,
    waist: torsoTop + torsoH - b.aw - 1, floor: H - 4, frame,
  };
  const spec = poseFn(ctx);

  const hairDef = COVERS_HAIR.has(s.headwear) ? null : HAIR[s.hair];
  hairDef?.back?.(p, hx, hy, hairCol, skin);

  const legX = [18 - legs.gap - b.lw, 18 + legs.gap];
  legX.forEach((x, n) => drawLeg(p, s, { x, legTop, shoeTop, lw: b.lw, skin, n, splay: legs.splay, jersey }));

  const sw = b.jw + 2;
  const sx0 = 18 - sw / 2;
  p.rect(sx0, shortsTop, sw, shortsH, jersey);
  p.rect(sx0, shortsTop, sw, 1, jerseyDark);
  p.rect(sx0, shortsTop + 1, 1, shortsH - 1, trim);
  p.rect(sx0 + sw - 1, shortsTop + 1, 1, shortsH - 1, trim);
  p.rect(18 + Math.floor(sw / 2) - 3, shortsTop + 1, 2, shortsH - 1, jerseyDark);
  if (!sit) {
    const cut = legs.gap >= 3 ? 3 : 2;
    for (let y = shortsTop + shortsH - cut; y < shortsTop + shortsH; y++) for (let x = 18 - legs.gap; x < 18 + legs.gap; x++) p.clear(x, y);
  }

  const tee = GEAR_COLOR[s.undershirt_color] || GEAR_COLOR.white;
  const look = {
    aw: b.aw, skin,
    tape: (side) => onSide(s.tape, side),
    colorAt(t, L, side) {
      if (t >= L - 2) return skinDark;
      if (onSide(s.wristband, side) && t >= L - 4) return GEAR_COLOR[s.wristband_color];
      if (s.undershirt === 'long') return tee;
      if (s.undershirt === 'tee' && t < 4) return tee;
      if (onSide(s.sleeve, side) && t >= 2 && t < L - 4) return GEAR_COLOR[s.sleeve_color] || GEAR_COLOR.white;
      return skin;
    },
  };
  const shoulder = s.undershirt === 'none' ? skin : tee;
  p.rect(x0 - 1, torsoTop, 1, 3, shoulder);
  p.rect(x1 + 1, torsoTop, 1, 3, shoulder);
  if (spec.ball?.under) drawBall(p, spec.ball.x, spec.ball.y);
  spec.arms.forEach((arm) => drawArm(p, arm, 'back', look));

  p.rect(x0, torsoTop, b.jw, torsoH, jersey);
  p.rect(x1 - 1, torsoTop + 2, 2, torsoH - 2, jerseyDark);
  p.rect(x0, torsoTop + 2, 1, torsoH - 2, shade(jersey, 0.2));
  p.rect(x0 + 4, torsoTop, b.jw - 8, 2, shoulder);
  p.rect(x0 + 5, torsoTop + 2, b.jw - 10, 1, shoulder);
  if (s.undershirt !== 'none') { p.rect(x0 + 6, torsoTop, b.jw - 12, 1, skin); }
  p.rect(x0 + 3, torsoTop, 1, 2, trim); p.rect(x1 - 3, torsoTop, 1, 2, trim);
  p.rect(x0 + 4, torsoTop + 2, 1, 1, trim); p.rect(x1 - 4, torsoTop + 2, 1, 1, trim);
  p.rect(x0 + 5, torsoTop + 3, b.jw - 10, 1, trim);
  [x0, x1].forEach((x) => { p.clear(x, torsoTop); p.clear(x, torsoTop + 1); });
  p.rect(x0 + 1, torsoTop, 2, 1, jersey); p.rect(x1 - 2, torsoTop, 2, 1, jersey);
  p.rect(x0, torsoTop + 2, 1, 1, trim); p.rect(x1, torsoTop + 2, 1, 1, trim);
  p.rect(x0, torsoH + torsoTop - 1, b.jw, 1, jerseyDark);
  drawNumber(p, Math.max(0, Math.min(99, s.number | 0)), 18, torsoTop + 5 + Math.floor(tx / 2), trim);
  drawChain(p, 18, torsoTop, s.chain);

  spec.arms.forEach((arm) => drawArm(p, arm, 'front', look));

  setHeadShape(s.face_shape);
  p.rect(15, hy + 13, 6, 2, skinDark);
  (EARS[s.ears] || EARS.normal)(p, hx, hy, skin);
  drawHead(p, hx, hy, skin, s.face_shape);
  const kit = faceKit(skin, hairCol, s.hair === 'bald' || s.hair === 'shaved' ? beardCol : hairCol, EYE_COLOR[s.eye_color]);
  (MARKS[s.marks] || MARKS.none)(p, hx, hy, kit);
  if (blink) { p.rect(hx + 2, hy + 6, 4, 1, skin); p.rect(hx + 8, hy + 6, 4, 1, skin); p.rect(hx + 3, hy + 7, 2, 1, kit.eye); p.rect(hx + 9, hy + 7, 2, 1, kit.eye); }
  else (EYES[s.eyes] || EYES.classic)(p, hx, hy, kit);
  (BROWS[s.brows] || BROWS.straight)(p, hx, hy, kit);
  (NOSES[s.nose] || NOSES.button)(p, hx, hy, kit);
  (BEARD[s.facial_hair] || BEARD.none)(p, hx, hy, beardCol, skin);
  (MOUTHS[s.mouth] || MOUTHS.smile)(p, hx, hy, kit);
  if (s.facial_hair === 'mustache' || s.facial_hair === 'biker' || s.facial_hair === 'muttonchops' || s.facial_hair === 'strapstache' || s.facial_hair === 'anchor') p.rect(hx + 4, hy + 9, 6, 1, beardCol);
  if (COVERS_HAIR.has(s.headwear)) HAIR[s.hair]?.front?.(p, hx, hy, hairCol, skin);
  else hairDef?.front?.(p, hx, hy, hairCol, skin);
  drawEarrings(p, hx, hy, s.earrings);
  (HEADWEAR[s.headwear] || HEADWEAR.none)(p, hx, hy, GEAR_COLOR[s.headwear_color] || GEAR_COLOR.white);
  (EYEWEAR[s.eyewear] || EYEWEAR.none)(p, hx, hy);
  if (spec.ball && !spec.ball.under) drawBall(p, spec.ball.x, spec.ball.y);
  setHeadShape('round');
  p.outline(OUTLINE);
  let top = hy - 8;
  if (spec.ball) top = Math.min(top, spec.ball.y - 5);
  spec.arms.forEach((a) => a.pts.forEach(([, y]) => { top = Math.min(top, y - 4); }));
  p.meta = { hy, hx, torsoTop, shortsTop, sockTop: shoeTop - 3, shoeTop, top: Math.max(0, top) };
  return p;
}

const CROPS = {
  bust: (m) => [1, Math.max(0, Math.min(m.hy - 9, m.top)), 34, 34],
  head: (m) => [4, Math.max(0, m.hy - 10), 28, 28],
  face: (m) => [m.hx - 3, Math.max(0, m.hy - 2), 20, 20],
  torso: (m) => [0, Math.max(0, m.torsoTop - 4), 36, 30],
  neck: (m) => [8, Math.max(0, m.torsoTop - 6), 20, 14],
  legs: (m) => [5, Math.min(m.shortsTop + 4, H - 22), 26, H - Math.min(m.shortsTop + 4, H - 22)],
  feet: (m) => [8, m.shoeTop - 9, 20, H - m.shoeTop + 9],
};

export function cropPix(spec, crop, opts = {}) {
  const full = avatarPix(spec, opts);
  if (!CROPS[crop]) return full;
  return full.crop(...CROPS[crop](full.meta));
}

export const bustPix = (spec, opts) => cropPix(spec, 'bust', opts);
export const headPix = (spec, opts) => cropPix(spec, 'head', opts);

export function renderAvatar(target, spec, size = 128, opts = {}) {
  const crop = opts.crop || (size <= 96 ? 'bust' : 'full');
  const pix = cropPix(spec, crop, opts);
  let canvas = target;
  if (!(target instanceof HTMLCanvasElement)) {
    canvas = target.querySelector('canvas.cv-avatar') || document.createElement('canvas');
    canvas.className = 'cv-avatar';
    if (!canvas.parentNode) target.append(canvas);
    canvas.style.width = '100%';
    canvas.style.height = '100%';
    canvas.style.objectFit = 'contain';
    canvas.style.display = 'block';
  } else if (size) {
    canvas.style.height = size + 'px';
    canvas.style.width = Math.round((size * pix.w) / pix.h) + 'px';
  }
  toCanvas(pix, canvas);
  canvas.setAttribute('role', 'img');
  canvas.setAttribute('aria-label', opts.label || 'Player avatar');
  return canvas;
}

function picker(r) {
  return (list, weights) => {
    if (!weights) return list[Math.floor(r() * list.length)];
    let n = r() * weights.reduce((a, b) => a + b, 0);
    return list.find((_, i) => (n -= weights[i] ?? 0) < 0) || list[0];
  };
}

const NATURAL = ['black', 'espresso', 'brown', 'chestnut', 'auburn', 'ginger', 'dirty', 'blond', 'honey', 'platinum', 'jet'];
const NATURAL_W = [8, 6, 5, 2, 1, 1, 1.5, 1.5, 1, 0.4, 2];
const SOFT = ['white', 'black', 'gray', 'navy', 'silver'];
const rare = (r, pick, list, chance, fallback = 'none') => (r() < chance ? pick(list.filter((x) => x !== 'none')) : fallback);

export const RANDOM_GROUPS = {
  skin(r, pick) { return { skin: pick(PARTS.skin) }; },
  face(r, pick) {
    return {
      face_shape: pick(PARTS.face_shape), eyes: pick(PARTS.eyes, [6, 2, 2, 1, 1, 1, 1, 0.5, 1, 0.5, 1, 1]),
      eye_color: pick(PARTS.eye_color, [6, 6, 2, 1, 1, 1, 0.4, 0.6]), brows: pick(PARTS.brows), nose: pick(PARTS.nose),
      ears: pick(PARTS.ears, [6, 2, 1, 1, 1, 0.3]), mouth: pick(PARTS.mouth, [3, 4, 3, 1, 2, 1, 1, 0.5, 1, 0.5, 0.5, 0.5, 0.3]),
      marks: r() < 0.75 ? 'none' : pick(PARTS.marks.slice(1)),
    };
  },
  hair(r, pick) {
    const color = r() < 0.9 ? pick(NATURAL, NATURAL_W) : pick(PARTS.hair_color);
    return {
      hair: pick(PARTS.hair), hair_color: color,
      facial_hair: r() < 0.6 ? 'none' : pick(PARTS.facial_hair.slice(1)),
      facial_hair_color: r() < 0.85 ? 'match' : pick(NATURAL, NATURAL_W),
    };
  },
  gear(r, pick) {
    return {
      headwear: rare(r, pick, PARTS.headwear, 0.25), headwear_color: pick(gear),
      eyewear: rare(r, pick, PARTS.eyewear, 0.08), earrings: rare(r, pick, PARTS.earrings, 0.15), chain: rare(r, pick, PARTS.chain, 0.1),
    };
  },
  pads(r, pick) {
    const side = (chance) => (r() < chance ? pick(['left', 'right', 'both', 'both']) : 'none');
    return {
      undershirt: r() < 0.82 ? 'none' : pick(['tee', 'long']), undershirt_color: pick(SOFT),
      sleeve: side(0.22), sleeve_color: r() < 0.6 ? pick(SOFT) : pick(gear), wristband: side(0.3), wristband_color: pick(gear),
      tape: side(0.12), leg_sleeve: side(0.12), leg_sleeve_color: pick(SOFT), knee_pad: side(0.1), knee_pad_color: pick(SOFT),
    };
  },
  kicks(r, pick) {
    return {
      jersey_color: pick(gear), socks: pick(PARTS.socks, [1, 2, 5, 2, 2, 1]), sock_color: r() < 0.7 ? pick(SOFT) : pick(gear),
      shoe_style: pick(PARTS.shoe_style), shoes: pick(gear), shoe_accent: r() < 0.5 ? 'white' : pick(gear),
    };
  },
};

export function randomAvatar(seed, only) {
  const r = rng(seed);
  const pick = picker(r);
  const out = {};
  for (const [k, fn] of Object.entries(RANDOM_GROUPS)) {
    const part = fn(r, pick);
    if (!only || only === k) Object.assign(out, part);
  }
  if (!only) {
    out.number = Math.floor(r() * 100);
    out.height_in = 68 + Math.floor(r() * 15);
    out.build = pick(['lean', 'athletic', 'strong']);
    out.face = 'smile';
  }
  return out;
}

const CONTEXT_POSES = {
  card: ['stand', 'stand', 'crossed', 'crossed', 'point', 'flex', 'celebrate', 'shoot', 'hips'],
  header: ['stand', 'crossed', 'hips', 'point', 'flex', 'celebrate', 'defense'],
  any: ['stand', 'dribble', 'shoot', 'crossed', 'celebrate', 'defense', 'point', 'hips', 'flex', 'hold'],
};

export function poseFor(seed, context = 'any', chosen) {
  const list = CONTEXT_POSES[context] || CONTEXT_POSES.any;
  if (chosen && chosen !== 'stand' && POSES[chosen] && chosen !== 'sit') return chosen;
  return list[hash(String(seed ?? '') + ':' + context) % list.length];
}
