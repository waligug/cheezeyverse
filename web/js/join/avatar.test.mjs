import { readFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { PARTS, DEFAULT_AVATAR, POSE_LIST, POSE_FRAMES, avatarPix, cropPix, normalizeAvatar, randomAvatar, poseFor, RANDOM_GROUPS } from './avatar.js';
import { DIGITS, Pix } from './pixel.js';
import { OUTLINE } from './avatar-parts.js';

const creator = JSON.parse(readFileSync(new URL('../../../game/creator.json', import.meta.url), 'utf8'));
let checks = 0;
const ok = (cond, msg) => { assert.ok(cond, msg); checks++; };

const fields = creator.tabs.flatMap((t) => t.fields);
for (const f of fields) {
  const ids = [...(f.extra ? creator.parts[f.extra] : []), ...creator.parts[f.list]].map((o) => o.id);
  ok(PARTS[f.key], `renderer knows ${f.key}`);
  ok(ids.every((id) => PARTS[f.key].includes(id)), `${f.key} options all render`);
  ok(PARTS[f.key].every((id) => ids.includes(id)), `${f.key} options all listed in creator.json`);
  ok(f.key in DEFAULT_AVATAR, `${f.key} has a default`);
  ok(new Set(ids).size === ids.length, `${f.key} has no duplicate ids`);
  for (const o of creator.parts[f.list]) ok(o.label && o.label.length <= 22, `${f.key} ${o.id} label is short`);
}
for (const t of creator.tabs) for (const g of t.shuffle || []) ok(RANDOM_GROUPS[g], `shuffle group ${g} exists`);
const counts = Object.fromEntries(fields.map((f) => [f.key, creator.parts[f.list].length]));
ok(counts.skin >= 20 && counts.hair >= 40 && counts.hair_color >= 24 && counts.facial_hair >= 15, 'lots of looks');

const legacy = { skin: 's5', face: 1, hair: 8, hair_color: 'red', facial_hair: 'none', headwear: 'band', sleeve: 'short', shoes: 2 };
const n = normalizeAvatar(legacy);
ok(n.hair === 'mohawk' && n.hair_color === 'ginger' && n.shoes === 'red' && n.mouth === 'smile', 'numeric sample avatar maps');
const old = normalizeAvatar({ skin: 's2', face: 'freckles', hair: 'afro', headwear: 'band-red', sleeve: 'left', sleeve_color: 'navy', shoes: 'pink', jersey_color: 'green', number: 23 });
ok(old.headwear === 'band' && old.headwear_color === 'red' && old.marks === 'freckles' && old.sleeve === 'left' && old.number === 23, 'v1 creator avatar maps');
ok(normalizeAvatar({ headwear: 'goggles' }).eyewear === 'goggles', 'goggles moved to eyewear');
ok(normalizeAvatar({ hair: 'nope', skin: 99, jersey_color: '#12ab34' }).hair === 'fade', 'unknown ids fall back');
ok(normalizeAvatar({ jersey_color: '#12ab34' }).jersey_color === '#12ab34', 'team hex jersey kept');
ok(normalizeAvatar(null).skin === DEFAULT_AVATAR.skin && normalizeAvatar('x').hair === DEFAULT_AVATAR.hair, 'junk input is safe');

for (let i = 0; i < 300; i++) {
  const a = { ...randomAvatar(i), height_in: 64 + (i % 24) };
  for (const k of Object.keys(a)) if (PARTS[k]) ok(PARTS[k].includes(a[k]), `random ${k} valid`);
  for (const pose of POSE_LIST) {
    const p = avatarPix(a, { pose, frame: i % 4 });
    ok(p.w === 36 && p.h === 62 && p.c.some(Boolean), `${pose} renders`);
    ok(p.meta.hy >= 0, `${pose} head on canvas`);
  }
  for (const crop of ['bust', 'head', 'face', 'neck', 'legs', 'feet']) ok(cropPix(a, crop).c.some(Boolean), `${crop} crop has pixels`);
}
const full = Object.fromEntries(Object.entries(PARTS).map(([k, v]) => [k, v[v.length - 1]]));
ok(JSON.stringify({ ...DEFAULT_AVATAR, ...full, number: 99, height_in: 86 }).length < 1500, 'full avatar fits the db limit');
ok(poseFor('p_abc', 'card') === poseFor('p_abc', 'card'), 'pose is stable per player');
ok(poseFor('p_abc', 'header', 'flex') === 'flex', 'chosen pose wins');
ok(new Set(Array.from({ length: 60 }, (_, i) => poseFor('p' + i, 'card'))).size >= 5, 'cards get a mix of poses');

for (const key of ['hair', 'headwear', 'ears', 'eyewear', 'chain', 'shoe_style', 'socks', 'facial_hair']) {
  const pictures = new Set(PARTS[key].map((value) => avatarPix({ [key]: value }).c.join(',')));
  ok(pictures.size === PARTS[key].length, `each ${key} option changes the sprite`);
}

for (const pose of POSE_LIST) {
  const frames = new Set();
  for (let frame = 0; frame < (POSE_FRAMES[pose] || 1); frame++) {
    for (const build of ['strong', 'lean', 'athletic']) {
      for (const height_in of [64, 86]) {
        const a = { build, height_in, hair: 'megafro', jersey_color: '#cd2020', number: 86, chain: 'cheese' };
        const p = avatarPix(a, { pose, frame });
        if (height_in === 86 && build === 'strong') frames.add(p.c.join(','));
        ok(p.c.every((c, i) => !c || c === OUTLINE ||
          (i >= p.w && i < p.c.length - p.w && i % p.w > 0 && i % p.w < p.w - 1)), `${pose} has room for its outline`);
        const bust = cropPix(a, 'bust', { pose, frame });
        const top = p.meta.torsoTop + 4 - Math.min(p.meta.hy - 9, p.meta.top);
        for (let y = 0; y < 5; y++) {
          const row = DIGITS[8][y] + '0' + DIGITS[6][y];
          ok([...row].every((bit, x) => (bust.get(14 + x, top + y) === '#ffffff') === (bit === '1')),
            `${build} ${pose} frame ${frame} keeps both digits visible in the bust`);
        }
      }
    }
  }
  ok(frames.size === (POSE_FRAMES[pose] || 1), `${pose} frames are distinct`);
}

const dot = new Pix(4, 3);
dot.set(3, 0, '#123456');
assert.deepEqual(dot.outline(OUTLINE).c, [
  null, null, OUTLINE, '#123456',
  null, null, null, OUTLINE,
  null, null, null, null,
]);
console.log(`avatar.test: ${checks} checks passed`);
