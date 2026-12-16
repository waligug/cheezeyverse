export const SUM_KEYS = ['min', 'pts', 'reb', 'oreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta', 'tm_min', 'tm_fga', 'tm_fta', 'tm_tov'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export function decode(block) {
  if (!block?.cols || !block.rows?.length) return [];
  const cols = block.cols;
  return block.rows.map((r) => {
    const o = {};
    for (let i = 0; i < cols.length; i++) o[cols[i]] = r[i];
    return o;
  });
}

export const GMSC_HINT = 'GmSc is game score: a whole night in one number. 10 is solid, 20 is great.';

const n = (v) => v || 0;

export function trueShooting(s) {
  const d = 2 * (n(s.fga) + 0.44 * n(s.fta));
  return d ? n(s.pts) / d : null;
}

export function effectiveFg(s) {
  return n(s.fga) ? (n(s.fgm) + 0.5 * n(s.tpm)) / s.fga : null;
}

export function gameScore(s) {
  const boards = s.oreb == null ? 0.4 * n(s.reb) : 0.7 * s.oreb + 0.3 * (n(s.reb) - s.oreb);
  return n(s.pts) + 0.4 * n(s.fgm) - 0.7 * n(s.fga) - 0.4 * (n(s.fta) - n(s.ftm)) + boards
    + n(s.stl) + 0.7 * n(s.ast) + 0.7 * n(s.blk) - 0.4 * n(s.pf) - n(s.tov);
}

export function usage(s) {
  const team = n(s.tm_fga) + 0.44 * n(s.tm_fta) + n(s.tm_tov);
  if (!team || !n(s.min) || !n(s.tm_min)) return null;
  return (100 * (n(s.fga) + 0.44 * n(s.fta) + n(s.tov)) * (s.tm_min / 5)) / (s.min * team);
}

export const assistTurnover = (s) => (n(s.tov) ? n(s.ast) / s.tov : null);
export const per36 = (s, key) => (n(s.min) ? (n(s[key]) * 36) / s.min : null);
export const ratio = (a, b) => (b ? a / b : null);

export function sum(games) {
  const out = { gp: games.length, gmsc: 0, w: 0, l: 0 };
  for (const k of SUM_KEYS) out[k] = 0;
  let orebKnown = true;
  for (const g of games) {
    for (const k of SUM_KEYS) out[k] += n(g[k]);
    if (g.oreb == null) orebKnown = false;
    out.gmsc += gameScore(g);
    if (g.tm > g.op) out.w++; else out.l++;
  }
  if (!orebKnown) out.oreb = null;
  return out;
}

export function perGame(t) {
  const gp = t.gp || 1;
  const out = { ...t };
  for (const k of [...SUM_KEYS, 'gmsc']) if (t[k] != null) out[k] = t[k] / gp;
  return out;
}

export function advanced(t) {
  return {
    ts: trueShooting(t), efg: effectiveFg(t), usg: usage(t), astTo: assistTurnover(t),
    gmsc: t.gmsc != null ? t.gmsc / (t.gp || 1) : null,
    tpRate: ratio(n(t.tpa), n(t.fga)), ftRate: ratio(n(t.fta), n(t.fga)),
    fg: ratio(n(t.fgm), n(t.fga)), tp: ratio(n(t.tpm), n(t.tpa)), ft: ratio(n(t.ftm), n(t.fta)),
  };
}

export function seasonAdvanced(row) {
  if (!row) return null;
  const s = { ...row, min: row.mpg };
  return { ts: trueShooting(s), efg: effectiveFg(s), astTo: assistTurnover(s), gmsc: gameScore(s), usg: row.usage ?? null, per: row.per ?? null,
    tpRate: ratio(n(s.tpa), n(s.fga)), ftRate: ratio(n(s.fta), n(s.fga)) };
}

export function monthOf(g) {
  if (!g.date) return null;
  const m = Number(g.date.slice(5, 7));
  return { key: g.date.slice(0, 7), label: MONTHS[m - 1] + ' ' + g.date.slice(0, 4) };
}

export function splitGroups(games) {
  const groups = [];
  const add = (section, label, list) => { if (list.length) groups.push({ section, label, games: list }); };
  add('Where', 'Home', games.filter((g) => g.home));
  add('Where', 'Away', games.filter((g) => !g.home));
  add('Result', 'Wins', games.filter((g) => g.tm > g.op));
  add('Result', 'Losses', games.filter((g) => g.tm <= g.op));
  if (games.some((g) => g.ph === 'p')) {
    add('Stage', 'Regular season', games.filter((g) => g.ph !== 'p'));
    add('Stage', 'Playoffs', games.filter((g) => g.ph === 'p'));
  }
  const months = new Map();
  for (const g of games) {
    const m = monthOf(g);
    if (!m) continue;
    if (!months.has(m.key)) months.set(m.key, { label: m.label, games: [] });
    months.get(m.key).games.push(g);
  }
  for (const m of months.values()) add('Month', m.label, m.games);
  if (games.length > 10) add('Recent', 'Last 10', games.slice(-10));
  if (games.length > 5) add('Recent', 'Last 5', games.slice(-5));
  return groups;
}

export function rolling(values, size = 5) {
  const out = [];
  let acc = 0;
  values.forEach((v, i) => {
    acc += v;
    if (i >= size) acc -= values[i - size];
    out.push(acc / Math.min(i + 1, size));
  });
  return out;
}
