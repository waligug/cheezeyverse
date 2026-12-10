import { Pix, shade, toCanvas } from './pixel.js?v=676662ff72';
import { OUTLINE } from './avatar-parts.js?v=568dd07d2b';

const K = {
  o: '#e8742a', O: '#a84a14', w: '#ffffff', y: '#ffcf5a', Y: '#f5a623', n: '#c27a0e',
  b: '#b9e4fb', B: '#3a9fd8', N: '#1b6fa8', r: '#d6453d', R: '#a8322c', g: '#8fd66a', G: '#3f9a2e',
  s: '#dfe6ec', S: '#8a98a5', p: '#e889b5', a: '#5fd6c4', A: '#1a9c8c', k: '#1b2230', f: '#e8b088', F: '#c48a5e',
};

function ball(p, cx, cy, r) {
  for (let y = -r; y <= r; y++) {
    for (let x = -r; x <= r; x++) {
      const d = x * x + y * y;
      if (d > r * r + r * 0.6) continue;
      let col = K.o;
      if (x === 0 || y === 0 || (Math.abs(Math.abs(x) - r * 0.6) < 0.6 && Math.abs(y) < r * 0.8)) col = K.O;
      else if (x < 0 && y < 0 && d < r * r * 0.5) col = shade(K.o, 0.3);
      p.set(cx + x, cy + y, col);
    }
  }
}

const art = (rows, dx = 1, dy = 1) => (p) => p.art(dx, dy, rows, K);

export const ICONS = {
  three: art([
    '..yyyyyyy...', '.yyyyyyyyy..', '.yy.....yyn.', '........yyn.', '...yyyyyyn..', '...yyyyyyn..',
    '........yyn.', '.yy.....yyn.', '.yyyyyyyyyn.', '..yyyyyyyn..', '...nnnnnn...', '............']),
  bolt: art([
    '.......yyyy.', '......yyyy..', '.....yyyy...', '....yyyy....', '...yyyyyyyy.', '..yyyyyyyy..',
    '......yyy...', '.....yyy....', '....yyn.....', '...yyn......', '..yn........', '..n.........']),
  muscle: art([
    '...fffff....', '..fffffff...', '..ff..fff...', '......fff...', '.....ffff.ff', '....fffffffF',
    '...ffffffffF', '..fffffffffF', '.ffffffffFF.', '.fffffffFF..', '..FFFFFF....', '............']),
  pullup: (p) => { ball(p, 6, 3, 3); p.art(3, 7, ['...B...', '..BBB..', '.BBBBB.', 'BBBBBBB', '..BBB..', '..BBB..'], K); },
  lock: art([
    '...SSSSSS...', '..SS....SS..', '..S......S..', '..S......S..', '.yyyyyyyyyy.', '.yyyyyyyyyy.',
    '.yyyykkyyyy.', '.yyyykkyyyy.', '.yyyyykyyyy.', '.yyyyyyyyyy.', '.nnnnnnnnnn.', '............']),
  steal: (p) => { ball(p, 4, 5, 3); p.art(6, 3, ['..ff..', '.fff.f', 'ffffff', 'ffffff', 'fffff.', '.ffff.', '..fff.', '..fff.', '..BBB.'], K); },
  block: (p) => { p.art(3, 0, ['f.f.f.', 'f.f.f.f', 'fffffff', 'fffffff', 'fffffff', '.fffff.', '.fffff.', '..BBB..'], K); ball(p, 3, 10, 2); p.set(1, 7, K.w); p.set(0, 8, K.w); },
  zzz: art([
    '......NNNNN.', '.........N..', '........N...', '.......NNNNN', '..BBBB......', '....B.......',
    '...B........', '..BBBB......', '........aaa.', '.........a..', '........aaa.', '............']),
  crown: art([
    '............', '.y...y...y..', '.yy.yyy.yy..', '.yyyyyyyyy..', '.yyyrryyyy..', '.yyyrryyyy..',
    '.yyyyyyyyy..', '.nnnnnnnnn..', '.yyyyyyyyy..', '.nnnnnnnnn..', '............', '............'], 1, 1),
  pass: (p) => { ball(p, 3, 6, 2); p.art(6, 3, ['..B..', '..BB.', 'BBBBB', 'BBBBBB', 'BBBBB', '..BB.', '..B..'], K); },
  board: (p) => { p.rect(1, 3, 10, 1, K.r); p.art(2, 4, ['wwwwwwww', '.w.w.w.w', '..w.w.w.', '...www..'], K); ball(p, 9, 2, 2); p.art(2, 9, ['BB......', 'BBB.....', '.BBB....'], K); },
  whistle: art([
    '............', '..ssssss....', '.ssssssss...', '.ssSSSSsss..', '.sssssssssss', '.ssssssssss.',
    '..ssssssss..', '...ssss.....', '....r.......', '...r........', '..r.........', '............']),
  shoot: (p) => { ball(p, 8, 4, 3); p.art(1, 7, ['.y..y.', 'yy.yyy', 'yyyyyy', 'yYyyYy', '.YYYY.'], K); },
  gift: art([
    '...r...r....', '....r.r.....', '.rrrrrrrrr..', '.rrrrrrrrr..', '.aaaarraaa..', '.aaaarraaa..',
    '.aaaarraaa..', '.aaaarraaa..', '.AAAArrAAA..', '............', '............', '............'], 1, 2),
  eye: art([
    '............', '............', '...wwwwww...', '.wwwwBBwwww.', 'wwwwBNNBwwww', 'wwwBNkkNBwww',
    'wwwBNkkNBwww', 'wwwwBNNBwwww', '.wwwwBBwwww.', '...wwwwww...', '............', '............']),
  fake: (p) => { p.art(1, 1, ['.b.b.b.', 'b.....b', '.......', 'b.....b', '.......', 'b.....b', '.b.b.b.'], K); ball(p, 8, 8, 3); },
  sweat: art([
    '.....b......', '....bb......', '...bbbb.....', '..bbbbbb....', '..bwbbbb....', '..bwbbBB.b..',
    '..bbbbBB.bb.', '...bbBB.bbbb', '....BB..bwbb', '........bbBB', '.........BB.', '............']),
  sneaker: art([
    '............', '...rrr......', '...rwrr.....', '...rwwrr....', '..rrrrrrrr..', '..rrwwwrrrrr',
    '.rrrrrrrrrrr', '.rrrrrrrrrrr', '.wwwwwwwwwww', '.SSSSSSSSSSS', '............', '............'], 0, 1),
  battery: art([
    '...SSSS.....', '..ssssss....', '..s....s....', '..s....s....', '..s....s....', '..sggggs....',
    '..sggggs....', '..sggggs....', '..sggggs....', '..sGGGGs....', '..ssssss....', '............'], 3, 0),
  megaphone: art([
    '.........y..', '.......yyy..', '.....yyyyy..', '.BB.yyyyyy.w', 'BBBByyyyyy..', 'BBBByyyyyy.w',
    '.BB.yyyyyy..', '..B..yyyyy.w', '..BB...yyy..', '.........y..', '............', '............'], 0, 1),
  house: art([
    '.....rr.....', '....rrrr....', '...rrrrrr...', '..rrrrrrrr..', '.rrrrrrrrrr.', '..yyyyyyyy..',
    '..yybbyNNy..', '..yybbyNNy..', '..yyyyyNNy..', '..yyyyyNNy..', '..nnnnnnnn..', '............']),
  target: art([
    '...rrrrrr...', '..rwwwwwwr..', '.rwrrrrrrwr.', '.rwrwwwwrwr.', '.rwrwrrwrwr.', '.rwrwrrwrwr.',
    '.rwrwwwwrwr.', '.rwrrrrrrwr.', '..rwwwwwwr..', '...rrrrrr...', '............', '............'], 1, 2),
  brain: art([
    '...pppppp...', '..ppPpppPp..', '.pppppppppp.', '.ppPppppPpp.', '.pppppPpppp.', '.pPpppppppp.',
    '..ppppPppp..', '...pppppp...', '.....pp.....', '............', '............', '............'], 1, 2),
  star: art([
    '.....yy.....', '.....yy.....', '....yyyy....', 'yyyyyyyyyyyy', '.yyyyyyyyyy.', '..yyyyyyyy..',
    '..yyyyyyyy..', '.yyyyynyyyy.', '.yyy...yyyy.', 'yyy.....yyy.', 'yn.......ny.', '............']),
  ice: art([
    '............', '....bbbbbb..', '...bwwbbbBN.', '..bbbbbbbBN.', '.bbbbbbbbBN.', '.bwbbbbbBNN.',
    '.bwbbbbbBN..', '.bbbbbbbBN..', '.bbbbbbbN...', '.NNNNNNNN...', '............', '............']),
  flame: art([
    '.....r......', '....rr......', '....rrr..r..', '...rryrr.rr.', '..rryyyrrrr.', '..ryyyyyrrr.',
    '.rryyyyyyrr.', '.ryyywwyyyr.', '.ryyywwwyyr.', '..ryywwwyr..', '...rrrrrr...', '............']),
  headphones: art([
    '...SSSSSS...', '..SS....SS..', '.SS......SS.', '.S........S.', '.S........S.', 'BBB......BBB',
    'BBB......BBB', 'BBB......BBB', 'BBB......BBB', '.N........N.', '............', '............'], 0, 1),
  heart: art([
    '.rrr...rrr..', 'rrwrr.rrrrr.', 'rwrrrrrrrrr.', 'rrrrrrrrrrr.', 'rrrrrrrrrrr.', '.rrrrrrrrr..',
    '..rrrrrrr...', '...rrrrr....', '....rrr.....', '.....r......', '............', '............'], 1, 1),
  trophy: art([
    'y.yyyyyyyy.y', 'yyyyyyyyyyyy', 'y.yywyyyyy.y', 'y.yywyyyyy.y', '.yyyyyyyyyy.', '..yyyyyyyy..',
    '....yyyy....', '.....yy.....', '.....yy.....', '...nnnnnn...', '...nnnnnn...', '............'], 0, 0),
  shield: art([
    '.BBBBBBBBBB.', '.BbbbbbbbbB.', '.BbwwbbbbbB.', '.BbwbbbbbbB.', '.BbbbyybbbB.', '.BbbyyyybbB.',
    '.BbbbyybbbB.', '..BbbbbbbB..', '...BbbbbB...', '....BBBB....', '.....BB.....', '............']),
  team: art([
    '............', '.ff......ff.', 'ffff.ff.ffff', 'ffffffffffff', '.ff.ffff.ff.', 'BBBB.ff.BBBB',
    'BBBBYYYYBBBB', 'BBBYYYYYYBBB', 'BBBYYYYYYBBB', '...YYYYYY...', '............', '............'], 0, 1),
  dunk: (p) => { ball(p, 6, 3, 2); p.rect(1, 6, 11, 1, K.r); p.art(2, 7, ['wwwwwwwww', '.w.w.w.w.', '..w.w.w..', '...www...'], K); p.art(0, 0, ['y', '.', 'y'], K); p.art(11, 0, ['y', '.', 'y'], K); },
  hoop: (p) => { p.rect(1, 0, 10, 6, K.w); p.rect(1, 0, 10, 1, K.s); p.rect(4, 2, 4, 3, K.r); p.rect(5, 3, 2, 1, K.w); p.rect(3, 6, 6, 1, K.r); p.art(3, 7, ['wwwwww', '.w..w.', '..ww..'], K); p.rect(5, 10, 2, 3, K.S); },
  tv: art([
    '...k...k....', '....k.k.....', '.SSSSSSSSSS.', '.SBBBBBBBBS.', '.SBbbbbbBBS.', '.SBbooobBBS.',
    '.SBboOobBBS.', '.SBbooobBBS.', '.SBBBBBBBBS.', '.SSSSSSSSSS.', '..S......S..', '............']),
  ball: (p) => { ball(p, 6, 6, 5); },
  ruler: art([
    '....yyyy....', '....ykyy....', '....yyyy....', '....ykkk....', '....yyyy....', '....ykyy....',
    '....yyyy....', '....ykkk....', '....yyyy....', '....ykyy....', '....yyyy....', '....nnnn....']),
  question: art([
    '...BBBBBB...', '..BBBBBBBB..', '..BB....BB..', '........BB..', '.......BBB..', '.....BBBB...',
    '.....BB.....', '.....BB.....', '............', '.....BB.....', '.....BB.....', '............']),
};

export function iconPix(id) {
  const p = new Pix(14, 14);
  (ICONS[id] || ICONS.star)(p);
  const out = new Pix(16, 16);
  out.blit(p, 1, 1);
  return out.outline(OUTLINE);
}

export function renderIcon(canvas, id) {
  return toCanvas(iconPix(id), canvas);
}
