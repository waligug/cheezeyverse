let avatarModule = null;

function loadAvatarModule() {
  if (!avatarModule) avatarModule = import('../join/avatar.js').catch(() => null);
  return avatarModule;
}

const SILHOUETTE = [
  '.....HHHH.....', '....HHHHHH....', '....HSSSSH....', '....SSSSSS....', '....SSSSSS....', '.....SSSS.....',
  '...JJJJJJJJ...', '..JJJJJJJJJJ..', '.SJJJJJJJJJJS.', '.SJJJJJJJJJJS.', '.SJJJJJJJJJJS.', '..JJJJJJJJJJ..',
  '...JJJJJJJJ...', '...SS....SS...',
];

const SKIN_TONES = { s1: '#ffdcb8', s2: '#f2c394', s3: '#d8a272', s4: '#a8714a', s5: '#704a30' };

function silhouette(spec, color) {
  const skin = SKIN_TONES[spec?.skin] || SKIN_TONES.s3;
  const paint = { H: '#3b2a20', S: skin, J: color };
  const rects = [];
  SILHOUETTE.forEach((row, y) => [...row].forEach((ch, x) => {
    if (paint[ch]) rects.push('<rect x="' + x + '" y="' + y + '" width="1" height="1" fill="' + paint[ch] + '"/>');
  }));
  return '<svg viewBox="0 0 14 14" shape-rendering="crispEdges" aria-hidden="true">' + rects.join('') + '</svg>';
}

export async function mountAvatar(container, spec, { size = 64, color = '#f5a623', name = '' } = {}) {
  container.classList.add('avatar');
  container.style.setProperty('--size', size + 'px');
  if (name) container.setAttribute('aria-label', name);
  container.innerHTML = silhouette(spec, color);
  const module = await loadAvatarModule();
  if (!module || !module.renderAvatar || !spec) return;
  try {
    const holder = document.createElement('div');
    holder.style.cssText = 'width:100%;height:100%';
    module.renderAvatar(holder, spec, size);
    container.replaceChildren(holder);
  } catch (error) {
    container.innerHTML = silhouette(spec, color);
  }
}

export async function mountSprite(container, spec, { size = 64, crop = 'bust', name = '', seed = '', extra = {}, blink = false } = {}) {
  const module = await loadAvatarModule();
  if (!module || !module.renderAvatar) return null;
  const look = { ...(spec || module.randomAvatar(seed || name || 'x')), ...extra };
  try {
    const canvas = module.renderAvatar(container, look, size, { crop, label: name || 'Player avatar' });
    if (blink && crop === 'full' && module.avatarPix && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const tick = () => {
        module.renderAvatar(container, look, size, { crop, label: name, blink: true });
        setTimeout(() => module.renderAvatar(container, look, size, { crop, label: name }), 140);
        setTimeout(tick, 2800 + Math.random() * 2400);
      };
      setTimeout(tick, 2200);
    }
    return canvas;
  } catch (error) {
    container.innerHTML = silhouette(spec, extra.color || '#3a9fd8');
    return null;
  }
}
