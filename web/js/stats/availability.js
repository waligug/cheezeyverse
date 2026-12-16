// Which file feeds each Stats view, and how to tell "nothing yet" from "not posted" from "broken".
export const VIEW_FILES = {
  players: 'stats', leaders: 'stats', standings: 'standings', schedule: 'schedule', teams: 'leaders', rosters: 'rosters',
  weekly: 'awards', moves: 'transactions', pstand: 'standings', playoffs: 'champions', awards: 'awards', champs: 'champions',
};

const ROWS = {
  players: (d) => d.rows, leaders: (d) => d.rows, standings: (d) => d.teams, pstand: (d) => d.teams, schedule: (d) => d.games,
  teams: (d) => d.team_categories, rosters: (d) => d.teams, moves: (d) => d.transactions, awards: (d) => d.season_awards,
  weekly: (d) => (Array.isArray(d.weekly) ? d.weekly.flatMap((w) => w.rows || []) : undefined),
  playoffs: (d) => d.playoffs?.rounds, champs: (d) => d.champions,
};

const NOUN = {
  players: 'player', leaders: 'player', standings: 'team', pstand: 'team', schedule: 'game', teams: 'board', rosters: 'team',
  moves: 'move', awards: 'award', weekly: 'pick', playoffs: 'round', champs: 'season',
};

/** One of: loading, ready, empty (file says there is nothing), unpublished (no file or no section), failed. */
export function viewState(view, result) {
  if (!result) return { state: 'loading', count: 0 };
  if (result.error) return { state: result.error.status === 404 ? 'unpublished' : 'failed', count: 0 };
  const data = result.data;
  const rows = data && typeof data === 'object' ? ROWS[view]?.(data) : undefined;
  if (!Array.isArray(rows)) return { state: 'unpublished', count: 0 };
  return { state: rows.length ? 'ready' : 'empty', count: rows.length };
}

export function statusText(view, { state, count }) {
  if (state === 'ready') {
    const noun = NOUN[view] || 'row';
    return count + ' ' + (count === 1 ? noun : noun + 's');
  }
  return { loading: 'Checking', empty: 'Nothing yet', unpublished: 'Not posted yet', failed: 'Did not load' }[state] || '';
}

export function settle(promise) {
  return promise.then((data) => ({ data }), (error) => ({ error: error || { status: 0 } }));
}

const PRESEASON = 'after the first night of games';

/** Copy for a file that loaded but has nothing in it. Day-aware so day 38 never says games have not started. */
export function emptyCopy(view, { day = 0, phase = '' } = {}) {
  const early = !day || phase === 'preseason';
  const later = 'Nothing has been posted here yet. It usually fills in with the next nightly sim.';
  const copy = {
    players: ['No stat lines yet', early ? 'Player stats show up ' + PRESEASON + '.' : later],
    leaders: ['No leaders yet', early ? 'Leader boards show up ' + PRESEASON + '.' : later],
    standings: ['No standings yet', early ? 'Standings show up ' + PRESEASON + '.' : later],
    pstand: ['No playoff race yet', early ? 'The race starts ' + PRESEASON + '.' : later],
    schedule: ['No games scheduled', 'The schedule for this league is empty right now.'],
    teams: ['No team boards yet', early ? 'Team stats show up ' + PRESEASON + '.' : later],
    rosters: ['No rosters yet', 'Rosters show up once teams are set.'],
    weekly: ['No player of the week yet', day && day < 7 ? 'The first one is picked after week one.' : 'No weekly picks have been posted for this league yet.'],
    moves: ['No moves yet', 'Nobody has been signed, cut or traded this season. Quiet front offices.'],
    awards: ['No season awards yet', phase === 'regular' || early ? 'Awards are handed out when the regular season ends.' : later],
    playoffs: ['No bracket yet', 'The bracket fills in when the playoffs start.'],
    champs: ['No champions yet', 'No banner has gone up in this league yet.'],
  };
  return copy[view] || ['Nothing here yet', later];
}
