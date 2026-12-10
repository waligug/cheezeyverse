let avatarModule = null;

function loadAvatarModule() {
  if (!avatarModule) avatarModule = import('../join/avatar.js?v=761ba1e1e9').catch(() => null);
  return avatarModule;
}

const SILHOUETTE = [
  '.....HHHH.....', '....HHHHHH....', '....HSSSSH....', '....SSSSSS....', '....SSSSSS....', '.....SSSS.....',
  '...JJJJJJJJ...', '..JJJJJJJJJJ..', '.SJJJJJJJJJJS.', '.SJJJJJJJJJJS.', '.SJJJJJJJJJJS.', '..JJJJJJJJJJ..',
  '...JJJJJJJJ...', '...SS....SS...',
];

const SKIN_TONES = { s1: '#ffdcb8', s2: '#f2c394', s3: '#d8a272', s4: '#a8714a', s5: '#704a30' };
const BALL_POSES = new Set(['dribble', 'shoot', 'hold']);
const reduced = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;

function silhouette(spec, color) {
  const skin = SKIN_TONES[spec?.skin] || SKIN_TONES.s3;
  const paint = { H: '#3b2a20', S: skin, J: color };
  const rects = [];
  SILHOUETTE.forEach((row, y) => [...row].forEach((ch, x) => {
    if (paint[ch]) rects.push('<rect x="' + x + '" y="' + y + '" width="1" height="1" fill="' + paint[ch] + '"/>');
  }));
  return '<svg viewBox="0 0 14 14" shape-rendering="crispEdges" aria-hidden="true">' + rects.join('') + '</svg>';
}

function lookFor(module, spec, seed, extra) {
  const rand = module.randomAvatar(seed || 'x');
  const base = spec && typeof spec === 'object' && Object.keys(spec).length > 1 ? { number: rand.number, ...spec } : { ...rand, ...(spec || {}) };
  return { ...base, ...extra };
}

function animate(container, module, look, size, opts) {
  if (reduced()) return;
  const frames = module.POSE_FRAMES?.[opts.pose] || 1;
  let frame = 0;
  let tick = Math.floor(Math.random() * 20);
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
}

export async function mountAvatar(container, spec, { size = 64, color = '#f5a623', name = '', seed = '' } = {}) {
  container.classList.add('avatar');
  container.style.setProperty('--size', size + 'px');
  if (name) container.setAttribute('aria-label', name);
  container.innerHTML = silhouette(spec, color);
  const module = await loadAvatarModule();
  const key = seed || container.dataset.avatar || name;
  if (!module || !module.renderAvatar || (!spec && !key)) return;
  try {
    const look = lookFor(module, spec, key, spec?.jersey_color || !/^#[0-9a-f]{6}$/i.test(color) ? {} : { jersey_color: color });
    const crop = size <= 96 ? 'bust' : 'full';
    const pose = module.poseFor ? module.poseFor(key || JSON.stringify(look), crop === 'full' ? 'header' : 'card', look.pose) : 'stand';
    const holder = document.createElement('div');
    holder.style.cssText = 'width:100%;height:100%';
    module.renderAvatar(holder, look, size, { pose, crop, label: name || 'Player avatar' });
    container.replaceChildren(holder);
  } catch (error) {
    container.innerHTML = silhouette(spec, color);
  }
}

export async function mountSprite(container, spec, { size = 64, crop = 'bust', name = '', seed = '', extra = {}, blink = false, pose: forced = '' } = {}) {
  const module = await loadAvatarModule();
  if (!module || !module.renderAvatar) return null;
  const look = lookFor(module, spec, seed || name || 'x', extra);
  const context = crop === 'full' ? 'header' : 'card';
  const pose = forced || (module.poseFor ? module.poseFor(seed || name || 'x', context, look.pose) : 'stand');
  try {
    const opts = { crop, label: name || 'Player avatar', pose, blink: blink && crop === 'full' };
    const canvas = module.renderAvatar(container, look, size, opts);
    if (crop === 'full') {
      if (BALL_POSES.has(pose)) container.closest('.pcard-stage')?.querySelectorAll('.ball, .ball-shadow').forEach((el) => { el.style.display = 'none'; });
      animate(container, module, look, size, opts);
    }
    return canvas;
  } catch (error) {
    container.innerHTML = silhouette(spec, extra.color || '#3a9fd8');
    return null;
  }
}
