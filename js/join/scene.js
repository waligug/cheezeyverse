import { Pix, shade, toCanvas } from './pixel.js?v=0d6f0f46e0';
import { avatarPix } from './avatar.js?v=7c815eeba1';
import { OUTLINE } from './avatar-parts.js?v=ee26a4f724';
import { colbyPix, FRAMES } from './colby.js?v=4f8b1ee6ad';

export const SW = 128;
export const SH = 84;
const FLOOR = 56;
const PLAYER_X = 2;
const COLBY_X = 89;
const COLBY_SEAT = 67;

const T = {
  wall: '#dff3ff', wall2: '#cfeafb', wains: '#b9e4fb', trimW: '#ffffff', sky: '#7cc8f0', skyLight: '#b9e4fb',
  floor: '#ffe6a6', seam: '#f5c86a', floorLight: '#fff4d6', line: '#3a9fd8',
  wood: '#c27a0e', woodLight: '#e0a04a', woodDark: '#9c6210', panel: '#b06e14',
  cheese: '#ffcf5a', hole: '#f5a623', chair: '#1b6fa8', chairLight: '#3a9fd8', metal: '#9aa8b4',
  ball: '#e8742a', ballDark: '#a84a14', paper: '#ffffff',
};

function obj(w, h, draw) {
  const p = new Pix(w + 2, h + 2);
  draw(p);
  return p.outline(OUTLINE);
}

function background() {
  const p = new Pix(SW, SH);
  p.rect(0, 0, SW, FLOOR, T.wall);
  for (let x = 4; x < SW; x += 10) p.rect(x, 0, 1, 44, T.wall2);
  p.rect(0, 44, SW, FLOOR - 44, T.wains);
  p.rect(0, 44, SW, 1, T.trimW);
  for (let x = 6; x < SW; x += 12) p.rect(x, 46, 8, 8, shade(T.wains, 0.25));
  p.rect(0, FLOOR, SW, SH - FLOOR, T.floor);
  for (let y = FLOOR + 4; y < SH; y += 5) p.rect(0, y, SW, 1, T.seam);
  for (let y = FLOOR; y < SH; y += 5) for (let x = (y * 7) % 23; x < SW; x += 23) p.rect(x, y, 1, 4, T.seam);
  p.rect(0, FLOOR, SW, 1, T.woodDark);
  p.rect(0, FLOOR + 1, SW, 1, T.floorLight);
  p.rect(0, 80, SW, 2, T.line);

  p.blit(obj(28, 16, (o) => {
    o.rect(1, 1, 28, 16, T.trimW);
    o.rect(3, 3, 24, 12, T.sky);
    o.rect(3, 3, 24, 5, T.skyLight);
    o.rect(5, 11, 7, 2, T.trimW); o.rect(7, 10, 4, 1, T.trimW);
    o.rect(17, 5, 6, 2, T.trimW); o.rect(18, 4, 3, 1, T.trimW);
    o.rect(14, 3, 2, 12, T.trimW); o.rect(3, 9, 24, 1, T.trimW);
  }), 92, 1);

  p.blit(obj(26, 12, (o) => {
    o.rect(1, 1, 2, 22, T.metal);
    for (let r = 0; r < 11; r++) o.rect(3, 1 + r, Math.max(1, 22 - Math.abs(5 - r) * 4), 1, r < 3 ? T.cheese : T.hole);
    o.art(6, 4, ['.##.#.#', '#...#.#', '#...#.#', '.##..#.'], { '#': T.trimW });
  }), 10, 8);

  p.blit(obj(30, 18, (o) => {
    o.rect(1, 15, 30, 2, T.wood); o.rect(1, 15, 30, 1, T.woodLight);
    o.rect(4, 3, 7, 5, T.cheese); o.rect(3, 4, 1, 3, T.cheese); o.rect(11, 4, 1, 3, T.cheese);
    o.rect(6, 8, 3, 4, T.hole); o.rect(4, 12, 7, 3, T.wood); o.rect(5, 4, 2, 2, T.trimW);
    o.rect(19, 9, 6, 6, T.ball); o.rect(21, 9, 1, 6, T.ballDark); o.rect(19, 11, 6, 1, T.ballDark);
  }), 52, 8);
  return p;
}

function desk() {
  return obj(42, 30, (o) => {
    o.rect(1, 1, 42, 4, T.woodLight);
    o.rect(1, 4, 42, 1, T.wood);
    o.rect(3, 5, 38, 25, T.wood);
    o.rect(6, 8, 32, 18, T.panel);
    o.rect(6, 8, 32, 1, T.woodDark);
    const wedge = ['......cc', '....cccc', '..cccccc', 'cccccccc', 'cccccccc', 'cccccccc'];
    o.art(18, 13, wedge, { c: T.cheese });
    o.set(21, 16, T.hole); o.set(24, 17, T.hole); o.set(20, 18, T.hole);
    o.rect(3, 29, 4, 1, T.woodDark); o.rect(37, 29, 4, 1, T.woodDark);
  });
}

function deskItems() {
  return obj(38, 10, (o) => {
    for (let y = 0; y < 8; y++) for (let x = 0; x < 8; x++) {
      const d = (x - 3.5) ** 2 + (y - 3.5) ** 2;
      if (d <= 14) o.set(2 + x, 2 + y, x === 4 || y === 4 ? T.ballDark : d < 5 && x < 4 && y < 4 ? shade(T.ball, 0.3) : T.ball);
    }
    o.rect(17, 4, 5, 6, T.chairLight); o.rect(17, 4, 5, 1, shade(T.chairLight, 0.4));
    o.rect(18, 1, 1, 3, T.cheese); o.rect(20, 0, 1, 4, '#d6453d');
    o.rect(26, 7, 11, 3, T.paper); o.rect(27, 6, 10, 1, T.paper); o.rect(28, 8, 6, 1, T.skyLight);
  });
}

function playerChair(meta, oy) {
  const top = oy + meta.torsoTop - 2;
  const seat = oy + meta.shortsTop + 4;
  return {
    back: obj(26, seat - top, (o) => {
      o.rect(1, 1, 26, seat - top, T.chair);
      o.rect(2, 2, 24, 2, T.chairLight);
      o.rect(2, 2, 2, seat - top - 2, shade(T.chair, 0.15));
    }),
    backAt: [PLAYER_X + 5, top],
    seat: obj(30, SH - seat - 4, (o) => {
      o.rect(1, 1, 30, 3, T.chairLight); o.rect(1, 1, 30, 1, shade(T.chairLight, 0.4));
      o.rect(3, 4, 2, SH - seat - 8, T.metal); o.rect(27, 4, 2, SH - seat - 8, T.metal);
    }),
    seatAt: [PLAYER_X + 2, seat],
  };
}

function colbyChair() {
  return obj(26, SH - COLBY_SEAT - 4, (o) => {
    o.rect(1, 1, 26, 3, T.chairLight); o.rect(1, 1, 26, 1, shade(T.chairLight, 0.4));
    o.rect(3, 4, 2, SH - COLBY_SEAT - 8, T.metal); o.rect(23, 4, 2, SH - COLBY_SEAT - 8, T.metal);
  });
}

function sparkle(p, x, y, col) {
  p.set(x, y - 1, col); p.set(x, y + 1, col); p.set(x - 1, y, col); p.set(x + 1, y, col); p.set(x, y, '#ffffff');
}

export function createScene(canvas, spec) {
  const bg = background();
  const deskPix = desk();
  const items = deskItems();
  const cchair = colbyChair();
  let player;
  let playerBlink;
  let chair;
  let mood = 'idle';
  let talking = false;
  let tick = 2; // the first frame has open eyes: blinks fall on tick % 47 < 2 and tick % 34 < 2
  let marks = 2;

  function setPlayer(next) {
    player = avatarPix(next, { pose: 'sit' });
    playerBlink = avatarPix(next, { pose: 'sit', blink: true });
    chair = playerChair(player.meta, SH - 4 - player.h);
  }

  function colbyFrame() {
    const alt = Math.floor(tick / 2) % 2;
    if (mood === 'flip') return FRAMES.flip;
    if (mood === 'excited') return alt ? FRAMES.excitedA : FRAMES.excitedB;
    if (mood === 'scribble') return { ...(alt ? FRAMES.scribbleA : FRAMES.scribbleB), marks };
    if (talking) return { ...(alt ? FRAMES.talkA : FRAMES.talkB), marks };
    return { ...(tick % 34 < 2 ? FRAMES.blink : FRAMES.idle), marks };
  }

  function draw() {
    const p = new Pix(SW, SH);
    p.blit(bg, 0, 0);
    const oy = SH - 4 - player.h;
    p.blit(chair.back, ...chair.backAt);
    p.blit(chair.seat, ...chair.seatAt);
    p.blit(tick % 47 < 2 ? playerBlink : player, PLAYER_X, oy);
    p.blit(deskPix, 44, 49);
    p.blit(items, 46, 41);
    p.blit(cchair, COLBY_X + 4, COLBY_SEAT);
    const frame = colbyFrame();
    p.blit(colbyPix(frame), COLBY_X, COLBY_SEAT - 50);
    if (mood === 'excited' || mood === 'flip') {
      const on = Math.floor(tick / 3) % 2;
      sparkle(p, COLBY_X + (on ? 2 : 34), COLBY_SEAT - 44 + (on ? 0 : 6), '#ffcf5a');
      sparkle(p, COLBY_X + (on ? 33 : 4), COLBY_SEAT - 30 + (on ? 0 : -8), '#5fd6c4');
    }
    toCanvas(p, canvas);
  }

  setPlayer(spec);
  draw();
  const timer = setInterval(() => {
    tick++;
    if (mood === 'scribble' && tick % 6 === 0) marks = Math.min(5, marks + 1);
    draw();
  }, 110);

  return {
    setPlayer(next) { setPlayer(next); draw(); },
    setMood(next) { mood = next; draw(); },
    setTalking(on) { talking = on; },
    resetMarks() { marks = 0; },
    destroy() { clearInterval(timer); },
  };
}
