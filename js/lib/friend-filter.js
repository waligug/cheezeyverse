import { html, mount } from './dom.js?v=fe694eb2db';

export const FRIENDS_ONLY_KEY = 'cv.friendsOnly';

let remembered = null;

const storage = (store) => store || globalThis.localStorage;

export function friendsOnly(store) {
  try { return storage(store).getItem(FRIENDS_ONLY_KEY) === '1'; } catch { return remembered === true; }
}

export function setFriendsOnly(on, store) {
  remembered = Boolean(on);
  try {
    if (on) storage(store).setItem(FRIENDS_ONLY_KEY, '1');
    else storage(store).removeItem(FRIENDS_ONLY_KEY);
  } catch { /* storage blocked: keep the choice for this page only */ }
}

export function withOverallRank(ranked, isFriend) {
  return ranked.map((row, i) => ({ ...row, overall: row.overall ?? i + 1 })).filter(isFriend);
}

export function overallRankOf(row, rows, read) {
  const mine = read(row);
  if (mine == null) return null;
  return 1 + rows.reduce((n, other) => n + (read(other) != null && read(other) > mine ? 1 : 0), 0);
}

export function overallTag(rank) {
  return rank ? html`<span class="ff-overall">#${rank} overall</span>` : '';
}

export function mountFriendToggle(slot, onChange, { label = 'Show' } = {}) {
  const draw = (on) => mount(slot, html`<div class="ff" role="radiogroup" aria-label="${label}">
    <button type="button" role="radio" data-ff="all" aria-checked="${!on}">Everyone</button>
    <button type="button" role="radio" data-ff="friends" aria-checked="${on}">Friends</button></div>`);
  draw(friendsOnly());
  slot.onclick = (event) => {
    const button = event.target.closest('[data-ff]');
    if (!button || button.getAttribute('aria-checked') === 'true') return;
    const on = button.dataset.ff === 'friends';
    setFriendsOnly(on);
    draw(on);
    slot.querySelector('[aria-checked="true"]').focus();
    onChange(on);
  };
  slot.onkeydown = (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || !event.target.closest('[data-ff]')) return;
    event.preventDefault();
    slot.querySelector('[aria-checked="false"]').click();
  };
}
