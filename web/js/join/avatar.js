import { Pix, shade, toCanvas, rng, drawNumber } from './pixel.js';
import { SKIN, HAIR_COLOR, GEAR_COLOR, OUTLINE, HAIR, FACES, BEARD, drawHead, drawHeadwear, faceKit } from './avatar-parts.js';

export const W = 36;
export const H = 62;
export const PARTS = {
  skin: Object.keys(SKIN),
  face: Object.keys(FACES),
  hair: Object.keys(HAIR),
  hair_color: Object.keys(HAIR_COLOR),
  facial_hair: Object.keys(BEARD),
  headwear: ['none', 'band-white', 'band-black', 'band-red', 'band-sky', 'band-cheddar', 'goggles'],
  sleeve: ['none', 'left', 'right'],
  sleeve_color: ['white', 'black', 'cheddar', 'sky', 'red', 'navy'],
  shoes: ['white', 'black', 'red', 'sky', 'cheddar', 'green', 'purple', 'pink'],
  jersey_color: ['cheddar', 'sky', 'navy', 'red', 'green', 'purple', 'white', 'black'],
};
export const COLORS = { skin: SKIN, hair_color: HAIR_COLOR, gear: GEAR_COLOR };

const BUILDS = {
  lean: { jw: 12, aw: 3, lw: 4 },
  athletic: { jw: 14, aw: 3, lw: 4 },
  strong: { jw: 16, aw: 4, lw: 5 },
};

export const DEFAULT_AVATAR = {
  skin: 's4', face: 'smile', hair: 'fade', hair_color: 'black', facial_hair: 'none', headwear: 'none',
  sleeve: 'none', sleeve_color: 'white', shoes: 'white', jersey_color: 'sky', number: 7, height_in: 74, build: 'athletic',
};

function stretch(heightIn) {
  const t = Math.min(1, Math.max(0, ((heightIn || 74) - 64) / 22));
  const total = Math.round(t * 10);
  const torso = Math.floor(total / 3);
  return { torso, leg: total - torso };
}

function trimFor(jersey) {
  return jersey === 'white' ? GEAR_COLOR.navy : jersey === 'cheddar' ? GEAR_COLOR.white : jersey === 'black' ? GEAR_COLOR.cheddar : GEAR_COLOR.white;
}

export function avatarPix(raw, { pose = 'stand', blink = false } = {}) {
  const s = { ...DEFAULT_AVATAR, ...(raw || {}) };
  const b = BUILDS[s.build] || BUILDS.athletic;
  const skin = SKIN[s.skin] || SKIN.s4;
  const skinDark = shade(skin, -0.16);
  const hairCol = HAIR_COLOR[s.hair_color] || HAIR_COLOR.black;
  const jersey = GEAR_COLOR[s.jersey_color] || GEAR_COLOR.sky;
  const jerseyDark = shade(jersey, -0.2);
  const trim = trimFor(s.jersey_color);
  const shoe = GEAR_COLOR[s.shoes] || GEAR_COLOR.white;
  const { torso: tx, leg: lx } = stretch(s.height_in);
  const sit = pose === 'sit';
  const p = new Pix(W, H);

  const shoeTop = H - 4;
  const sockTop = shoeTop - 3;
  const legLen = (sit ? 2 : 3) + lx;
  const shortsH = sit ? 6 : 8;
  const legTop = sockTop - legLen;
  const shortsTop = legTop - shortsH + 2;
  const torsoH = 11 + tx;
  const torsoTop = shortsTop - torsoH + 1;
  const hy = torsoTop - 14;
  const hx = 11;
  const x0 = 18 - b.jw / 2;
  const x1 = x0 + b.jw - 1;
  const gap = sit ? 2 : 1;

  if (HAIR[s.hair]?.back) HAIR[s.hair].back(p, hx, hy, hairCol, skin);

  const legX = [18 - gap - b.lw, 18 + gap];
  legX.forEach((lx0, n) => {
    p.rect(lx0, legTop, b.lw, legLen, skin);
    p.rect(n ? lx0 + b.lw - 1 : lx0 + b.lw - 1, legTop, 1, legLen, skinDark);
    p.rect(lx0, sockTop, b.lw, 3, '#f4f7fa');
    p.rect(lx0, sockTop, b.lw, 1, jersey);
    const sx = n ? lx0 : lx0 - 1;
    p.rect(sx, shoeTop, b.lw + 1, 1, shoe);
    p.rect(n ? sx : sx - 1, shoeTop + 1, b.lw + 2, 2, shoe);
    p.rect(n ? sx : sx - 1, shoeTop + 2, b.lw + 2, 1, '#f4f7fa');
    p.set(n ? sx + b.lw : sx, shoeTop + 1, shade(shoe, s.shoes === 'white' ? -0.35 : 0.45));
  });

  const sw = b.jw + 2;
  const sx0 = 18 - sw / 2;
  p.rect(sx0, shortsTop, sw, shortsH, jersey);
  p.rect(sx0, shortsTop, sw, 1, jerseyDark);
  p.rect(sx0, shortsTop + 1, 1, shortsH - 1, trim);
  p.rect(sx0 + sw - 1, shortsTop + 1, 1, shortsH - 1, trim);
  p.rect(18 + Math.floor(sw / 2) - 3, shortsTop + 1, 2, shortsH - 1, jerseyDark);
  if (!sit) for (let y = shortsTop + shortsH - 2; y < shortsTop + shortsH; y++) p.set(17, y, null), p.set(18, y, null);

  const armLen = torsoH + 4;
  const sides = [[x0 - b.aw - 1, 'left'], [x1 + 2, 'right']];
  sides.forEach(([ax, side]) => {
    const inner = side === 'left' ? x0 - 1 : x1 + 1;
    p.rect(inner, torsoTop, 1, 3, skin);
    p.rect(ax, torsoTop, b.aw, armLen, skin);
    p.rect(side === 'left' ? ax : ax + b.aw - 1, torsoTop + 2, 1, armLen - 2, skinDark);
    p.rect(ax, torsoTop + armLen - 2, b.aw, 2, skinDark);
    if (s.sleeve === side) {
      const sc = GEAR_COLOR[s.sleeve_color] || GEAR_COLOR.white;
      p.rect(ax, torsoTop + 2, b.aw, armLen - 5, sc);
      p.rect(ax, torsoTop + 2, b.aw, 1, shade(sc, -0.2));
      p.rect(side === 'left' ? ax : ax + b.aw - 1, torsoTop + 3, 1, armLen - 6, shade(sc, sc === GEAR_COLOR.white ? -0.12 : 0.2));
    }
  });

  p.rect(x0, torsoTop, b.jw, torsoH, jersey);
  p.rect(x1 - 1, torsoTop + 2, 2, torsoH - 2, jerseyDark);
  p.rect(x0, torsoTop + 2, 1, torsoH - 2, shade(jersey, 0.2));
  p.rect(x0 + 4, torsoTop, b.jw - 8, 2, skin);
  p.rect(x0 + 5, torsoTop + 2, b.jw - 10, 1, skin);
  p.rect(x0 + 3, torsoTop, 1, 2, trim); p.rect(x1 - 3, torsoTop, 1, 2, trim);
  p.rect(x0 + 4, torsoTop + 2, 1, 1, trim); p.rect(x1 - 4, torsoTop + 2, 1, 1, trim);
  p.rect(x0 + 5, torsoTop + 3, b.jw - 10, 1, trim);
  p.rect(x0, torsoTop, 1, 2, null); p.rect(x1, torsoTop, 1, 2, null);
  p.rect(x0 + 1, torsoTop, 2, 1, jersey); p.rect(x1 - 2, torsoTop, 2, 1, jersey);
  p.rect(x0, torsoTop + 2, 1, 1, trim); p.rect(x1, torsoTop + 2, 1, 1, trim);
  p.rect(x0, torsoH + torsoTop - 1, b.jw, 1, jerseyDark);
  drawNumber(p, Math.max(0, Math.min(99, s.number | 0)), 18, torsoTop + 5 + Math.floor(tx / 2), trim);

  p.rect(15, hy + 13, 6, 2, skinDark);
  drawHead(p, hx, hy, skin);
  const kit = faceKit(skin, hairCol);
  (FACES[s.face] || FACES.chill)(p, hx, hy, kit);
  if (blink) { p.rect(hx + 3, hy + 6, 2, 2, skin); p.rect(hx + 9, hy + 6, 2, 2, shade(skin, -0.14)); p.rect(hx + 3, hy + 7, 2, 1, kit.eye); p.rect(hx + 9, hy + 7, 2, 1, kit.eye); }
  p.set(hx + 6, hy + 8, shade(skin, -0.22)); p.set(hx + 7, hy + 8, shade(skin, -0.22));
  (BEARD[s.facial_hair] || BEARD.none)(p, hx, hy, hairCol, skin);
  HAIR[s.hair]?.front?.(p, hx, hy, hairCol, skin);
  drawHeadwear(p, hx, hy, s.headwear);
  p.outline(OUTLINE);
  p.meta = { hy, torsoTop, shortsTop, sockTop };
  return p;
}

export function bustPix(spec) {
  const full = avatarPix(spec);
  const top = Math.max(0, full.meta.hy - 8);
  return full.crop(1, top, 34, 34);
}

export function headPix(spec) {
  const full = avatarPix(spec);
  return full.crop(5, Math.max(0, full.meta.hy - 7), 26, 26);
}

export function renderAvatar(target, spec, size = 128, opts = {}) {
  const crop = opts.crop || (size <= 96 ? 'bust' : 'full');
  const pix = crop === 'bust' ? bustPix(spec) : crop === 'head' ? headPix(spec) : avatarPix(spec, opts);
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

export function randomAvatar(seed) {
  const r = rng(seed);
  const pick = (list, weights) => {
    if (!weights) return list[Math.floor(r() * list.length)];
    let n = r() * weights.reduce((a, b) => a + b, 0);
    return list.find((_, i) => (n -= weights[i]) < 0) || list[0];
  };
  const hair = pick(PARTS.hair);
  const natural = ['black', 'espresso', 'brown', 'auburn', 'ginger', 'blond', 'platinum'];
  return {
    skin: pick(PARTS.skin),
    face: pick(PARTS.face),
    hair,
    hair_color: r() < 0.9 ? pick(natural, [5, 4, 3, 1, 1, 1, 0.5]) : pick(PARTS.hair_color),
    facial_hair: pick(PARTS.facial_hair, [10, 2, 1, 1, 1, 0.5, 0.5]),
    headwear: r() < 0.8 ? 'none' : pick(PARTS.headwear.slice(1)),
    sleeve: pick(PARTS.sleeve, [6, 1, 1]),
    sleeve_color: pick(PARTS.sleeve_color),
    shoes: pick(PARTS.shoes),
    jersey_color: pick(PARTS.jersey_color),
    number: Math.floor(r() * 100),
    height_in: 68 + Math.floor(r() * 15),
    build: pick(['lean', 'athletic', 'strong']),
  };
}
