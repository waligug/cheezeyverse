import { html, mount } from './dom.js?v=f1078e2427';

export const FRIENDS_ONLY_KEY = 'cv.friendsOnly';

let remembered = null;

const storage = (store) => store || globalThis.localStorage;

// A link can ask for one side (?friends=0 or 1) for this visit without changing the saved choice.
function linked(store) {
  if (store) return null;
  try {
    const v = new URLSearchParams(globalThis.location?.search || '').get('friends');
    return v === '0' ? false : v === '1' ? true : null;
  } catch { return null; }
}

function dropLink() {
  try {
    const params = new URLSearchParams(location.search);
    if (!params.has('friends')) return;
    params.delete('friends');
    history.replaceState(history.state, '', location.pathname + (params.size ? '?' + params : '') + location.hash);
  } catch { /* no address bar here */ }
}

// fallback is the page's default when the visitor never picked a side.
export function friendsOnly(store, fallback = false) {
  const asked = linked(store);
  if (asked != null) return asked;
  try {
    const saved = storage(store).getItem(FRIENDS_ONLY_KEY);
    return saved == null ? fallback : saved === '1';
  } catch { return remembered ?? fallback; }
}

export function setFriendsOnly(on, store) {
  remembered = Boolean(on);
  if (!store) dropLink();
  try {
    storage(store).setItem(FRIENDS_ONLY_KEY, on ? '1' : '0');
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

export function mountFriendToggle(slot, onChange, { label = 'Show', fallback = false } = {}) {
  const on0 = friendsOnly(undefined, fallback);
  mount(slot, html`<div class="ff" role="radiogroup" aria-label="${label}">
    <button type="button" role="radio" data-ff="all" aria-checked="${!on0}">Everyone</button>
    <button type="button" role="radio" data-ff="friends" aria-checked="${on0}">Friends</button></div>`);
  const sync = (on) => {
    for (const btn of slot.querySelectorAll('[data-ff]')) {
      btn.setAttribute('aria-checked', String((btn.dataset.ff === 'friends') === on));
    }
  };
  slot.onclick = (event) => {
    const button = event.target.closest('[data-ff]');
    if (!button || button.getAttribute('aria-checked') === 'true') return;
    const on = button.dataset.ff === 'friends';
    setFriendsOnly(on);
    sync(on);
    button.focus();
    onChange(on);
  };
  slot.onkeydown = (event) => {
    if (!['ArrowLeft', 'ArrowRight'].includes(event.key) || !event.target.closest('[data-ff]')) return;
    event.preventDefault();
    slot.querySelector('[aria-checked="false"]')?.click();
  };
}
