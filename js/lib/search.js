import { getJson, loadUniverse } from './data.js?v=4887853df1';
import { afterPaint, html, mount, raw } from './dom.js?v=f1078e2427';
import { LEVELS, teamHref } from './format.js?v=017155518b';
import { faceOf, kitFor, mountAvatar, stashPeek } from './avatar-slot.js?v=ab74a8b180';

const GO = raw('<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>');

const PAGES = [
  ['Standings', 'leagues.html', 'Every league table', 'standings table leagues'],
  ['Schedule and scores', 'leagues.html?tab=schedule', 'Who played who', 'schedule scores games box'],
  ['League leaders', 'leagues.html?tab=leaders', 'Points, boards, dimes', 'leaders stats points rebounds assists'],
  ['Hall of Fame', 'records.html?tab=hof', 'The legends wall', 'hall of fame hof legends'],
  ['Records', 'records.html', 'All-time leaders and season bests', 'records all time career'],
  ['Draft board', 'draft.html', 'Prospects, combine, signing day', 'draft board combine signing prospects'],
  ['My Player', 'me.html', 'Your guy, your cards, your points', 'me my player cards points training'],
  ['Join', 'join.html', 'Make a player and meet Colby', 'join make create new player colby'],
];

const SPIN = raw('<svg class="sr-spin" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-opacity=".25" stroke-width="3"/><path d="M12 3a9 9 0 0 1 9 9" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><animateTransform attributeName="transform" type="rotate" from="0 12 12" to="360 12 12" dur=".8s" repeatCount="indefinite"/></path></svg>');

let dialog = null;
let loaded = false;
let leaving = false;
let restoring = false;
let items = [];
let shown = [];
let active = 0;

const norm = (s) => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');

function score(hay, q) {
  const h = norm(hay);
  if (h.startsWith(q)) return 3;
  if (h.split(/\s+/).some((w) => w.startsWith(q))) return 2;
  return h.includes(q) ? 1 : 0;
}

async function loadItems() {
  const [{ universe, teams }, index, home] = await Promise.all([loadUniverse({ orEmpty: true }), getJson('players/index.json').catch(() => ({ players: [] })),
    getJson('home.json').catch(() => null)]);
  const lastGame = new Map((home?.friends || []).filter((f) => f.window === 'last_game').map((f) => [f.player_id, f.dnp ? 'Did not play' : f.line]));
  const players = index.players.map((p) => {
    const t = teams[p.team];
    return { kind: 'Player', label: p.name, sub: [p.pos, t ? t.city + ' ' + t.nickname : p.team].filter(Boolean).join(' · '),
      level: p.level, friend: p.friend, color: t?.color, href: 'player.html?id=' + encodeURIComponent(p.id),
      hay: p.name + ' ' + (t ? t.city + ' ' + t.nickname + ' ' + t.abbrev : p.team), boost: p.friend ? 0.5 : 0,
      peek: { id: p.id, name: p.name, team: p.team, level: p.level, pos: p.pos, friend: p.friend, avatar: p.avatar, kit: kitFor(p, teams), teamName: t ? t.city + ' ' + t.nickname : p.team,
        last: lastGame.get(p.id) || '', day: lastGame.has(p.id) ? home?.day : null } };
  });
  const teamItems = universe.leagues.flatMap((l) => l.teams.map((t) => ({ kind: 'Team', label: t.city + ' ' + t.nickname,
    sub: (LEVELS[l.key] || l.name) + ' team' + (t.arena ? ' · ' + t.arena : ''), level: l.key, color: t.color, href: teamHref(t.id, l.key),
    hay: t.city + ' ' + t.nickname + ' ' + t.abbrev + ' ' + (t.arena || ''), boost: 0 })));
  const pageItems = PAGES.map(([label, href, sub, words]) => ({ kind: 'Page', label, sub, href, hay: label + ' ' + words, boost: 0 }));
  return [...players, ...teamItems, ...pageItems];
}

function row(it, i) {
  return html`<li role="option" id="sr-${i}" aria-selected="${i === active}"><a href="${it.href}" tabindex="-1" class="sr-row ${it.level ? 'lv-' + it.level : ''}">
    ${it.peek ? html`<span class="sr-face" data-sr-face="${i}"></span>` : html`<span class="sr-mark ${it.kind.toLowerCase()}" style="${it.color ? '--c:' + it.color : ''}">${it.kind === 'Page' ? GO : it.label.slice(0, 1)}</span>`}
    <span class="sr-main"><b>${it.label}</b>${it.friend ? html` <span class="badge friend">Friend</span>` : ''}<small>${it.sub}</small></span>
    <span class="sr-kind">${it.level ? LEVELS[it.level] : it.kind}</span></a></li>`;
}

function render() {
  const input = dialog.querySelector('input');
  const raw = input.value.trim();
  const q = norm(raw);
  const list = dialog.querySelector('.sr-list');
  const hint = dialog.querySelector('.sr-hint');
  let miss = false;
  if (!q) {
    shown = [...items.filter((it) => it.friend), ...items.filter((it) => it.kind === 'Page').slice(0, 4)];
    hint.textContent = !loaded ? 'Loading the whole universe...' : shown.length ? 'Friends and shortcuts' : 'Nothing to show yet';
  } else {
    shown = items.map((it) => ({ it, s: score(it.label, q) * 2 + score(it.hay, q) + (score(it.hay, q) ? it.boost : 0) }))
      .filter((x) => x.s > 0).sort((a, b) => b.s - a.s || a.it.label.localeCompare(b.it.label)).slice(0, 12).map((x) => x.it);
    if (shown.length) hint.textContent = shown.length + (shown.length === 12 ? '+' : '') + ' found';
    else if (!loaded) hint.textContent = 'Still loading. Hang on...';
    else {
      miss = true;
      shown = items.filter((it) => it.friend);
      hint.textContent = 'Nobody called "' + raw + '". Yet.' + (shown.length ? ' Maybe one of your friends?' : '');
    }
  }
  dialog.querySelector('.sr-clear').hidden = !miss;
  hint.classList.toggle('is-miss', miss);
  list.classList.toggle('is-miss', miss);
  if (loaded) active = Math.min(active, Math.max(0, shown.length - 1));
  mount(list, shown.map(row));
  list.querySelectorAll('[data-sr-face]').forEach((el) => {
    const p = shown[Number(el.dataset.srFace)]?.peek;
    if (p) mountAvatar(el, p.avatar, { size: 40, name: p.name, seed: p.id, extra: p.kit || {} });
  });
  input.setAttribute('aria-activedescendant', shown.length ? 'sr-' + active : '');
  warm();
}

let warmTimer = 0;
function warm(now = false) {
  clearTimeout(warmTimer);
  const it = shown[active];
  if (!it || !HTMLScriptElement.supports?.('speculationrules') || !/^(player|team)\.html/.test(it.href)) return;
  warmTimer = setTimeout(() => {
    document.getElementById('sr-warm')?.remove();
    const rules = document.createElement('script');
    rules.type = 'speculationrules';
    rules.id = 'sr-warm';
    rules.textContent = JSON.stringify({ prerender: [{ urls: [it.href], eagerness: 'immediate' }] });
    document.head.append(rules);
  }, now ? 0 : 250);
}

// What the player page shows while it loads: name, team and the face this row already drew.
function stashRow(i) {
  const peek = shown[i]?.peek;
  if (peek) stashPeek(peek.id, { ...peek, face: faceOf(dialog.querySelector('#sr-' + i)) });
}

// The tap is acknowledged at once, even when the next page takes a while on a slow connection.
function opening(i) {
  dialog.querySelectorAll('[role="option"]').forEach((li, n) => li.setAttribute('aria-selected', String(n === i)));
  const link = dialog.querySelector('#sr-' + i + ' a');
  if (!link) return;
  const label = 'Opening ' + (shown[i]?.label || 'it') + '\u2026';
  link.setAttribute('aria-busy', 'true');
  link.classList.add('is-opening');
  const sub = link.querySelector('.sr-main small');
  if (sub) sub.textContent = label;
  const kind = link.querySelector('.sr-kind');
  if (kind) mount(kind, SPIN);
  dialog.querySelector('.sr-hint').textContent = label;
}

// Paint the pressed row first, then leave. A page that is navigating away stops repainting.
function go(i) {
  const it = shown[i];
  if (!it) return;
  remember(it.href);
  opening(i);
  leaving = true;
  afterPaint(() => location.assign(it.href));
}

function remember(href) {
  try {
    const q = dialog.querySelector('input').value;
    history.replaceState({ ...(history.state || {}), cvSearch: { q, active } }, '');
    const at = shown.findIndex((it) => it.href === href);
    if (at >= 0) stashRow(at);
    const to = new URL(href, location.href);
    sessionStorage.setItem('cv2.fromSearch', JSON.stringify({ to: to.pathname + to.search, from: location.pathname + location.search }));
  } catch { /* history or storage blocked */ }
}

function forget() {
  if (!history.state?.cvSearch) return;
  const { cvSearch, ...rest } = history.state;
  try { history.replaceState(Object.keys(rest).length ? rest : null, ''); } catch { /* ignore */ }
}

function move(step) {
  if (!shown.length) return;
  active = (active + step + shown.length) % shown.length;
  dialog.querySelectorAll('[role="option"]').forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
  dialog.querySelector('#sr-' + active)?.scrollIntoView({ block: 'nearest' });
  dialog.querySelector('input').setAttribute('aria-activedescendant', 'sr-' + active);
  warm();
}

function build() {
  dialog = document.createElement('dialog');
  dialog.className = 'search-dlg';
  dialog.setAttribute('aria-label', 'Search');
  mount(dialog, html`<div class="sr-box">
    <div class="sr-top"><div class="sr-field"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>
      <input type="search" placeholder="Player, team or page" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="sr-list" aria-autocomplete="list" aria-label="Search"></div>
      <button type="button" class="x-close inline" data-close aria-label="Close search"><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></button></div>
    <div class="sr-hint-row"><p class="caption sr-hint" aria-live="polite"></p><button type="button" class="btn small ghost sr-clear" data-clear hidden>Clear search</button></div>
    <ul class="sr-list" id="sr-list" role="listbox" aria-label="Results"></ul>
    <p class="sr-foot"><kbd>&uarr;</kbd><kbd>&darr;</kbd> to pick, <kbd>Enter</kbd> to go, <kbd>Esc</kbd> to bail</p></div>`);
  document.body.append(dialog);
  const input = dialog.querySelector('input');
  input.addEventListener('input', () => { active = 0; render(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
    if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
    if (e.key === 'Enter' && shown[active]) { e.preventDefault(); go(active); }
  });
  dialog.querySelector('.sr-list').addEventListener('click', (e) => {
    const link = e.target.closest('a[href]');
    if (!link) return;
    active = Number(link.parentElement.id.slice(3)) || 0;
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) { remember(link.getAttribute('href')); return; }
    e.preventDefault();
    go(active);
  });
  dialog.querySelector('.sr-list').addEventListener('pointerdown', (e) => {
    const li = e.target.closest('[role="option"]');
    if (!li) return;
    const at = Number(li.id.slice(3)) || 0;
    stashRow(at);
    if (at !== active) { active = at; warm(true); }
  });
  dialog.querySelector('[data-clear]').addEventListener('click', () => { input.value = ''; active = 0; render(); input.focus(); });
  dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => {
    document.documentElement.classList.remove('sr-lock');
    document.getElementById('sr-warm')?.remove();
    if (!leaving) forget();
  });
  import('../join/avatar.js?v=7c815eeba1').catch(() => null);
  loadItems().then((all) => { items = all; loaded = true; render(); if (restoring) focusRestored(); }).catch(() => { dialog.querySelector('.sr-hint').textContent = 'Search could not load. Close it and try again in a sec.'; });
}

export function openSearch(text = '', { active: at = 0, restore = false } = {}) {
  if (!dialog) build();
  const input = dialog.querySelector('input');
  leaving = false;
  input.value = text;
  active = Number(at) || 0;
  render();
  if (!dialog.open) dialog.showModal();
  document.documentElement.classList.add('sr-lock');
  restoring = restore && matchMedia('(pointer: coarse)').matches;
  if (restoring && loaded) focusRestored();
  else if (!restoring) input.focus();
}

function focusRestored() {
  restoring = false;
  const pick = dialog.querySelector('#sr-' + active + ' a') || dialog.querySelector('.sr-close');
  pick.focus({ preventScroll: true });
  dialog.querySelector('#sr-' + active)?.scrollIntoView({ block: 'nearest' });
}
