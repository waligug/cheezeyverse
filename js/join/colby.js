import { Pix, shade } from './pixel.js?v=676662ff72';
import { OUTLINE } from './avatar-parts.js?v=568dd07d2b';

export const CW = 36;
export const CH = 54;

const C = {
  skin: '#f6c9a0', skinDark: '#e2a97c', hair: '#cf6a2c',
  cap: '#ffcf5a', capDark: '#f5a623', capShadow: '#c27a0e', hole: '#e0901a',
  shirt: '#5fd6c4', shirtDark: '#1a9c8c', collar: '#ffffff',
  shorts: '#1b3a6b', sock: '#f4f7fa', shoe: '#f5a623', sole: '#ffffff',
  board: '#b5793a', boardDark: '#8a5a28', paper: '#ffffff', line: '#b9e4fb', ink: '#3a9fd8',
  clip: '#c9d3dc', pencil: '#ffcf5a', tip: '#3d2a1e', eraser: '#e889b5',
  eye: '#1b2230', mouth: '#5b1f24', tongue: '#e889b5', freckle: '#d98c5f',
};

function cap(p, dy) {
  const rows = [[15, 22], [12, 24], [11, 25], [10, 26], [10, 26], [10, 26], [10, 26]];
  rows.forEach(([a, b], r) => p.rect(a, 3 + r + dy, b - a + 1, 1, C.cap));
  p.rect(15, 3 + dy, 4, 1, shade(C.cap, 0.5)); p.rect(12, 5 + dy, 3, 1, shade(C.cap, 0.5));
  p.rect(18, 4 + dy, 1, 6, C.capDark); p.rect(24, 5 + dy, 3, 5, C.capDark); p.rect(17, 2 + dy, 2, 1, C.capDark);
  [[21, 5], [25, 8], [14, 8]].forEach(([x, y]) => p.rect(x, y + dy, 2, 1, C.hole));
  p.art(19, 6 + dy, ['...c', '.ccc', 'cccc'], { c: C.capShadow });
  p.rect(10, 10 + dy, 17, 1, C.capDark);
  p.rect(3, 9 + dy, 13, 1, shade(C.cap, 0.35)); p.rect(2, 10 + dy, 14, 1, C.cap); p.rect(3, 11 + dy, 13, 1, C.capShadow);
  p.rect(11, 11 + dy, 15, 1, C.capShadow);
}

function head(p, dy, f) {
  const rows = [[11, 24], [11, 24], [11, 24], [11, 24], [11, 24], [11, 24], [11, 24], [11, 24], [12, 23], [13, 22], [14, 21]];
  rows.forEach(([a, b], r) => {
    for (let x = a; x <= b; x++) p.set(x, 10 + r + dy, x >= b - 1 ? C.skinDark : C.skin);
  });
  p.rect(11, 11 + dy, 14, 1, C.skinDark);
  p.set(10, 14 + dy, C.skin); p.set(10, 15 + dy, C.skinDark); p.set(25, 14 + dy, C.skinDark); p.set(25, 15 + dy, C.skinDark);
  p.rect(10, 11 + dy, 2, 2, C.hair); p.rect(24, 11 + dy, 2, 2, C.hair); p.set(10, 13 + dy, C.hair); p.set(25, 13 + dy, C.hair);
  const ey = 13 + dy + (f.look === 'down' ? 1 : 0);
  if (f.blink) {
    p.rect(13, 14 + dy, 3, 1, C.eye); p.rect(20, 14 + dy, 3, 1, C.eye);
  } else {
    p.rect(13, ey, 3, 2, C.eye); p.rect(20, ey, 3, 2, C.eye);
    p.set(13, ey, '#ffffff'); p.set(20, ey, '#ffffff');
  }
  const by = f.excited ? 11 : 12;
  p.rect(13, by + dy, 3, 1, shade(C.hair, -0.2)); p.rect(20, by + dy, 3, 1, shade(C.hair, -0.2));
  [[12, 16], [14, 17], [22, 17], [24, 16]].forEach(([x, y]) => p.set(x, y + dy, C.freckle));
  p.rect(17, 16 + dy, 2, 1, C.skinDark);
  if (f.mouth === 'o') {
    p.rect(16, 17 + dy, 4, 3, C.mouth); p.rect(17, 19 + dy, 2, 1, C.tongue);
  } else if (f.mouth === 'open') {
    p.rect(15, 17 + dy, 6, 1, C.mouth); p.rect(16, 18 + dy, 4, 1, C.mouth); p.rect(17, 18 + dy, 2, 1, C.tongue); p.set(16, 17 + dy, '#ffffff');
  } else {
    p.set(14, 17 + dy, C.mouth); p.set(21, 17 + dy, C.mouth); p.rect(15, 18 + dy, 6, 1, C.mouth);
  }
}

function body(p, dy, f) {
  p.rect(15, 21 + dy, 6, 2, C.skinDark);
  p.rect(11, 22 + dy, 14, 13, C.shirt);
  p.rect(23, 23 + dy, 2, 12, C.shirtDark);
  p.rect(14, 22 + dy, 3, 2, C.collar); p.rect(19, 22 + dy, 3, 2, C.collar); p.rect(17, 22 + dy, 2, 2, C.skinDark);
  p.rect(12, 35 + dy, 12, 4, C.shorts);
  p.rect(17, 37 + dy, 2, 2, shade(C.shorts, -0.3));
  const legTop = 39 + dy;
  [13, 19].forEach((x) => {
    p.rect(x, legTop, 4, 4, C.skin);
    p.rect(x, legTop + 4, 4, 2, C.sock);
    p.rect(x - (x < 18 ? 1 : 0), legTop + 6, 5, 2, C.shoe);
    p.rect(x - (x < 18 ? 1 : 0), legTop + 8, 5, 1, C.sole);
  });
  arms(p, dy, f);
}

function arms(p, dy, f) {
  if (f.arms === 'up') {
    p.rect(8, 22 + dy, 3, 3, C.shirt); p.rect(25, 22 + dy, 3, 3, C.shirt);
    for (let i = 0; i < 6; i++) { p.rect(7 - Math.floor(i / 2), 21 + dy - i, 3, 1, C.skin); p.rect(26 + Math.floor(i / 2), 21 + dy - i, 3, 1, C.skin); }
    p.rect(3, 13 + dy, 4, 3, C.skin); p.rect(29, 13 + dy, 4, 3, C.skin);
    return;
  }
  p.rect(8, 22 + dy, 3, 5, C.shirt); p.rect(25, 22 + dy, 3, 5, C.shirt);
  p.rect(8, 27 + dy, 3, 4, C.skin); p.rect(25, 27 + dy, 3, 4, C.skin);
  p.rect(10, 30 + dy, 2, 2, C.skin);
  if (f.pencil === undefined) p.rect(24, 30 + dy, 2, 2, C.skin);
}

function clipboard(p, dy, f) {
  const x = 12;
  const y = 24 + dy;
  p.rect(x, y, 12, 15, C.board);
  if (f.flip) {
    p.rect(x + 1, y + 2, 10, 12, C.paper);
    p.art(x + 2, y + 3, ['...yy...', '...yy...', 'yyyyyyyy', '.yyyyyy.', '..yyyy..', '.yy..yy.', 'yy....yy'], { y: C.capDark });
  } else {
    p.rect(x + 1, y + 2, 10, 12, C.paper);
    for (let r = y + 4; r < y + 13; r += 2) p.rect(x + 2, r, 8, 1, C.line);
    const marks = f.marks || 0;
    for (let i = 0; i < marks; i++) p.rect(x + 2, y + 4 + i * 2, 2 + ((i * 3) % 6), 1, C.ink);
  }
  p.rect(x + 4, y - 1, 4, 3, C.clip); p.rect(x + 5, y - 1, 2, 1, shade(C.clip, 0.4));
  if (f.pencil !== undefined) {
    const px = x + 3 + f.pencil * 4;
    const py = y + 6 + (f.pencil % 2);
    p.rect(px + 1, py - 6, 2, 6, C.pencil); p.rect(px + 1, py - 7, 2, 1, C.eraser);
    p.set(px, py, C.tip); p.set(px + 1, py, C.tip);
    p.rect(px + 2, py - 2, 3, 3, C.skin);
    p.rect(25, 24 + dy, 3, 4, C.shirt); p.rect(24, 27 + dy, 3, 2, C.skin);
  }
}

export function colbyPix(frame = {}) {
  const f = { mouth: 'smile', ...frame };
  const dy = f.bounce ? -3 : 0;
  const p = new Pix(CW, CH);
  body(p, dy + 3, f);
  head(p, dy + 3, f);
  cap(p, dy + 3);
  clipboard(p, dy + 3, f);
  p.outline(OUTLINE);
  return p;
}

export const FRAMES = {
  idle: { mouth: 'smile' },
  blink: { mouth: 'smile', blink: true },
  talkA: { mouth: 'open' },
  talkB: { mouth: 'smile' },
  scribbleA: { mouth: 'smile', look: 'down', pencil: 0 },
  scribbleB: { mouth: 'smile', look: 'down', pencil: 1 },
  excitedA: { mouth: 'o', excited: true, bounce: true, arms: 'up' },
  excitedB: { mouth: 'open', excited: true, arms: 'up' },
  flip: { mouth: 'open', excited: true, flip: true, arms: 'up' },
};
