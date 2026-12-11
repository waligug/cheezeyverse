// Usage: node tools/v2/avatar_png.mjs out.png [--crop full|bust|head] [--scale 8] [--bg #cfe8fb] < avatar.json
import { writeFileSync, readFileSync } from 'node:fs';
import { deflateSync } from 'node:zlib';
import { avatarPix, cropPix } from '../../web/js/join/avatar.js';

const args = process.argv.slice(2);
const out = args[0];
const opt = (k, d) => { const i = args.indexOf('--' + k); return i > 0 ? args[i + 1] : d; };
const crop = opt('crop', 'full');
const scale = Math.max(1, Math.min(16, Number(opt('scale', 8))));
const bg = opt('bg', '');
if (!out) { console.error('usage: node avatar_png.mjs out.png [--crop full|bust|head] [--scale 8] [--bg #rrggbb] < avatar.json'); process.exit(2); }

let spec = {};
try { spec = JSON.parse(readFileSync(0, 'utf8') || '{}'); } catch { spec = {}; }
const pix = crop === 'full' ? avatarPix(spec) : cropPix(spec, crop);

const rgba = (hex) => {
  const h = String(hex).replace('#', '');
  const v = h.length === 3 ? h.split('').map((c) => c + c).join('') : h.slice(0, 6);
  return [parseInt(v.slice(0, 2), 16), parseInt(v.slice(2, 4), 16), parseInt(v.slice(4, 6), 16), 255];
};
const pad = 2;
const W = (pix.w + pad * 2) * scale, H = (pix.h + pad * 2) * scale;
const back = bg ? rgba(bg) : [0, 0, 0, 0];
const raw = Buffer.alloc((W * 4 + 1) * H);
for (let y = 0; y < H; y++) {
  raw[y * (W * 4 + 1)] = 0;
  for (let x = 0; x < W; x++) {
    const col = pix.get(Math.floor(x / scale) - pad, Math.floor(y / scale) - pad);
    const c = col ? rgba(col) : back;
    c.forEach((v, i) => { raw[y * (W * 4 + 1) + 1 + x * 4 + i] = v; });
  }
}
const crcTable = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
const crc = (buf) => { let c = 0xffffffff; for (const b of buf) c = crcTable[(c ^ b) & 255] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; };
const chunk = (type, data) => {
  const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
  const td = Buffer.concat([Buffer.from(type), data]);
  const c = Buffer.alloc(4); c.writeUInt32BE(crc(td));
  return Buffer.concat([len, td, c]);
};
const ihdr = Buffer.alloc(13);
ihdr.writeUInt32BE(W, 0); ihdr.writeUInt32BE(H, 4); ihdr[8] = 8; ihdr[9] = 6;
writeFileSync(out, Buffer.concat([Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]), chunk('IHDR', ihdr), chunk('IDAT', deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]));
console.log(JSON.stringify({ out, w: W, h: H }));
