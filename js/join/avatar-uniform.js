import { drawNumber } from './pixel.js?v=0d6f0f46e0';
import { ramp } from './avatar-palette.js?v=0b2b25e484';
import { GEAR_COLOR } from './avatar-parts.js?v=ee26a4f724';

export function shorts(p, x, y, width, height, gap, color, trim) {
  const r = ramp(color);
  const right = x + width - 1;
  const hem = y + height - 1;
  p.rect(x + 1, y, width - 2, height, r.base);
  p.rect(x + 1, y, width - 2, 1, r.deep);
  p.rect(x + 2, y + 1, width - 4, 1, r.dark);
  p.rect(x, y + 2, 1, height - 2, r.dark);
  p.rect(right - 2, y + 2, 3, height - 2, r.dark);
  p.rect(x + 1, y + 2, 1, height - 3, trim);
  p.rect(right - 1, y + 2, 1, height - 3, ramp(trim).dark);
  p.rect(x + 2, y + 2, 1, height - 4, r.light);
  p.rect(x + 3, y + 2, 1, 2, r.light);
  p.rect(20, y + 2, 1, 2, r.light);
  p.set(21, y + 2, r.light);
  p.rect(x, hem, width, 1, r.deep);
  p.rect(x + 1, hem - 1, width - 2, 1, trim);
  p.rect(17, y + 3, 2, height - 3, r.dark);
  p.set(16, y + 2, r.dark);
  p.set(18, y + 4, r.deep);
  if (!gap) return;
  for (let j = 0; j < (gap > 1 ? 3 : 2); j++) {
    const inset = Math.max(1, gap - j);
    for (let i = 18 - inset; i < 18 + inset; i++) p.clear(i, hem - j);
    p.set(18 + inset, hem - j, r.deep);
    p.set(17 - inset, hem - j, r.dark);
  }
}

export function vest(p, x, y, width, height, color, trim, shoulder, number) {
  const r = ramp(color);
  const edge = ramp(trim);
  const right = x + width - 1;
  const waist = y + height - 1;
  p.rect(x, y + 2, width, height - 2, color);
  p.rect(x + 1, y, width - 2, 2, color);
  p.rect(x, y, 1, 2, shoulder);
  p.rect(right, y, 1, 2, shoulder);
  p.rect(x + 1, y, 3, 1, r.shine);
  p.rect(x + 1, y + 1, 2, 3, r.light);
  p.rect(x, y + 2, 1, 2, trim);
  p.rect(right, y + 2, 1, 2, edge.dark);
  p.rect(x, y + 4, 1, height - 4, r.dark);
  p.rect(x + 1, y + 4, 1, height - 6, r.light);
  p.rect(right, y + 4, 1, height - 4, r.deep);
  p.rect(right - 1, y + 3, 1, height - 3, r.dark);
  p.rect(x + 1, waist, width - 2, 1, r.dark);
  p.rect(x + 1, waist - 1, 2, 1, r.dark);
  p.set(x + 2, waist - 2, r.light);
  p.rect(right - 3, waist - 1, 3, 1, r.dark);
  p.set(right - 2, waist - 2, r.dark);
  p.rect(14, y, 8, 2, shoulder);
  p.art(13, y, ['t........s', '.t......s.', '..ttttss..'], { t: trim, s: edge.dark });
  p.rect(16, y + 3, 4, 1, r.dark);
  drawNumber(p, Math.max(0, Math.min(99, number | 0)), 18, y + 4, trim);
}

export function kicks(p, s, x, y, w, side, splay) {
  const r = ramp(GEAR_COLOR[s.shoes]);
  const accent = GEAR_COLOR[s.shoe_accent];
  const sole = s.shoe_style === 'runner' ? accent : '#f7fbff';
  const heel = side ? x + splay : x + w - 1 - splay;
  const dir = side ? 1 : -1;
  const toe = heel + dir * (w + 2);
  const left = Math.min(heel, toe);
  const top = ['high', 'laced'].includes(s.shoe_style) ? 2 : s.shoe_style === 'mid' ? 1 : 0;
  const cuff = Math.min(heel, heel + dir * (w - 1));
  p.rect(cuff, y - top - 1, w, top + 1, r.dark);
  p.rect(cuff, y - top - 1, w, 1, r.deep);
  p.rect(Math.min(heel, heel + dir * w), y, w + 1, 1, r.base);
  p.rect(left, y + 1, w + 3, 1, r.base);
  p.rect(left, y + 2, w + 3, 1, sole);
  p.rect(heel, y, 1, 3, r.deep);
  p.set(heel + dir, y + 2, ramp(sole).dark);
  p.set(toe - dir, y + 1, r.shine);
  p.set(toe - dir * 2, y, r.light);
  const lace = r.base === GEAR_COLOR.white ? '#8194b2' : '#ffffff';
  p.set(heel + 2 * dir, y, lace);
  p.set(heel + 3 * dir, y - 1, lace);
  p.set(heel + dir, y + 1, accent);
  if (s.shoe_style === 'high') p.rect(Math.min(heel, heel + dir * (w - 1)), y - 2, w, 1, accent);
  if (s.shoe_style === 'laced') {
    p.set(heel + 2 * dir, y - 2, lace);
    p.set(heel + dir, y - 2, accent);
  }
  if (s.shoe_style === 'retro') {
    p.rect(left + 1, y + 1, w, 1, accent);
    p.set(toe - dir * 2, y, accent);
  }
  if (s.shoe_style === 'runner') p.set(toe, y + 1, accent);
}
