import { complexion, ramp } from './avatar-palette.js?v=0b2b25e484';

export const POSE_LIST = ['stand', 'dribble', 'shoot', 'crossed', 'celebrate', 'defense', 'point', 'hips', 'flex', 'hold', 'sit'];
export const POSE_FRAMES = { dribble: 4, celebrate: 2, defense: 2, flex: 2, point: 1, shoot: 1 };

export const LEGS = {
  stand: { gap: 1, len: 3, shorts: 8, splay: 0 },
  sit: { gap: 2, len: 2, shorts: 6, splay: 0 },
  wide: { gap: 3, len: 1, shorts: 8, splay: 1 },
  stride: { gap: 2, len: 2, shorts: 8, splay: 0 },
  jump: { gap: 1, len: 3, shorts: 8, splay: 0, lift: 3 },
};

const down = (sx, sy, A) => {
  const dir = sx < 18 ? -1 : 1;
  return [[sx, sy], [sx + dir, sy + 5], [sx, sy + A]];
};

export const POSES = {
  stand: (c) => ({ legs: 'stand', arms: [{ side: 'L', pts: down(c.sxL, c.sy, c.A) }, { side: 'R', pts: down(c.sxR, c.sy, c.A) }] }),
  sit: (c) => ({ legs: 'sit', arms: [{ side: 'L', pts: down(c.sxL, c.sy, c.A) }, { side: 'R', pts: down(c.sxR, c.sy, c.A) }] }),
  hips: (c) => ({
    legs: 'stand',
    arms: [
      { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 2, c.sy + 5], [c.sxL + 2, c.waist]], front: 1 },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 2, c.sy + 5], [c.sxR - 2, c.waist]], front: 1 },
    ],
  }),
  crossed: (c) => ({
    legs: 'stand',
    arms: [
      { side: 'L', pts: [[c.sxL, c.sy], [c.sxL, c.sy + 11], [c.x1, c.sy + 9]], front: 1 },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR, c.sy + 12], [c.x0 - 1, c.sy + 9]], front: 1 },
    ],
  }),
  celebrate: (c) => {
    const f = c.frame % 2;
    return {
      legs: f ? 'jump' : 'stand',
      arms: [
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 2, c.sy - 5], [c.sxL - 3 + f, c.sy - 12 + f]] },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 2, c.sy - 5], [c.sxR + 3 - f, c.sy - 12 + f]] },
      ],
    };
  },
  point: (c) => ({
    legs: 'stand',
    arms: [
      { side: 'L', pts: down(c.sxL, c.sy, c.A) },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 1, c.sy - 6], [c.sxR + 1, c.sy - 12]], finger: true },
    ],
  }),
  flex: (c) => {
    const f = c.frame % 2;
    return {
      legs: 'stand',
      arms: [
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 4, c.sy + 1 - f], [c.sxL - 4, c.sy - 6 - f]], bicep: true },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 4, c.sy + 1 - f], [c.sxR + 4, c.sy - 6 - f]], bicep: true },
      ],
    };
  },
  shoot: (c) => {
    const bx = c.hx + 7;
    const by = Math.max(5, c.hy - 5);
    return {
      legs: 'jump',
      ball: { x: bx, y: by },
      arms: [
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 1, c.sy - 7], [bx - 4 - c.aw + 1, by - 1]], front: 1 },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 1, c.sy - 7], [bx, by + 3]], front: 1 },
      ],
    };
  },
  dribble: (c) => {
    const f = c.frame % 4;
    const hand = [c.sxR + 2, c.sy + c.A - 4 + [0, 2, 1, -1][f]];
    const floor = c.floor - 2;
    const top = c.sy + c.A + c.aw;
    const t = [0, 0.43, 1, 0.43][f];
    return {
      legs: 'stride',
      ball: { x: Math.min(30, hand[0] + Math.floor(c.aw / 2)), y: Math.round(top + (floor - top) * t), front: true },
      arms: [
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 2, c.sy + 5], [c.sxL - 4, c.sy + 7]] },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 2, c.sy + 6], hand] },
      ],
    };
  },
  defense: (c) => {
    const f = c.frame % 2;
    return {
      legs: 'wide',
      arms: [
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 3, c.sy + 3], [c.sxL - 4, c.sy + 7 - f * 2]] },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 3, c.sy + 3], [c.sxR + 4, c.sy + 5 + f * 2]] },
      ],
    };
  },
  hold: (c) => ({
    legs: 'stand',
    ball: { x: c.sxR + 3, y: c.waist + 1, under: true },
    arms: [
      { side: 'L', pts: down(c.sxL, c.sy, c.A) },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR - 1, c.waist + 3], [c.sxR + 3, c.waist + 4]], front: 1 },
    ],
  }),
};

const BALL = [
  '..hhkoo..', '.hwhkook.', 'hhhkookoo', 'khokokooo',
  'okkkkkkoo', 'ookkoookd', 'kkookddkk', '.oddkddd.', '..ddkdd..',
];
const LEATHER = { h: '#ffab47', w: '#ffe499', k: '#522035', o: '#f46c1b', d: '#b83316' };

export function drawBall(p, cx, cy) {
  p.art(cx - 4, cy - 4, BALL, LEATHER);
}

export function armLength(pts) {
  let n = 1;
  for (let i = 1; i < pts.length; i++) n += Math.max(Math.abs(pts[i][0] - pts[i - 1][0]), Math.abs(pts[i][1] - pts[i - 1][1]));
  return n;
}

export function walkArm(pts, fn) {
  let t = 0;
  for (let i = 1; i < pts.length; i++) {
    const [ax, ay] = pts[i - 1];
    const [bx, by] = pts[i];
    const steps = Math.max(Math.abs(bx - ax), Math.abs(by - ay));
    const vertical = Math.abs(by - ay) >= Math.abs(bx - ax);
    for (let s = i === 1 ? 0 : 1; s <= steps; s++) {
      const k = steps ? s / steps : 0;
      fn(Math.round(ax + (bx - ax) * k), Math.round(ay + (by - ay) * k), t++, i - 1, vertical);
    }
  }
  return t;
}

export function drawArm(p, arm, layer, look) {
  const { aw, colorAt } = look;
  const L = armLength(arm.pts);
  const front = arm.front ?? Infinity;
  const inLayer = (seg) => (layer === 'front' ? seg >= front : seg < front);
  const skin = complexion(look.skin);
  walkArm(arm.pts, (x, y, t, seg, vertical) => {
    if (!inLayer(seg)) return;
    const col = colorAt(t, L, arm.side);
    const r = col === look.skin ? skin : ramp(col);
    p.rect(x, y, aw, aw, r.base);
    if (vertical) {
      p.rect(x, y, 1, aw, arm.side === 'L' ? r.light : r.dark);
      p.rect(x + aw - 1, y, 1, aw, r.deep);
    } else {
      p.rect(x, y, aw, 1, r.light);
      p.rect(x, y + aw - 1, aw, 1, r.deep);
    }
    if (t === 0 && arm.pts[1][1] > y) {
      p.rect(x + 1, y, aw - 2, 1, r.shine);
      p.clear(x + (arm.side === 'L' ? 0 : aw - 1), y);
    }
    if (t === 3 && vertical && arm.pts[1][1] > y) {
      p.set(x + 1, y, r.light);
      p.set(x + aw - 2, y + 2, r.dark);
    }
  });
  if (layer === (Number.isFinite(front) ? 'front' : 'back')) {
    const [hx, hy] = arm.pts[arm.pts.length - 1];
    const left = arm.side === 'L';
    const thumb = left ? hx + aw : hx - 1;
    p.rect(hx, hy + aw - 1, aw, 1, skin.deep);
    p.rect(hx + 1, hy, aw - 1, 1, skin.base);
    p.set(hx, hy + 1, skin.shine);
    p.set(thumb, hy + 1, skin.deep);
    p.set(thumb, hy, skin.light);
    p.set(hx + aw - 1, hy + 1, skin.dark);
    if (look.tape?.(arm.side)) p.rect(hx + 1, hy + 1, aw - 1, 1, '#f4f7fa');
    if (arm.finger) {
      p.rect(hx + 1, hy - 3, 1, 3, skin.base);
      p.set(hx + 1, hy - 3, skin.shine);
    }
    if (arm.bicep) {
      const [ex, ey] = arm.pts[1];
      const bump = arm.side === 'L' ? ex + aw : ex - 1;
      p.set(bump, ey + 1, colorAt(Math.floor(L / 3), L, arm.side));
    }
  }
}
