export const SOURCES = [
  ['games', 'Games'], ['wins', 'Wins'], ['playoffs', 'Playoffs'], ['awards', 'Awards'],
  ['highlights', 'Highlights'], ['cards', 'Cards'], ['deals', 'Sponsors'], ['decay', 'Drift'], ['other', 'Other'],
];
export const KINDS = [['home', 'Hometown'], ['local', 'Local'], ['national', 'National']];
export const MILESTONES = [250, 1000, 2500, 5000, 10000, 25000, 50000, 100000, 250000, 500000, 1000000];
const PHASE = { preseason: 'Pre', regular: 'Wk', playoff: 'PO', offseason: 'Off' };

export function fanCount(n) {
  const v = Math.round(Number(n) || 0);
  const a = Math.abs(v);
  if (a < 10000) return v.toLocaleString('en-US');
  if (a < 1e6) return (v / 1000).toFixed(a < 100000 ? 1 : 0).replace(/\.0$/, '') + 'K';
  return (v / 1e6).toFixed(2).replace(/\.?0+$/, '') + 'M';
}

export function signedCount(n) {
  const v = Math.round(Number(n) || 0);
  return (v > 0 ? '+' : v < 0 ? '-' : '') + fanCount(Math.abs(v));
}

export function simLabel(row) {
  const short = "'" + String(row.season ?? '').slice(-2);
  return short + ' ' + (PHASE[row.kind] || 'Sim') + (row.kind === 'offseason' ? '' : ' ' + (row.number ?? ''));
}

export function gainOf(row) {
  return Object.values(row.sources || {}).reduce((sum, v) => sum + (Number(v) || 0), 0);
}

export function growthPoints(log) {
  const rows = [...(log || [])].sort((a, b) => a.sim_id - b.sim_id);
  return rows.map((row, i) => ({
    label: simLabel(row),
    tick: i === 0 || rows[i - 1].season !== row.season ? "'" + String(row.season).slice(-2) : '',
    value: row.total, level: row.level, mark: (row.moments || []).length > 0 && gainOf(row) > 0, row,
  }));
}

export function sourceRows(log, count = 12) {
  return [...(log || [])].sort((a, b) => a.sim_id - b.sim_id).slice(-count)
    .map((row) => ({ label: simLabel(row), values: { ...row.sources }, row }));
}

export function careerSources(log) {
  const out = {};
  for (const row of log || []) {
    for (const [k, v] of Object.entries(row.sources || {})) out[k] = (out[k] || 0) + (Number(v) || 0);
  }
  return SOURCES.filter(([k]) => out[k]).map(([key, label]) => ({ key, label, value: out[key] }));
}

export function normalSplit(split, total) {
  const raw = KINDS.map(([k]) => Math.max(0, Number(split?.[k]) || 0));
  const sum = raw.reduce((a, b) => a + b, 0);
  const want = Math.max(0, Math.round(Number(total) || 0));
  if (!sum) return { home: 0, local: want, national: 0 };
  if (sum === want) return Object.fromEntries(KINDS.map(([k], i) => [k, raw[i]]));
  const scaled = raw.map((v) => Math.floor((v * want) / sum));
  let left = want - scaled.reduce((a, b) => a + b, 0);
  const order = raw.map((v, i) => [((v * want) / sum) - scaled[i], i]).sort((a, b) => b[0] - a[0]);
  for (const [, i] of order) { if (left <= 0) break; scaled[i] += 1; left -= 1; }
  return Object.fromEntries(KINDS.map(([k], i) => [k, scaled[i]]));
}

export function nextMilestone(fans) {
  const n = Number(fans) || 0;
  const next = MILESTONES.find((m) => m > n);
  const prev = [...MILESTONES].reverse().find((m) => m <= n) || 0;
  return next ? { next, prev, pct: Math.round(((n - prev) / (next - prev)) * 100) } : null;
}

export function bestMoments(log, count = 6) {
  return (log || []).filter((row) => (row.moments || []).length && gainOf(row) > 0)
    .map((row) => ({ text: row.moments.join('. '), label: simLabel(row), level: row.level, gain: gainOf(row), sim_id: row.sim_id }))
    .sort((a, b) => (b.gain - a.gain) || (b.sim_id - a.sim_id)).slice(0, count);
}

export function topMarks(points, count = 8) {
  const keep = new Set(points.filter((p) => p.mark).sort((a, b) => gainOf(b.row || {}) - gainOf(a.row || {})).slice(0, count));
  return points.map((p) => (p.mark && !keep.has(p) ? { ...p, mark: false } : p));
}

export function stateOf(hometown) {
  const m = /([A-Za-z]{2})\s*$/.exec(String(hometown || '').trim());
  return m ? m[1].toUpperCase() : null;
}

export function leaderboard(rows, level = 'all') {
  return (rows || []).filter((r) => level === 'all' || r.level === level)
    .sort((a, b) => (b.fans - a.fans) || String(a.public_id).localeCompare(String(b.public_id)))
    .map((r, i) => ({ ...r, rank: i + 1 }));
}

export function seasonGain(log, season) {
  const rows = (log || []).filter((r) => r.season === season);
  return rows.reduce((sum, r) => sum + gainOf(r), 0);
}

export function dealProgress(deal) {
  const sims = Number(deal.sims) || 0;
  const left = Math.max(0, Number(deal.sims_left) || 0);
  return { done: sims - left, sims, pct: sims ? Math.round(((sims - left) / sims) * 100) : 0 };
}

export function thinPoints(points, max = 40) {
  if (points.length <= max) return points;
  const keep = new Set([0, points.length - 1]);
  points.forEach((p, i) => {
    if (i && points[i - 1].level !== p.level) { keep.add(i - 1); keep.add(i); }
  });
  const marks = points.map((p, i) => [p, i]).filter(([p]) => p.mark).sort((a, b) => gainOf(b[0].row || {}) - gainOf(a[0].row || {}));
  for (const [, i] of marks) { if (keep.size >= max * 0.6) break; keep.add(i); }
  const step = (points.length - 1) / Math.max(1, max - keep.size);
  for (let x = 0; keep.size < max && x < points.length; x += step) keep.add(Math.round(x));
  const out = [...keep].filter((i) => i >= 0 && i < points.length).sort((a, b) => a - b).map((i) => points[i]);
  return out.map((p, i) => ({ ...p, tick: i === 0 || out[i - 1].row?.season !== p.row?.season ? "'" + String(p.row?.season ?? '').slice(-2) : '' }));
}
