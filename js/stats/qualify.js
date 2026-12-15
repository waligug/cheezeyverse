const FLOORS = {
  pro: { fga: 8, tpa: 3, fta: 2 },
  college: { fga: 5.5, tpa: 2, fta: 1.5 },
  prep: { fga: 4.5, tpa: 1.5, fta: 1.2 },
};

export function qualifyRules(stats) {
  if (stats?.qualify) return stats.qualify;
  const games = stats?.team_games || 0;
  const floors = FLOORS[stats?.league] || FLOORS.pro;
  const out = { games: Math.max(1, Math.ceil(games * 0.5)), team_games: games };
  for (const [key, rate] of Object.entries(floors)) out[key] = Math.max(1, Math.ceil(rate * games));
  return out;
}

export function qualifies(player, rules, attempts = null) {
  return player.gp >= rules.games && (!attempts || (player[attempts] || 0) >= (rules[attempts] || 0));
}

export function ruleText(rules, attempts = null) {
  const shots = { fga: 'shots', tpa: 'threes', fta: 'free throws' }[attempts];
  return rules.games + '+ games' + (shots ? ' and ' + rules[attempts] + '+ ' + shots : '');
}
