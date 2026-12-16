export class Pix {
  constructor(w, h) {
    this.w = w;
    this.h = h;
    this.c = new Array(w * h).fill(null);
  }

  set(x, y, col) {
    if (!col || x < 0 || y < 0 || x >= this.w || y >= this.h) return;
    this.c[y * this.w + x] = col;
  }

  clear(x, y) {
    if (x >= 0 && y >= 0 && x < this.w && y < this.h) this.c[y * this.w + x] = null;
  }

  get(x, y) {
    if (x < 0 || y < 0 || x >= this.w || y >= this.h) return null;
    return this.c[y * this.w + x];
  }

  rect(x, y, w, h, col) {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) this.set(x + i, y + j, col);
  }

  art(x, y, rows, pal) {
    for (let j = 0; j < rows.length; j++) {
      const row = rows[j];
      for (let i = 0; i < row.length; i++) {
        const color = pal[row[i]];
        if (color) this.set(x + i, y + j, color);
      }
    }
  }

  recolor(x, y, w, h, fn) {
    for (let j = y; j < y + h; j++) {
      for (let i = x; i < x + w; i++) {
        const cur = this.get(i, j);
        if (cur) this.set(i, j, fn(cur, i, j));
      }
    }
  }

  outline(col) {
    const { c, w } = this;
    // Keep the original neighbors so the outline only grows by one pixel.
    const above = new Array(w).fill(null);
    for (let i = 0; i < c.length; i += w) {
      let left = null;
      for (let x = 0; x < w; x++) {
        const k = i + x;
        const cur = c[k];
        if (!cur && (left || above[x] || c[k + w] || (x + 1 < w && c[k + 1]))) c[k] = col;
        above[x] = left = cur;
      }
    }
    return this;
  }

  blit(src, ox, oy) {
    for (let y = 0; y < src.h; y++) for (let x = 0; x < src.w; x++) this.set(ox + x, oy + y, src.get(x, y));
  }

  crop(x, y, w, h) {
    const out = new Pix(w, h);
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) out.set(i, j, this.get(x + i, y + j));
    return out;
  }
}

export function shade(hex, amt) {
  const n = parseInt(hex.slice(1), 16);
  const ch = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => {
    const t = amt < 0 ? 0 : 255;
    return Math.round(v + (t - v) * Math.abs(amt));
  });
  return '#' + ch.map((v) => v.toString(16).padStart(2, '0')).join('');
}

export function toCanvas(pix, canvas = document.createElement('canvas')) {
  canvas.width = pix.w;
  canvas.height = pix.h;
  const ctx = canvas.getContext('2d');
  const img = ctx.createImageData(pix.w, pix.h);
  const data = img.data;
  for (let i = 0; i < pix.c.length; i++) {
    const col = pix.c[i];
    if (!col) continue;
    const n = parseInt(col.slice(1), 16);
    data[i * 4] = n >> 16;
    data[i * 4 + 1] = (n >> 8) & 255;
    data[i * 4 + 2] = n & 255;
    data[i * 4 + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  canvas.style.imageRendering = 'pixelated';
  return canvas;
}

export function rng(seed) {
  let s = typeof seed === 'number' ? seed >>> 0 : hash(String(seed ?? Math.random()));
  return () => {
    s = (s + 0x6d2b79f5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function hash(str) {
  let h = 2166136261;
  for (const ch of str) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

export const DIGITS = {
  0: ['111', '101', '101', '101', '111'],
  1: ['010', '110', '010', '010', '111'],
  2: ['111', '001', '111', '100', '111'],
  3: ['111', '001', '011', '001', '111'],
  4: ['101', '101', '111', '001', '001'],
  5: ['111', '100', '111', '001', '111'],
  6: ['111', '100', '111', '101', '111'],
  7: ['111', '001', '010', '010', '010'],
  8: ['111', '101', '111', '101', '111'],
  9: ['111', '101', '111', '001', '111'],
};

export function drawNumber(pix, n, cx, y, col) {
  const chars = String(n).split('');
  const w = chars.length * 4 - 1;
  let x = cx - Math.floor(w / 2);
  chars.forEach((d) => {
    DIGITS[d].forEach((row, j) => [...row].forEach((b, i) => { if (b === '1') pix.set(x + i, y + j, col); }));
    x += 4;
  });
}
