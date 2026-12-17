import assert from 'node:assert/strict';
import { boxIds, lastGameText, markBoxes, markMissed, openGame, recentHtml, shortDate } from './recent.js';

const cols = ['g', 'day', 'date', 'ph', 'opp', 'home', 'tm', 'op', 'min', 'pts', 'reb', 'oreb', 'ast', 'stl', 'blk', 'tov', 'pf', 'fgm', 'fga', 'tpm', 'tpa', 'ftm', 'fta'];
const game = (day, opp, home, tm, op, pts) => ['g_' + day, day, '2027-11-0' + (day % 9 + 1), 'r', opp, home, tm, op, 30, pts, 5, 1, 3, 1, 0, 2, 2, 10, 15, 0, 4, 8, 9];
const player = (n) => ({
  id: 'p_1', name: 'Test', game_highs: { pts: { v: 28, g: 'g_' + (n + 9), season: 2028, level: 'prep' } },
  depth: { role_name: 'Starter', spot: 'No. 1 in minutes', mpg: 33.3 },
  game_log: { season: 2028, level: 'prep', cols, rows: Array.from({ length: n }, (_, i) => game(10 + i, i % 2 ? 'LOU' : 'WET', i % 2, 90 - i, 70 + i, i === n - 1 ? 28 : 10 + i)) },
});
const teams = { WET: { city: 'Wetaskiwin', nickname: 'Dealers' }, LOU: { city: 'Louisville', nickname: 'Sluggers' } };
const text = (v) => (v && typeof v === 'object' ? Object.getOwnPropertySymbols(v).map((s) => v[s]).join('') : String(v));

{
  const g = { tm: 98, op: 67, home: 1, opp: 'WET', min: 30, pts: 28, reb: 5, ast: 3 };
  assert.equal(lastGameText(g), 'W 98-67 vs WET, 30 min, 28 pts, 5 reb, 3 ast');
  assert.equal(lastGameText({ ...g, tm: 60, home: 0 }), 'L 60-67 at WET, 30 min, 28 pts, 5 reb, 3 ast');
  assert.equal(shortDate({ date: '2027-11-07' }), 'Nov 7');
  assert.equal(shortDate({ day: 12 }), 'Day 12');
}

{
  const out = text(recentHtml(player(8), teams, 17));
  assert.match(out, /Last game/);
  assert.match(out, /data-href="leagues\.html\?league=prep&amp;game=g_17"/, 'strip knows its box score');
  assert.doesNotMatch(out, /lg-strip[^>]* href=/, 'strip is not a link until the box is known to exist');
  assert.match(out, /<a href="leagues\.html\?league=prep&amp;game=g_12" data-box-g="g_12" hidden>Box score<\/a>/, 'row Box links start hidden');
  assert.match(out, /<b>28<\/b><small>PTS<\/small>/);
  assert.match(out, /gl-n hi/, 'career high is marked');
  assert.equal((out.match(/<li hidden>/g) || []).length, 7 - 3, 'only three earlier games show until Show all');
  assert.match(out, /Show all 8 games/);
  assert.doesNotMatch(out, /Did not play/);
  assert.match(out, /<b>Starter<\/b>, no\. 1 in minutes/);
}

{
  const out = text(recentHtml(player(8), teams, 20));
  assert.match(out, /Did not play in the last sim \(day 20\)/);
  assert.match(out, /<p class="lg-note" data-missed="20" hidden>/, 'the note waits for the schedule before it shows');
}

{
  assert.equal(recentHtml({ game_log: null }, teams, 1), '');
  const one = text(recentHtml(player(1), teams, 10));
  assert.doesNotMatch(one, /Games before that/);
  assert.doesNotMatch(one, /log-chart/);
}

{
  const out = text(recentHtml({ recent_games: [{ result: 'W', opp: 'WET', day: 38, line: '28 pts, 5 reb, 3 ast' }, { result: 'L', opp: 'LOU', day: 37, line: '9 pts' }] }, teams, 38));
  assert.match(out, /Last game/);
  assert.match(out, /vs Wetaskiwin Dealers/);
  assert.match(out, /28 pts, 5 reb, 3 ast/);
  assert.match(out, /Games before that/);
}

console.log('recent tests passed');

{
  const out = text(recentHtml(player(8), teams, 17));
  assert.match(out, /<details class="gl-row" data-g="g_12">/, 'rows carry their game id');
  const clicks = [];
  const row = (g, hidden) => ({ dataset: { g }, parentElement: { hidden }, open: false, cls: [], classList: { add(c) { row.last = c; } } });
  const rows = [row('g_16', false), row('g_11', true)];
  const root = {
    querySelectorAll: (sel) => (sel.startsWith('.lg-strip') ? [{ dataset: { boxG: 'g_17' } }] : rows),
    querySelector: (sel) => (sel.startsWith('#gl-all') ? { click: () => clicks.push('all') } : sel === '.recent' ? { recent: true } : null),
  };
  assert.equal(openGame(root, 'g_16'), rows[0]);
  assert.equal(rows[0].open, true);
  assert.deepEqual(clicks, [], 'a row already showing needs no Show all');
  assert.equal(openGame(root, 'g_11'), rows[1]);
  assert.equal(rows[1].open, true);
  assert.deepEqual(clicks, ['all'], 'a hidden row opens the full list first');
  assert.deepEqual(openGame(root, 'g_17'), { recent: true }, 'the last game lives in the strip, so the panel is the target');
  assert.equal(openGame(root, 'g_99'), null);
  assert.equal(openGame(root, ''), null);
}

{
  const attrs = {};
  const go = { textContent: 'Box score', classList: { on: new Set(['is-wait']), remove(c) { this.on.delete(c); }, toggle(c, v) { if (v) this.on.add(c); else this.on.delete(c); } } };
  const strip = (g) => ({ dataset: { boxG: g, href: 'leagues.html?game=' + g }, classList: { contains: (c) => c === 'lg-strip' }, setAttribute: (k, v) => { attrs[g] = v; }, querySelector: () => ({ ...go, classList: go.classList }) });
  const link = (g) => ({ dataset: { boxG: g }, classList: { contains: () => false }, hidden: true });
  const els = [link('d16'), link('d20'), link('d36'), link('d38'), strip('d38'), strip('d36')];
  markBoxes({ querySelectorAll: () => els }, new Set(['d38']));
  assert.deepEqual(els.slice(0, 4).map((e) => e.hidden), [true, true, true, false], 'only the published box gets a link');
  assert.deepEqual(attrs, { d38: 'leagues.html?game=d38' }, 'a strip without a box stays a plain card');
}

{
  const asked = [];
  const getJson = async (path) => { asked.push(path); return { games: [{ id: 'a', has_box: true }, { id: 'b', has_box: false }, { id: 'c' }] }; };
  const ids = await boxIds('college', getJson);
  assert.deepEqual([...ids], ['a']);
  await boxIds('college', getJson);
  assert.deepEqual(asked, ['leagues/college/schedule.json'], 'one schedule fetch per league');
  assert.deepEqual([...await boxIds('pro', async () => { throw new Error('offline'); })], [], 'no schedule means no Box links');
}

{
  // Live leagues skip days: Prep can sit out a sim that only the Pros played. No "Did not play" then.
  const note = (day) => ({ dataset: { missed: String(day) }, hidden: true });
  const schedule = { games: [
    { day: 95, home: 'WET', away: 'SAS', status: 'final', home_score: 48, away_score: 67 },
    { day: 96, home: 'PLY', away: 'GOU', status: 'final', home_score: 121, away_score: 85 },
    { day: 101, home: 'WET', away: 'LIN', status: 'scheduled' },
  ] };
  const off = note(96), benched = note(95), future = note(101);
  for (const [el, want] of [[off, true], [benched, false], [future, true]]) {
    markMissed({ querySelectorAll: () => [el] }, schedule, 'WET');
    assert.equal(el.hidden, want);
  }
  const lost = note(95);
  markMissed({ querySelectorAll: () => [lost] }, null, 'WET');
  assert.equal(lost.hidden, true, 'no schedule, no claim');
}

{
  // Desktop copies the last-game card and its note into the hero column; both copies follow the schedule.
  const notes = [{ dataset: { missed: '112' }, hidden: true }, { dataset: { missed: '112' }, hidden: true }];
  const day112 = { games: [{ day: 112, home: 'ALB', away: 'DAL', status: 'final', home_score: 70, away_score: 60 }] };
  markMissed({ querySelectorAll: () => notes }, day112, 'ALB');
  assert.deepEqual(notes.map((n) => n.hidden), [false, false], 'phone and desktop notes both show');
  markMissed({ querySelectorAll: () => notes }, day112, 'WET');
  assert.deepEqual(notes.map((n) => n.hidden), [true, true], 'and both hide on an off day');
}
