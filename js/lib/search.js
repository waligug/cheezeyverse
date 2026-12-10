import { getJson, loadUniverse } from './data.js?v=852d1f1cae';
import { html, mount, raw } from './dom.js?v=fe694eb2db';
import { LEVELS, teamHref } from './format.js?v=33de6c4aba';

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

let dialog = null;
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
  const [{ universe, teams }, index] = await Promise.all([loadUniverse({ orEmpty: true }), getJson('players/index.json').catch(() => ({ players: [] }))]);
  const players = index.players.map((p) => {
    const t = teams[p.team];
    return { kind: 'Player', label: p.name, sub: [p.pos, t ? t.city + ' ' + t.nickname : p.team].filter(Boolean).join(' · '),
      level: p.level, friend: p.friend, color: t?.color, href: 'player.html?id=' + encodeURIComponent(p.id),
      hay: p.name + ' ' + (t ? t.city + ' ' + t.nickname + ' ' + t.abbrev : p.team), boost: p.friend ? 0.5 : 0 };
  });
  const teamItems = universe.leagues.flatMap((l) => l.teams.map((t) => ({ kind: 'Team', label: t.city + ' ' + t.nickname,
    sub: (LEVELS[l.key] || l.name) + ' team' + (t.arena ? ' · ' + t.arena : ''), level: l.key, color: t.color, href: teamHref(t.id, l.key),
    hay: t.city + ' ' + t.nickname + ' ' + t.abbrev + ' ' + (t.arena || ''), boost: 0 })));
  const pageItems = PAGES.map(([label, href, sub, words]) => ({ kind: 'Page', label, sub, href, hay: label + ' ' + words, boost: 0 }));
  return [...players, ...teamItems, ...pageItems];
}

function row(it, i) {
  return html`<li role="option" id="sr-${i}" aria-selected="${i === active}"><a href="${it.href}" tabindex="-1" class="sr-row ${it.level ? 'lv-' + it.level : ''}">
    <span class="sr-mark ${it.kind.toLowerCase()}" style="${it.color ? '--c:' + it.color : ''}">${it.kind === 'Page' ? GO : it.label.slice(0, 1)}</span>
    <span class="sr-main"><b>${it.label}</b>${it.friend ? html` <span class="badge friend">Friend</span>` : ''}<small>${it.sub}</small></span>
    <span class="sr-kind">${it.level ? LEVELS[it.level] : it.kind}</span></a></li>`;
}

function render() {
  const input = dialog.querySelector('input');
  const q = norm(input.value.trim());
  const list = dialog.querySelector('.sr-list');
  if (!q) {
    shown = [...items.filter((it) => it.friend), ...items.filter((it) => it.kind === 'Page').slice(0, 4)];
    dialog.querySelector('.sr-hint').textContent = shown.length ? 'Friends and shortcuts' : 'Loading the whole universe...';
  } else {
    shown = items.map((it) => ({ it, s: score(it.label, q) * 2 + score(it.hay, q) + (score(it.hay, q) ? it.boost : 0) }))
      .filter((x) => x.s > 0).sort((a, b) => b.s - a.s || a.it.label.localeCompare(b.it.label)).slice(0, 12).map((x) => x.it);
    dialog.querySelector('.sr-hint').textContent = shown.length ? shown.length + (shown.length === 12 ? '+' : '') + ' found' : 'Nobody by that name. Yet.';
  }
  active = Math.min(active, Math.max(0, shown.length - 1));
  mount(list, shown.map(row));
  input.setAttribute('aria-activedescendant', shown.length ? 'sr-' + active : '');
}

function move(step) {
  if (!shown.length) return;
  active = (active + step + shown.length) % shown.length;
  dialog.querySelectorAll('[role="option"]').forEach((li, i) => li.setAttribute('aria-selected', String(i === active)));
  dialog.querySelector('#sr-' + active)?.scrollIntoView({ block: 'nearest' });
  dialog.querySelector('input').setAttribute('aria-activedescendant', 'sr-' + active);
}

function build() {
  dialog = document.createElement('dialog');
  dialog.className = 'search-dlg';
  dialog.setAttribute('aria-label', 'Search');
  mount(dialog, html`<div class="sr-box">
    <div class="sr-field"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>
      <input type="search" placeholder="Player, team or page" autocomplete="off" spellcheck="false" role="combobox" aria-expanded="true" aria-controls="sr-list" aria-autocomplete="list" aria-label="Search">
      <button type="button" class="sr-close" data-close>Close</button></div>
    <p class="caption sr-hint" aria-live="polite"></p>
    <ul class="sr-list" id="sr-list" role="listbox" aria-label="Results"></ul>
    <p class="sr-foot"><kbd>&uarr;</kbd><kbd>&darr;</kbd> to pick, <kbd>Enter</kbd> to go, <kbd>Esc</kbd> to bail</p></div>`);
  document.body.append(dialog);
  const input = dialog.querySelector('input');
  input.addEventListener('input', () => { active = 0; render(); });
  input.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowDown') { e.preventDefault(); move(1); }
    if (e.key === 'ArrowUp') { e.preventDefault(); move(-1); }
    if (e.key === 'Enter' && shown[active]) { e.preventDefault(); location.href = shown[active].href; }
  });
  dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });
  dialog.addEventListener('close', () => document.documentElement.classList.remove('sr-lock'));
  loadItems().then((all) => { items = all; render(); }).catch(() => { dialog.querySelector('.sr-hint').textContent = 'Search could not load. Try again in a sec.'; });
}

export function openSearch(text = '') {
  if (!dialog) build();
  const input = dialog.querySelector('input');
  input.value = text;
  active = 0;
  render();
  if (!dialog.open) dialog.showModal();
  document.documentElement.classList.add('sr-lock');
  input.focus();
}
