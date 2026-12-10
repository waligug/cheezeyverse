import { html, raw } from './dom.js?v=fe694eb2db';

export const LEVELS = { prep: 'Prep', college: 'College', pro: 'Pro' };

const RATING_LABELS = {
  InsideScoring: 'Inside scoring', JumpShot: 'Jump shot', FtShot: 'Free throws', '3pShot': 'Three-point shot',
  Handling: 'Handling', Passing: 'Passing', Quickness: 'Quickness', PostDefense: 'Post defense',
  PerimeterDefense: 'Perimeter defense', Stealing: 'Stealing', Blocking: 'Blocking', OReb: 'Offensive boards',
  DReb: 'Defensive boards', Jumping: 'Jumping', Strength: 'Strength', Stamina: 'Stamina',
  '3pUsage': 'Three-point usage', Fouling: 'Fouling',
};

export function ratingLabel(key) {
  return RATING_LABELS[key] || key;
}

export function oneDecimal(value) {
  return value == null ? '-' : Number(value).toFixed(1);
}

export function pct(value) {
  if (value == null) return '-';
  return Number(value).toFixed(3).replace(/^0/, '');
}

export function height(inches) {
  if (!inches) return '-';
  return Math.floor(inches / 12) + "'" + (inches % 12) + '"';
}

export function levelBadge(level) {
  return html`<span class="badge lv-${level}">${LEVELS[level] || level}</span>`;
}

export function pixelLevel(level) {
  return html`<span class="level-badge lv-${level}">${(LEVELS[level] || level).toUpperCase()}</span>`;
}

export function teamName(teams, id) {
  const team = teams[id];
  return team ? team.city + ' ' + team.nickname : id;
}

export function teamHref(id, league = '') {
  return 'team.html?team=' + encodeURIComponent(id) + (league ? '&league=' + encodeURIComponent(league) : '');
}

export function teamLink(teams, id, label = null, cls = 'tlink') {
  const team = teams[id];
  if (!team) return label ?? id ?? '';
  return html`<a class="${cls}" href="${teamHref(id, team.league)}">${label ?? team.city + ' ' + team.nickname}</a>`;
}

export function teamAbbr(teams, id, cls = 'tlink') {
  return teamLink(teams, id, teams[id]?.abbrev || id, cls);
}

export function teamCell(teams, id) {
  const team = teams[id];
  if (!team) return raw(id);
  return html`<span class="team-dot" style="background:${team.color}"></span>${teamLink(teams, id)}`;
}

export function playerLink(id, name, friend = false) {
  const label = friend ? html`${name} <span class="badge friend">Friend</span>` : name;
  return id ? html`<a href="player.html?id=${encodeURIComponent(id)}">${label}</a>` : label;
}

export function plural(n, word) {
  return n + ' ' + word + (n === 1 ? '' : 's');
}

export function dateTime(iso) {
  if (!iso) return '-';
  return new Date(iso).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' });
}

export function rankMark(n, cls = 'rank-n') {
  return n <= 3 ? html`<span class="${cls} orb o${n}" style="--o:26px"><b>${n}</b></span>` : html`<span class="${cls}">${n}</span>`;
}

export function ovrTier(v) {
  return v >= 80 ? 'gold' : v >= 70 ? 'silver' : v >= 60 ? 'bronze' : 'plain';
}

export function honor(text) {
  const m = /^(.*\S)\s+x(\d+)$/i.exec(String(text));
  return m ? m[2] + 'x ' + m[1] : String(text);
}

export function money(value) {
  const n = typeof value === 'number' ? value : Number(String(value ?? '').replace(/[^0-9.]/g, ''));
  if (!n) return value ? String(value) : '-';
  return n >= 1e6 ? '$' + (n / 1e6).toFixed(n >= 1e7 ? 1 : 2).replace(/\.?0+$/, '') + 'M' : '$' + Math.round(n / 1e3) + 'K';
}
