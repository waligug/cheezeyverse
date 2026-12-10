import { getJson } from '../lib/data.js?v=852d1f1cae';
import { html } from '../lib/dom.js?v=fe694eb2db';
import { LEVELS, honor, oneDecimal, playerLink, teamLink } from '../lib/format.js?v=33de6c4aba';

export async function loadHistory(index, teamId) {
  const [draft, records, players] = await Promise.all([
    getJson('draft.json').catch(() => null),
    getJson('records.json').catch(() => null),
    Promise.all(index.players.map((p) => getJson('players/' + p.id + '.json').catch(() => null))),
  ]);
  const mine = players.filter(Boolean).filter((p) => p.team === teamId || (p.path || []).some((s) => s.team === teamId) || (p.seasons || []).some((s) => s.team === teamId));
  return { draft, records, players: mine };
}

function seasonTable(data, team, level, roster, season) {
  const bySeason = new Map();
  const add = (yr, who, row) => {
    if (!bySeason.has(yr)) bySeason.set(yr, []);
    bySeason.get(yr).push({ ...who, pts: row.pts, reb: row.reb, ast: row.ast });
  };
  for (const p of data.players) {
    for (const s of p.seasons || []) {
      if (s.team === team.id && (!s.level || s.level === level) && s.season !== season && s.gp) add(s.season, { id: p.id, name: p.name, friend: p.friend }, s);
    }
  }
  const now = roster.filter((r) => r.gp);
  if (now.length) bySeason.set(season, now.map((r) => ({ id: r.id, name: r.name, friend: r.friend, pts: r.ppg, reb: r.rpg, ast: r.apg })));
  if (!bySeason.size) return '';
  const best = (list, key) => list.reduce((a, b) => ((b[key] || 0) > (a[key] || 0) ? b : a));
  const cell = (list, key) => {
    const b = best(list, key);
    return html`<td class="left">${playerLink(b.id, b.name)}</td><td class="strong">${oneDecimal(b[key])}</td>`;
  };
  const years = [...bySeason.keys()].sort((a, b) => b - a);
  return html`<p class="adv-sub">Season by season</p>
    <div class="table-wrap th-hist"><table class="data"><caption class="sr-only">${team.nickname} leaders by season</caption>
      <thead><tr><th scope="col" class="left">Season</th><th scope="col" class="left">Top scorer</th><th scope="col">PTS</th><th scope="col" class="left">Boards</th><th scope="col">REB</th><th scope="col" class="left">Dimes</th><th scope="col">AST</th></tr></thead>
      <tbody>${years.map((y) => html`<tr><td class="left strong">${y}${y === season ? ' (now)' : ''}</td>${cell(bySeason.get(y), 'pts')}${cell(bySeason.get(y), 'reb')}${cell(bySeason.get(y), 'ast')}</tr>`)}</tbody></table></div>
    <p class="chart-hint">Past seasons only count players with their own page.</p>`;
}

function alumni(data, team, teams) {
  const gone = data.players.filter((p) => p.team !== team.id);
  if (!gone.length) return '';
  return html`<p class="adv-sub">Played here, moved on</p>
    <ul class="th-chips">${gone.map((p) => html`<li>${playerLink(p.id, p.name, p.friend)} <span class="muted">now ${p.team ? teamLink(teams, p.team) : 'retired'}${p.level ? ', ' + LEVELS[p.level] : ''}</span></li>`)}</ul>`;
}

function draftDay(draft, team, level, teams) {
  if (!draft) return '';
  const id = team.id;
  const groups = [];
  const name = (r) => playerLink(r.player_id, r.name);
  if (level === 'pro') {
    const picks = (draft.results || []).filter((r) => r.team === id);
    if (picks.length) groups.push(['Draft picks, season ' + (draft.results_season || draft.season), picks.map((r) => html`<li><b class="num">R${r.round} #${r.pick}</b> ${name(r)} <span class="muted">${r.pos}, from ${teamLink(teams, r.from)}</span></li>`)]);
  }
  if (level === 'college') {
    const signed = (draft.signing_day || []).filter((r) => r.to === id);
    const sent = (draft.results || []).filter((r) => r.from === id);
    const board = (draft.big_board || []).filter((r) => r.from === id);
    if (signed.length) groups.push(['Signed on signing day', signed.map((r) => html`<li>${name(r)} <span class="muted">${r.pos}, from ${teamLink(teams, r.from)}${r.stars ? ', ' + r.stars + ' stars' : ''}</span></li>`)]);
    if (board.length) groups.push(['On the big board', board.map((r) => html`<li><b class="num">#${r.rank}</b> ${name(r)} <span class="muted">${r.pos}, grade ${r.grade}</span></li>`)]);
    if (sent.length) groups.push(['Sent to the pros', sent.map((r) => html`<li>${name(r)} <span class="muted">pick ${r.pick} to ${teamLink(teams, r.team)}</span></li>`)]);
  }
  if (level === 'prep') {
    const out = (draft.signing_day || []).filter((r) => r.from === id);
    if (out.length) groups.push(['Seniors who signed', out.map((r) => html`<li>${name(r)} <span class="muted">${r.pos}, to ${teamLink(teams, r.to)}</span></li>`)]);
  }
  return groups.map(([title, items]) => html`<p class="adv-sub">${title}</p><ul class="th-chips">${items}</ul>`);
}

function legends(records, team) {
  const hof = (records?.hall_of_fame || []).filter((m) => (m.teams || []).includes(team.id));
  if (!hof.length) return '';
  return html`<p class="adv-sub">Hall of Famers who played here</p>
    <ul class="th-chips">${hof.map((m) => html`<li>${playerLink(m.player_id, m.name)} <span class="muted">Class of ${m.class}${m.honors?.length ? ', ' + honor(m.honors[0]) : ''}</span></li>`)}</ul>`;
}

export function historyHtml(data, team, level, teams, roster, season) {
  if (!data) return html`<p class="muted">Could not load the history. Try again in a minute.</p>`;
  const parts = [seasonTable(data, team, level, roster, season), legends(data.records, team), draftDay(data.draft, team, level, teams), alumni(data, team, teams)];
  const any = parts.some((p) => (Array.isArray(p) ? p.length : p));
  return any ? html`${parts}` : html`<p class="muted">No history yet. Check back after a season or two.</p>`;
}
