import { html } from './lib/dom.js?v=f1078e2427';
import { levelBadge, oneDecimal, LEVELS, teamAbbr } from './lib/format.js?v=017155518b';
import { iconUrl } from './me/ui.js?v=08f9c71f49';

export const COUNT_KEYS = ['mpg', 'pts', 'reb', 'oreb', 'dreb', 'ast', 'stl', 'blk', 'tov', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta'];

export function asMode(row, mode) {
  if (!row || mode !== 'tot') return row;
  const out = { ...row };
  for (const key of COUNT_KEYS) if (row[key] != null) out[key] = Math.round(row[key] * (row.gp || 0));
  return out;
}

export function careerTotals(seasons) {
  const rows = seasons.map((s) => asMode(s, 'tot'));
  const sum = (key) => rows.reduce((a, r) => a + (r[key] || 0), 0);
  const out = { season: 'Career', level: null, team: null, gp: sum('gp') };
  for (const key of COUNT_KEYS) out[key] = sum(key);
  out.fg_pct = out.fga ? out.fgm / out.fga : null;
  out.tp_pct = out.tpa ? out.tpm / out.tpa : null;
  out.ft_pct = out.fta ? out.ftm / out.fta : null;
  return out;
}

export const num = (v, mode) => (v == null ? '-' : mode === 'tot' ? Math.round(v).toLocaleString() : oneDecimal(v));
export const pctText = (v) => (v == null ? '-' : (v * 100).toFixed(1) + '%');

export function seasonLabel(row, teams) {
  if (!row || row.season === 'Career') return 'Career';
  return row.season + ' ' + (LEVELS[row.level] || '') + (row.team ? ', ' + (teams[row.team]?.nickname || row.team) : '');
}

export function statControls(seasons, teams, sel, mode) {
  return html`<div class="stat-ctl" role="group" aria-label="Stat view">
    <label class="stat-pick"><span class="sr-only">Season</span>
      <select id="season-pick">${seasons.map((s, i) => html`<option value="${i}" ${String(sel) === String(i) ? 'selected' : ''}>${seasonLabel(s, teams)}</option>`).reverse()}
        ${seasons.length > 1 ? html`<option value="career" ${sel === 'career' ? 'selected' : ''}>Career</option>` : ''}</select></label>
    <div class="seg" role="radiogroup" aria-label="Per game or totals" id="stat-mode">
      <button type="button" role="radio" data-mode="pg" aria-checked="${mode === 'pg'}">Per game</button>
      <button type="button" role="radio" data-mode="tot" aria-checked="${mode === 'tot'}">Totals</button>
    </div>
  </div>`;
}

const BEST = [
  { key: 'pts', label: 'Points', icon: 'flame' },
  { key: 'reb', label: 'Rebounds', icon: 'board' },
  { key: 'ast', label: 'Assists', icon: 'pass' },
  { key: 'stl', label: 'Steals', icon: 'steal' },
  { key: 'blk', label: 'Blocks', icon: 'block' },
  { key: 'tpm', label: 'Threes', icon: 'three' },
  { key: 'fg_pct', label: 'FG%', icon: 'target', pct: true, min: 'fga' },
  { key: 'mpg', label: 'Minutes', icon: 'battery' },
];

const shortSeason = (s) => "'" + String(s.season).slice(-2);
const IN_HEADLINE = new Set(['pts', 'reb', 'ast', 'fg_pct']);

export function bestsHtml(seasons, sel, mode, teams) {
  if (!seasons.length) return '';
  const rows = seasons.map((s) => asMode(s, mode));
  const picked = sel === 'career' ? null : rows[sel];
  const cards = BEST.filter((b) => !picked || !IN_HEADLINE.has(b.key)).map((b) => {
    const pool = rows.filter((r) => r[b.key] != null && (!b.min || (seasons[rows.indexOf(r)][b.min] || 0) >= 1));
    if (!pool.length) return '';
    const top = pool.reduce((a, r) => (r[b.key] > a[b.key] ? r : a));
    const fmt = (v) => (b.pct ? pctText(v) : num(v, mode));
    if (!picked) {
      return html`<li class="best lv-${top.level}"><span class="best-ic"><img src="${iconUrl(b.icon)}" alt="" width="20" height="20"></span>
        <span class="best-label">${b.label}</span><b class="best-val num">${fmt(top[b.key])}</b>
        <span class="best-when">${top.season} ${levelBadge(top.level)} ${top.team ? teamAbbr(teams, top.team) : ''}</span></li>`;
    }
    const v = picked[b.key];
    const rank = pool.filter((r) => r[b.key] > v).length + 1;
    const high = v != null && rank === 1 && pool.length > 1;
    return html`<li class="best lv-${picked.level} ${high ? 'is-high' : ''}"><span class="best-ic"><img src="${iconUrl(b.icon)}" alt="" width="20" height="20"></span>
      <span class="best-label">${b.label}</span><b class="best-val num">${fmt(v)}</b>
      <span class="best-when">${v == null || pool.length < 2 ? '' : high ? html`<span class="best-flag">Career high</span>` : html`Best ${fmt(top[b.key])} in ${shortSeason(top)}`}</span></li>`;
  });
  const title = picked ? (seasons.length > 1 ? 'More this season, vs career best' : 'More this season') : 'Career highs';
  const note = picked ? (mode === 'tot' ? 'Season totals' : 'Season average') + ', ' + seasonLabel(seasons[sel], teams) : (mode === 'tot' ? 'Best season totals' : 'Best season averages');
  return html`<div class="panel-title"><h2 id="h-best">${title}</h2><span class="muted">${note}</span></div><ul class="bests">${cards}</ul>`;
}

const KINDS = [
  { id: 'mvp', test: /mvp|most valuable/i, icon: 'crown', tier: 0 },
  { id: 'champ', test: /champ|title|ring/i, icon: 'trophy', tier: 0 },
  { id: 'allstar', test: /all-?star/i, icon: 'star', tier: 1 },
  { id: 'team', test: /^all|all-american|first team|second team|third team/i, icon: 'shield', tier: 2 },
  { id: 'leader', test: /leader|scoring title/i, icon: 'target', tier: 2 },
  { id: 'special', test: /rookie|defensive|sixth|improved|clutch/i, icon: 'heart', tier: 2 },
  { id: 'week', test: /of the (week|month)/i, icon: 'bolt', tier: 3 },
];
const LEADER_ICON = [[/point|scor/i, 'flame'], [/rebound|board/i, 'board'], [/assist/i, 'pass'], [/steal/i, 'steal'], [/block/i, 'block'], [/three|3/i, 'three']];

function kindOf(name) {
  const k = KINDS.find((x) => x.test.test(name)) || { id: 'other', icon: 'gift', tier: 2 };
  if (k.id !== 'leader') return k;
  return { ...k, icon: LEADER_ICON.find(([re]) => re.test(name))?.[1] || k.icon };
}

function cleanName(name) {
  return String(name).replace(/\s*x\s*\d+$/i, '').replace(/^\d+x\s+/i, '').trim();
}

export function trophyCase(awards) {
  if (!awards?.length) return html`<p class="muted">No hardware yet. Give it time.</p>`;
  const groups = new Map();
  for (const a of awards) {
    const name = cleanName(a.name);
    const g = groups.get(name) || { name, seasons: [], ...kindOf(name) };
    g.seasons.push(a.season);
    groups.set(name, g);
  }
  const list = [...groups.values()].sort((a, b) => a.tier - b.tier || b.seasons.length - a.seasons.length || a.name.localeCompare(b.name));
  const years = (s) => {
    const u = [...new Set(s)].sort((a, b) => a - b);
    return u.length > 4 ? u[0] + ' to ' + u[u.length - 1] : u.join(', ');
  };
  return html`<ul class="awards">${list.map((g) => html`<li class="award k-${g.id}">
    <span class="aw-ic"><img src="${iconUrl(g.icon)}" alt="" width="24" height="24"></span>
    <span class="aw-txt"><b>${g.name}</b><small>${years(g.seasons)}</small></span>
    ${g.seasons.length > 1 ? html`<span class="aw-n" aria-label="${g.seasons.length} times">${g.seasons.length}x</span>` : ''}
  </li>`)}</ul>`;
}
