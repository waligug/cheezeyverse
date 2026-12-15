import { html, mount, raw } from './dom.js?v=fe694eb2db';

const ICONS = {
  home: '<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  leagues: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.5 5.5c4 3 9 3 13 0M5.5 18.5c4-3 9-3 13 0"/>',
  players: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-4 3-6 6.5-6s6.5 2 6.5 6"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5c2 .8 3.5 2.6 3.5 5.5"/>',
  records: '<path d="M7 4h10v5a5 5 0 0 1-10 0zM7 6H3.5c0 3 1.5 4.5 3.5 4.5M17 6h3.5c0 3-1.5 4.5-3.5 4.5M12 14v4M8 21h8"/>',
  index: '<rect x="3.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="13.5" y="3.5" width="7" height="7" rx="1.5"/><rect x="3.5" y="13.5" width="7" height="7" rx="1.5"/><path d="M14 15h6M14 18.5h6"/>',
  draft: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  join: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  me: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.5 3.5-7 8-7s8 2.5 8 7"/>',
  fans: '<path d="M4 10v4h3l6 4V6L7 10z"/><path d="M16.5 9a4 4 0 0 1 0 6M19 6.5a7.5 7.5 0 0 1 0 11"/>',
  more: '<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
  back: '<path d="M15 5l-7 7 7 7"/>',
};

const MAIN = [
  ['index.html', 'Home', 'home'],
  ['leagues.html', 'Leagues', 'leagues'],
  ['stats.html', 'Index', 'index'],
  ['players.html', 'Players', 'players'],
  ['records.html', 'Records', 'records'],
  ['draft.html', 'Draft', 'draft'],
  ['fans.html', 'Fans', 'fans'],
];
const TABS = [
  ['index.html', 'Home', 'home'],
  ['leagues.html', 'Leagues', 'leagues'],
  ['players.html', 'Players', 'players'],
  ['me.html', 'Me', 'me'],
];
const MORE = [
  ['stats.html', 'Stat index', 'index', 'Every table: player and team stats, awards, bracket'],
  ['records.html', 'Records', 'records', 'All-time leaders and the Hall of Fame'],
  ['draft.html', 'Draft', 'draft', 'Big board, combine and signing day'],
  ['fans.html', 'Fans', 'fans', 'Fan counts, sponsors and the leaderboard'],
  ['join.html', 'Join', 'join', 'Make your player and meet Colby'],
];

const icon = (name) => html`<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">${raw(ICONS[name])}</svg>`;
const cur = (href, active) => (href === active ? raw('aria-current="page"') : '');

function backTarget() {
  const path = location.pathname.split('/').pop() || 'index.html';
  const q = new URLSearchParams(location.search);
  if (path === 'player.html') return ['players.html', 'Players'];
  if (path === 'team.html') return ['leagues.html' + (q.get('league') ? '?league=' + q.get('league') : ''), 'Standings'];
  if (path === 'leagues.html' && q.get('game')) return ['leagues.html?league=' + (q.get('league') || '') + '&tab=schedule', 'Schedule'];
  return null;
}

let searchMod = null;
export function openSearch(text = '') {
  searchMod ||= import('./search.js?v=6d5b63d500');
  return searchMod.then((m) => m.openSearch(text));
}

function wireMore(bar) {
  const btn = bar.querySelector('[data-more]');
  const sheet = bar.querySelector('.more-sheet');
  const set = (open) => {
    sheet.hidden = !open;
    btn.setAttribute('aria-expanded', String(open));
    bar.classList.toggle('more-open', open);
  };
  btn.addEventListener('click', (e) => { e.stopPropagation(); set(sheet.hidden); });
  document.addEventListener('click', (e) => { if (!sheet.hidden && !sheet.contains(e.target)) set(false); });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !sheet.hidden) { set(false); btn.focus(); } });
  sheet.querySelector('[data-search]').addEventListener('click', () => { set(false); openSearch(); });
}

const BUBBLES = [[8, 40, 15, -3], [24, 20, 12, -8], [52, 30, 17, -1], [70, 56, 20, -11], [88, 26, 13, -6]];

function addSky() {
  const sky = document.createElement('div');
  sky.className = 'sky-bubbles';
  sky.setAttribute('aria-hidden', 'true');
  sky.innerHTML = BUBBLES.map(([x, d, t, w]) => `<i style="--x:${x}%;--d:${d}px;--t:${t}s;--w:${w}s"></i>`).join('');
  document.body.prepend(sky);
}

export function initShell(active) {
  addSky();
  const back = backTarget();
  const header = document.createElement('header');
  header.className = 'site-head' + (back ? ' has-back' : '');
  mount(header, html`<div class="head-in">
    ${back ? html`<a class="head-back" href="${back[0]}" data-back aria-label="Back to ${back[1]}">${icon('back')}<span>${back[1]}</span></a>` : ''}
    <a class="brand" href="index.html" aria-label="Cheezeyverse home"><img src="img/logo.svg" alt="" width="36" height="36"><span>Cheezeyverse</span></a>
    <nav class="nav" aria-label="Main">${MAIN.map(([href, label, ic]) => html`<a href="${href}" title="${label}" ${cur(href, active)}>${icon(ic)}<span>${label}</span></a>`)}</nav>
    <div class="head-actions">
      <button type="button" class="search-btn" data-search aria-label="Search players and teams" aria-keyshortcuts="/">${icon('search')}<span class="sb-text">Search</span><kbd>/</kbd></button>
      <a class="head-join" href="join.html" ${cur('join.html', active)}>Join</a>
      <a class="head-me" href="me.html" ${cur('me.html', active)}>${icon('me')}<span>My Player</span></a>
      <div class="auth-slot" id="auth-slot"></div>
    </div></div>`);
  document.body.prepend(header);

  const inMore = MORE.some(([href]) => href === active);
  const bar = document.createElement('nav');
  bar.className = 'tabbar';
  bar.setAttribute('aria-label', 'Quick links');
  mount(bar, html`<div class="tb-in">
    ${TABS.map(([href, label, ic]) => html`<a href="${href}" ${cur(href, active)}><span class="tb-orb">${icon(ic)}</span><span>${label}</span></a>`)}
    <button type="button" data-more aria-expanded="false" aria-controls="more-sheet" class="${inMore ? 'is-active' : ''}"><span class="tb-orb">${icon('more')}</span><span>More</span></button>
  </div>
  <div class="more-sheet" id="more-sheet" hidden>
    <button type="button" class="more-item more-search" data-search>${icon('search')}<span><b>Search</b><small>Jump to any player or team</small></span></button>
    ${MORE.map(([href, label, ic, sub]) => html`<a class="more-item ${ic === 'join' ? 'more-join' : ''}" href="${href}" ${cur(href, active)}>${icon(ic)}<span><b>${label}</b><small>${sub}</small></span></a>`)}
  </div>`);
  header.after(bar);
  wireMore(bar);

  header.querySelector('[data-search]').addEventListener('click', () => openSearch());
  const backLink = header.querySelector('[data-back]');
  if (backLink) {
    backLink.addEventListener('click', (e) => {
      let same = false;
      try { same = document.referrer && new URL(document.referrer).origin === location.origin && history.length > 1; } catch { same = false; }
      if (same) { e.preventDefault(); history.back(); }
    });
  }
  document.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
    if ((e.key === '/' && !typing) || (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey))) {
      e.preventDefault();
      openSearch();
    }
  });
  import('./auth.js?v=2bb8ba327c').then((m) => m.renderAuth(header.querySelector('#auth-slot'))).catch(() => {});
  document.addEventListener('click', openPickerFromMeLinks);
}

function openPickerFromMeLinks(e) {
  const link = e.target.closest('a[href="me.html"]');
  if (!link || document.documentElement.dataset.players !== 'many') return;
  if (e.defaultPrevented || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  e.preventDefault();
  import('./player-picker.js?v=81d42a590f').then((m) => m.openPlayerPicker()).catch(() => { location.href = 'me.html'; });
}
