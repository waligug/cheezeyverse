import { esc } from '../lib/dom.js?v=fe694eb2db';
import { iconPix } from '../join/icons.js?v=d5ba33e854';
import { toCanvas } from '../join/pixel.js?v=676662ff72';

const iconCache = new Map();
const RATING_ICON = {
  '3pShot': 'three', JumpShot: 'shoot', FtShot: 'target', InsideScoring: 'dunk', Handling: 'fake', Passing: 'pass',
  Quickness: 'sneaker', PostDefense: 'house', PerimeterDefense: 'shield', Stealing: 'steal', Blocking: 'block',
  OReb: 'board', DReb: 'board', Jumping: 'bolt', Strength: 'muscle', Stamina: 'battery',
};
export const PATH_ICON = { shooter: 'three', slasher: 'bolt', playmaker: 'brain', big: 'house', stopper: 'lock', core: 'star' };
export const FOCUS_ICON = {
  shooting: 'shoot', finishing: 'dunk', handles: 'fake', passing: 'pass', perimeter_d: 'shield', post_d: 'house', rebounding: 'board', athleticism: 'sneaker',
};

export function iconUrl(id) {
  if (!iconCache.has(id)) iconCache.set(id, toCanvas(iconPix(id)).toDataURL());
  return iconCache.get(id);
}

export function nodeIcon(node) {
  if (node.kind === 'path') return PATH_ICON[node.path] || 'star';
  if (node.kind === 'specialty') return 'star';
  if (node.kind === 'signature') return 'crown';
  const fx = node.effects || {};
  if (fx.points_per_sim) return 'gift';
  if (fx.training_bonus) return 'whistle';
  if (fx.aging) return 'ice';
  const top = Object.entries(fx.ratings || {}).sort((a, b) => b[1] - a[1])[0]?.[0];
  if (top && RATING_ICON[top]) return RATING_ICON[top];
  const pot = Object.keys(fx.potentials || {})[0]?.replace(/^Pot/, '');
  return RATING_ICON[pot] || RATING_ICON[pot + 'Scoring'] || 'star';
}

let toastTimer;
export function toast(message, kind = 'bad') {
  let el = document.getElementById('toast');
  if (!el) {
    el = document.createElement('div');
    el.id = 'toast';
    el.className = 'toast';
    el.setAttribute('role', 'status');
    el.setAttribute('aria-live', 'polite');
    document.body.append(el);
  }
  el.textContent = message;
  el.dataset.kind = kind;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), kind === 'bad' ? 5200 : 3200);
}

export function openSheet(content, { label = 'Details' } = {}) {
  const back = document.createElement('div');
  back.className = 'sheet-back';
  back.innerHTML = `<div class="sheet" role="dialog" aria-modal="true" aria-label="${esc(label)}"><button type="button" class="sheet-x" aria-label="Close">&times;</button><div class="sheet-body"></div></div>`;
  const body = back.querySelector('.sheet-body');
  body.innerHTML = content;
  const opener = document.activeElement;
  const close = () => {
    back.classList.remove('open');
    document.removeEventListener('keydown', onKey);
    setTimeout(() => back.remove(), 220);
    opener?.focus?.({ preventScroll: true });
  };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  back.addEventListener('click', (e) => { if (e.target === back || e.target.closest('.sheet-x')) close(); });
  document.addEventListener('keydown', onKey);
  document.body.append(back);
  requestAnimationFrame(() => back.classList.add('open'));
  (body.querySelector('.btn:not(:disabled)') || back.querySelector('.sheet-x')).focus({ preventScroll: true });
  return { body, close };
}

export function confirmSheet({ title, text, yes = 'Yes', no = 'Never mind' }) {
  return new Promise((resolve) => {
    const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
    const sheet = openSheet(`<h3>${esc(title)}</h3><p>${esc(text)}</p><div class="sheet-actions"><button type="button" class="btn go" data-yes>${esc(yes)}</button><button type="button" class="btn ghost" data-no>${esc(no)}</button></div>`, { label: title });
    let done = false;
    const finish = (v) => { if (!done) { done = true; resolve(v); sheet.close(); } };
    sheet.body.querySelector('[data-yes]').addEventListener('click', () => finish(true));
    sheet.body.querySelector('[data-no]').addEventListener('click', () => finish(false));
    const observer = new MutationObserver(() => { if (!sheet.body.isConnected) { observer.disconnect(); finish(false); } });
    observer.observe(document.body, { childList: true });
  });
}
