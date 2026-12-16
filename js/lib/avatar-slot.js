let avatarModule = null;

function loadAvatarModule() {
  if (!avatarModule) avatarModule = import('../join/avatar.js?v=7c815eeba1').catch(() => null);
  return avatarModule;
}

// Start fetching the sprite code while the page waits for its data.
export function warmAvatars() {
  loadAvatarModule();
}

// Portraits already drawn once, so a return visit paints faces before the sprite code arrives.
const SHELF = 'cv2.portraits';
const SHELF_MAX = 90;
let shelf = null;
let saving = 0;

function shelfMap() {
  if (!shelf) {
    try { shelf = new Map(Object.entries(JSON.parse(localStorage.getItem(SHELF) || '{}'))); } catch { shelf = new Map(); }
  }
  return shelf;
}

function faceKey(seed, ...parts) {
  const text = JSON.stringify(parts);
  let h = 5381;
  for (let i = 0; i < text.length; i++) h = ((h << 5) + h + text.charCodeAt(i)) | 0;
  return (seed || '') + '|' + (h >>> 0).toString(36);
}

// The newest portrait drawn for this player anywhere on the site, if any.
export function cachedFace(seed) {
  if (!seed) return '';
  let url = '';
  for (const [key, value] of shelfMap()) if (key.startsWith(seed + '|')) url = value;
  return url;
}

function showCached(container, key) {
  const url = key && shelfMap().get(key);
  if (!url || typeof Image !== 'function') return false;
  const img = new Image();
  img.src = url;
  img.alt = '';
  img.className = 'av-quick';
  img.style.cssText = 'width:100%;height:100%;object-fit:contain;image-rendering:pixelated;display:block';
  container.replaceChildren(img);
  return true;
}

function remember(key, canvas) {
  if (!key || !canvas?.toDataURL) return;
  try {
    const map = shelfMap();
    map.delete(key);
    map.set(key, canvas.toDataURL());
    while (map.size > SHELF_MAX) map.delete(map.keys().next().value);
  } catch { return; }
  clearTimeout(saving);
  saving = setTimeout(() => { try { localStorage.setItem(SHELF, JSON.stringify(Object.fromEntries(shelf))); } catch { /* full or blocked */ } }, 400);
}

// What a list already knows about a player, handed to the next page so it can show him at once.
const PEEK = 'cv2.peek:';

export function faceOf(root) {
  const canvas = root?.querySelector('canvas.cv-avatar');
  try { if (canvas) return canvas.toDataURL(); } catch { /* tainted */ }
  return root?.querySelector('img.av-quick')?.src || '';
}

export function stashPeek(id, data) {
  if (!id) return;
  const known = Object.fromEntries(Object.entries(data).filter(([, v]) => v != null && v !== ''));
  try { sessionStorage.setItem(PEEK + id, JSON.stringify({ ...takePeek(id), ...known, id, t: Date.now() })); } catch { /* storage blocked */ }
}

export function takePeek(id) {
  try {
    const peek = JSON.parse(sessionStorage.getItem(PEEK + id) || 'null');
    return peek && Date.now() - peek.t < 3600e3 ? peek : null;
  } catch {
    return null;
  }
}

const BALL_POSES = new Set(['dribble', 'shoot', 'hold']);
const reduced = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
const HEX = /^#[0-9a-f]{6}$/i;

// One uniform per player on every public page: current team color and the number they wear.
export function kitFor(player, teams) {
  const out = {};
  const color = teams?.[player?.team]?.color;
  if (HEX.test(color || '')) out.jersey_color = color;
  const number = player?.number ?? player?.jersey ?? player?.avatar?.number;
  if (number != null && number !== '' && Number.isFinite(Number(number))) out.number = Number(number);
  return out;
}

// Small portraits crop to the head so beards, brows and glasses do not melt into one stripe.
export const portraitCrop = (size, crop = 'bust') => (crop === 'bust' && size > 0 && size <= 56 ? 'head' : crop);

function lookFor(module, spec, seed, extra) {
  const rand = module.randomAvatar(seed || 'x');
  const base = spec && typeof spec === 'object' && Object.keys(spec).length > 1 ? { number: rand.number, ...spec } : { ...rand, ...(spec || {}) };
  return { ...base, ...extra };
}

function animate(container, module, look, size, opts) {
  if (reduced()) return;
  const frames = module.POSE_FRAMES?.[opts.pose] || 1;
  let frame = 0;
  // Blinks land on tick % 22 === 0. Starting at most 8 keeps the first one at least 2 s away, so eyes open first.
  let tick = Math.floor(Math.random() * 8);
  clearInterval(container.cvAnim);
  const timer = setInterval(() => {
    if (!container.isConnected) { clearInterval(timer); return; }
    if (document.hidden) return;
    tick++;
    const blink = opts.blink && tick % 22 === 0;
    const next = frames > 1 && tick % 2 === 0 ? (frame + 1) % frames : frame;
    if (next === frame && !blink && !(opts.blink && tick % 22 === 1)) return;
    frame = next;
    module.renderAvatar(container, look, size, { ...opts, frame, blink });
  }, 150);
  container.cvAnim = timer;
}

export async function mountAvatar(container, spec, { size = 64, color = '', name = '', seed = '', extra = {} } = {}) {
  container.classList.add('avatar');
  container.style.setProperty('--size', size + 'px');
  if (name) container.setAttribute('aria-label', name);
  const key = seed || container.dataset.avatar || name;
  const stamp = (spec || key) && faceKey(key, spec, color, extra, size);
  const quick = showCached(container, stamp);
  if (!quick) container.replaceChildren();
  const module = await loadAvatarModule();
  if (!module || !module.renderAvatar || (!spec && !key)) return;
  try {
    const look = lookFor(module, spec, key, { ...(HEX.test(color) ? { jersey_color: color } : {}), ...extra });
    const crop = size <= 96 ? portraitCrop(size) : 'full';
    const pose = module.poseFor ? module.poseFor(key || JSON.stringify(look), crop === 'full' ? 'header' : 'card', look.pose) : 'stand';
    const holder = document.createElement('div');
    if (!quick) holder.className = 'av-fade';
    holder.style.cssText = 'width:100%;height:100%';
    remember(stamp, module.renderAvatar(holder, look, size, { pose, crop, label: name || 'Player avatar' }));
    container.replaceChildren(holder);
  } catch (error) {
    container.replaceChildren();
  }
}

export async function mountSprite(container, spec, { size = 64, crop: wanted = 'bust', name = '', seed = '', extra = {}, blink = false, pose: forced = '', fade = true } = {}) {
  const crop = portraitCrop(size, wanted);
  const stamp = crop === 'full' ? '' : faceKey(seed || name, spec, extra, size, crop, forced);
  const quick = showCached(container, stamp);
  const module = await loadAvatarModule();
  if (!module || !module.renderAvatar) return null;
  const look = lookFor(module, spec, seed || name || 'x', extra);
  const context = crop === 'full' ? 'header' : 'card';
  const pose = forced || (module.poseFor ? module.poseFor(seed || name || 'x', context, look.pose) : 'stand');
  try {
    const opts = { crop, label: name || 'Player avatar', pose, blink: blink && crop === 'full' };
    const canvas = module.renderAvatar(container, look, size, { ...opts, blink: false });
    container.querySelector?.('img.av-quick')?.remove();
    if (!quick && fade) canvas?.classList.add('av-fade');
    remember(stamp, canvas);
    if (crop === 'full') {
      if (BALL_POSES.has(pose)) container.closest('.pcard-stage')?.querySelectorAll('.ball, .ball-shadow').forEach((el) => { el.style.display = 'none'; });
      animate(container, module, look, size, opts);
    }
    return canvas;
  } catch (error) {
    return null;
  }
}
