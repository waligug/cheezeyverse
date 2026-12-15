export const LEAGUE_ORDER = ['prep', 'college', 'pro'];
export const TOP = 10;

export const PARTS = {
  career: { key: 'career', label: 'Career', unit: 'Career total in this league' },
  season: { key: 'season_bests', label: 'Season bests', unit: 'Per game, one season' },
  game: { key: 'game_highs', label: 'Single game', unit: 'Best game' },
};

export function leaguesOf(records) {
  const list = Array.isArray(records?.leagues) ? records.leagues : [];
  return [...list].sort((a, b) => rankOf(a.key) - rankOf(b.key));
}

const rankOf = (key) => (LEAGUE_ORDER.includes(key) ? LEAGUE_ORDER.indexOf(key) : 9);

export function defaultLeague(leagues, players = [], asked = '') {
  const keys = leagues.map((l) => l.key);
  if (keys.includes(asked)) return asked;
  const count = {};
  for (const p of players) if (p.friend && keys.includes(p.level)) count[p.level] = (count[p.level] || 0) + 1;
  const best = keys.filter((k) => count[k]).sort((a, b) => count[b] - count[a] || rankOf(a) - rankOf(b))[0];
  return best || (keys.includes('prep') ? 'prep' : keys[0] || '');
}

export function isFriendRow(row, friendIds) {
  return Boolean(row.friend || (row.player_id && friendIds?.has(row.player_id)));
}

export function boardRows(table, { friends = false, friendIds = new Set() } = {}) {
  const rows = table?.rows || [];
  if (!friends) return rows.filter((r) => r.rank <= TOP);
  return rows.filter((r) => isFriendRow(r, friendIds));
}

export function cutLine(table) {
  const top = (table?.rows || []).filter((r) => r.rank <= TOP);
  return top.length >= TOP ? top[top.length - 1].value : null;
}

export function gapText(row, table, part) {
  if (row.rank <= TOP) return 'In the top 10';
  const line = cutLine(table);
  if (line == null) return '';
  const gap = line - row.value;
  if (gap <= 0) return '';
  const amount = part === 'season' ? gap.toFixed(1) : String(Math.round(gap));
  return amount + ' short of the top 10';
}

export function valueText(value, part) {
  if (value == null) return '-';
  return part === 'season' ? Number(value).toFixed(1) : Number(value).toLocaleString();
}

export function seasonRule(rules) {
  if (!rules?.season_games) return '';
  const base = 'A season counts once a player has played 70% of the schedule.';
  if (rules.final || !rules.played) return base + ' This season that is ' + rules.season_games + ' games.';
  return base + ' With ' + rules.played + ' of ' + rules.length + ' games played, it takes ' + rules.season_games + ' so far.';
}

export function featuredRecord(records, players = []) {
  const leagues = leaguesOf(records);
  const key = defaultLeague(leagues, players);
  const league = leagues.find((l) => l.key === key);
  for (const [part, name] of [['season_bests', 'season'], ['career', 'career'], ['game_highs', 'game']]) {
    const table = league?.[part]?.find((t) => t.rows?.length);
    if (table) return { league: key, part: name, label: table.label, row: table.rows[0] };
  }
  return null;
}
