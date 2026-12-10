import { shade } from './pixel.js?v=676662ff72';

export const POSE_LIST = ['stand', 'dribble', 'shoot', 'crossed', 'celebrate', 'defense', 'point', 'hips', 'flex', 'hold', 'sit'];
export const POSE_FRAMES = { dribble: 4, celebrate: 2, defense: 2, flex: 2, point: 1, shoot: 1 };

export const LEGS = {
  stand: { gap: 1, len: 3, shorts: 8, splay: 0 },
  sit: { gap: 2, len: 2, shorts: 6, splay: 0 },
  wide: { gap: 3, len: 1, shorts: 8, splay: 1 },
  stride: { gap: 2, len: 2, shorts: 8, splay: 0 },
  jump: { gap: 1, len: 3, shorts: 8, splay: 0, lift: 3 },
};

const down = (sx, sy, A) => [[sx, sy], [sx, sy + A]];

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
      { side: 'L', pts: [[c.sxL, c.sy], [c.sxL, c.sy + 6], [c.x1 - c.aw, c.sy + 6]], front: 1 },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR, c.sy + 8], [c.x0, c.sy + 8]], front: 1 },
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
    const by = c.hy - 7;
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
    const hand = [c.sxR + 3, c.sy + c.A - 3];
    const floor = c.floor - 4;
    const top = hand[1] + c.aw + 3;
    const t = [0, 0.45, 1, 0.45][c.frame % 4];
    return {
      legs: 'stride',
      ball: { x: hand[0] + Math.floor(c.aw / 2), y: Math.round(top + (floor - top) * t), front: true },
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
        { side: 'L', pts: [[c.sxL, c.sy], [c.sxL - 3, c.sy + 3], [c.sxL - 5, c.sy + 7 - f * 2]] },
        { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 3, c.sy + 3], [c.sxR + 5, c.sy + 5 + f * 2]] },
      ],
    };
  },
  hold: (c) => ({
    legs: 'stand',
    ball: { x: c.sxR + 2, y: c.waist + 2, under: true },
    arms: [
      { side: 'L', pts: down(c.sxL, c.sy, c.A) },
      { side: 'R', pts: [[c.sxR, c.sy], [c.sxR + 1, c.sy + 5], [c.sxR - 1, c.waist + 2]], front: 1 },
    ],
  }),
};

export function drawBall(p, cx, cy) {
  const ball = '#e8742a';
  const dark = '#a84a14';
  for (let y = -3; y <= 3; y++) {
    for (let x = -3; x <= 3; x++) {
      const d = x * x + y * y;
      if (d > 11) continue;
      let col = ball;
      if (x === 0 || y === 0) col = dark;
      else if (x < 0 && y < 0 && d < 6) col = shade(ball, 0.3);
      p.set(cx + x, cy + y, col);
    }
  }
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
  const outer = arm.side === 'L' ? 0 : aw - 1;
  for (const pass of [0, 1]) {
    walkArm(arm.pts, (x, y, t, seg, vertical) => {
      if (!inLayer(seg)) return;
      const col = colorAt(t, L, arm.side);
      if (!pass) { p.rect(x, y, aw, aw, shade(col, -0.18)); return; }
      if (vertical) p.rect(x + (outer ? 0 : 1), y, aw - 1, aw, col);
      else p.rect(x, y, aw, aw - 1, col);
    });
  }
  if (layer === (Number.isFinite(front) ? 'front' : 'back')) {
    const [hx, hy] = arm.pts[arm.pts.length - 1];
    if (look.tape?.(arm.side)) { p.set(hx + 1, hy + aw - 1, '#f4f7fa'); p.set(hx + aw - 2, hy + aw - 1, '#dfe5ea'); }
    if (arm.finger) { p.rect(hx + 1, hy - 3, 1, 3, look.skin); p.set(hx + 2, hy - 3, shade(look.skin, -0.16)); }
    if (arm.bicep) {
      const [ex, ey] = arm.pts[1];
      const bump = arm.side === 'L' ? ex + aw : ex - 1;
      p.set(bump, ey + 1, colorAt(Math.floor(L / 3), L, arm.side));
    }
  }
}
