import { overall } from '../lib/players.js?v=02201e2d97';

const SEEN_KEY = 'cv_recap_seen_';

const PAY_WORDS = {
  sim_pay: 'Showing up', challenge: 'Weekly challenge', coach_ask: "Coach's ask", summer: 'Summer', double_double: 'Double-double', triple_double: 'Triple-double',
  player_of_week: 'Player of the Week', career_high_points: 'Career high', card: 'Choice card', workload: 'Heavy minutes',
  brand_deal: 'Sponsor pay', brand_bonus: 'Sponsor bonus', award: 'Award', title: 'Title run', fans: 'Fan milestone',
  prestige: 'School prestige', move: 'Move', move_request: 'Move request', sim: 'Sim pay', offseason: 'Offseason',
};
const SIM_WORDS = { preseason: 'Preseason', regular: 'Regular season', playoff: 'Playoffs', offseason: 'Offseason' };

export function payWord(reason) {
  const key = String(reason || '').split(':')[0];
  return PAY_WORDS[key] || key.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
}

export function simTitle(sim) {
  if (!sim) return '';
  if (sim.kind === 'offseason') return 'The offseason';
  if (sim.kind === 'playoff') return 'Playoffs, round ' + (sim.number || 1);
  if (sim.kind === 'preseason') return 'Preseason';
  return 'Sim ' + (sim.number || 1);
}

export function simKicker(sim) {
  const days = Object.values(sim?.summary?.days || {});
  const most = days.length ? Math.max(...days) : 0;
  return [SIM_WORDS[sim?.kind] || '', most ? most + ' days' : ''].filter(Boolean).join(' · ');
}

export function logRows(log) {
  if (!log?.rows?.length) return [];
  const at = Object.fromEntries(log.cols.map((c, i) => [c, i]));
  return log.rows.map((r) => Object.fromEntries(log.cols.map((c) => [c, r[at[c]]])));
}

function benchRow(g, team) {
  const home = g.home === team;
  return { g: g.id, day: g.day, opp: home ? g.away : g.home, home: home ? 1 : 0,
    tm: home ? g.home_score : g.away_score, op: home ? g.away_score : g.home_score, min: 0, pts: 0, reb: 0, ast: 0 };
}

export function gamesFor(log, days, schedule, team, back = 0) {
  if (!days) return [];
  const rows = logRows(log).filter((r) => r.ph === 'r' || r.ph === 'p');
  const games = (schedule?.games || []).filter((g) => g.status === 'final' && ['regular', 'playoffs'].includes(g.phase));
  if (!games.length) {
    if (!rows.length) return [];
    const end = Math.max(...rows.map((r) => Number(r.day) || 0)) - days * back;
    return rows.filter((r) => Number(r.day) > end - days && Number(r.day) <= end).sort((a, b) => a.day - b.day);
  }
  const end = Math.max(...games.map((g) => g.day)) - days * back;
  const byId = Object.fromEntries(rows.map((r) => [r.g, r]));
  return games.filter((g) => g.day > end - days && g.day <= end && (byId[g.id] || g.home === team || g.away === team))
    .map((g) => byId[g.id] || benchRow(g, team)).sort((a, b) => a.day - b.day);
}

const onFloor = (r) => (r.played != null ? Boolean(r.played)
  : Number(r.min) > 0 || ['pts', 'reb', 'ast', 'stl', 'blk', 'fga', 'fta', 'tov', 'pf'].some((k) => Number(r[k]) > 0));

function gameSummary(rows) {
  const played = rows.filter(onFloor);
  if (!rows.length) return null;
  const sum = (k) => played.reduce((s, r) => s + (Number(r[k]) || 0), 0);
  const avg = (k) => (played.length ? Math.round((sum(k) / played.length) * 10) / 10 : 0);
  const score = (r) => Number(r.pts) + Number(r.reb) * 0.7 + Number(r.ast) * 0.8;
  const best = played.length ? [...played].sort((a, b) => score(b) - score(a) || b.day - a.day)[0] : null;
  const wins = rows.filter((r) => Number(r.tm) > Number(r.op)).length;
  return {
    games: rows.length, played: played.length, wins, losses: rows.length - wins,
    avg: { pts: avg('pts'), reb: avg('reb'), ast: avg('ast'), min: avg('min') },
    best: best && { pts: best.pts, reb: best.reb, ast: best.ast, opp: best.opp, home: Boolean(best.home), won: Number(best.tm) > Number(best.op), tm: best.tm, op: best.op },
    bars: rows.map((r) => ({ pts: Number(r.pts) || 0, won: Number(r.tm) > Number(r.op), dnp: !onFloor(r), opp: r.opp })),
  };
}

export function ratingMoves(now, prev) {
  if (!now || !prev || !Object.keys(prev).length) return { moves: [], ovr: 0 };
  const moves = Object.keys(now).filter((k) => !['3pUsage', 'Fouling'].includes(k) && prev[k] != null && Number(now[k]) !== Number(prev[k]))
    .map((k) => ({ key: k, diff: Number(now[k]) - Number(prev[k]), value: Number(now[k]) }))
    .sort((a, b) => b.diff - a.diff);
  return { moves, ovr: (overall(now) ?? 0) - (overall(prev) ?? 0) };
}

export function fanGain(rows, simId) {
  const sorted = [...(rows || [])].sort((a, b) => b.sim_id - a.sim_id);
  if (!sorted.length || sorted[0].sim_id !== simId) return null;
  const top = sorted[0];
  const parts = Object.values(top.sources || {}).map(Number).filter(Number.isFinite);
  const before = sorted[1]?.total;
  const gain = parts.length ? parts.reduce((s, v) => s + v, 0) : before == null ? null : Number(top.total) - Number(before);
  if (gain == null) return null;
  const first = (top.moments || [])[0];
  return { gain, total: Number(top.total), moment: (typeof first === 'object' ? first?.text : first) || null };
}

export function buildRecap({ me, publicPlayer, schedule, fanRows, prevRatings }) {
  const sim = me?.last_sim;
  if (!sim?.id) return null;
  const level = publicPlayer?.level || me.player.level;
  const log = publicPlayer?.game_log;
  const current = log && log.season === sim.season && log.level === level ? log : null;
  const sched = schedule && schedule.season === sim.season && schedule.league === level ? schedule : null;
  const days = sim.kind === 'offseason' ? 0 : Number(sim.summary?.days?.[level] || 0);
  const paid = (me.ledger || []).filter((l) => l.sim_id === sim.id && l.delta);
  const since = sim.started_at ? new Date(sim.started_at).getTime() - 3600e3 : 0;
  const cards = (me.recent_cards || []).filter((d) => d.result && d.resolved_at && new Date(d.resolved_at).getTime() >= since);
  return {
    simId: sim.id,
    title: simTitle(sim),
    kicker: simKicker(sim),
    games: publicPlayer ? gameSummary(gamesFor(current, days, sched, publicPlayer.team || me.player.team)) : null,
    ratings: ratingMoves(me.player.ratings, prevRatings || me.player.ratings_prev),
    points: { total: paid.reduce((s, l) => s + l.delta, 0), rows: paid.map((l) => ({ label: payWord(l.reason), delta: l.delta })) },
    fans: fanGain(fanRows, sim.id),
    cards,
  };
}

export function hasNews(recap) {
  if (!recap) return false;
  return Boolean(recap.games?.games || recap.ratings.moves.length || recap.points.rows.length || recap.fans?.gain || recap.cards.length);
}

export function seenKey(playerId) {
  return SEEN_KEY + playerId;
}

export function shouldShow(seen, simId, fresh) {
  if (!simId) return false;
  if (seen === simId + ':full') return false;
  if (seen === simId + ':part') return fresh;
  return true;
}

// Storage can be blocked (private mode, strict cookie settings). Then the recap just counts as not seen.
export function readSeen(playerId) {
  try { return globalThis.localStorage?.getItem(seenKey(playerId)) ?? null; } catch { return null; }
}

export function writeSeen(playerId, value) {
  try { globalThis.localStorage?.setItem(seenKey(playerId), value); } catch { /* storage blocked */ }
}

export function seenValue(simId, fresh) {
  return simId + (fresh ? ':full' : ':part');
}
