// The sample fixtures must tell one story per friend: Home, Players, player pages and box scores agree.
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { qualifies, qualifyRules } from '../stats/qualify.js';
import { kitFor } from './avatar-slot.js';
import { dayLog, hasGames } from '../stats/recent.js';
import { momentGame, momentText } from '../fans/model.js';

const root = new URL('../../data/sample/', import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, root), 'utf8'));
const avg = (s) => `${s.pts.toFixed(1)} pts, ${s.reb.toFixed(1)} reb, ${s.ast.toFixed(1)} ast`;
const game = (p) => `${p.pts} pts, ${p.reb} reb, ${p.ast} ast`;

const home = read('home.json');
const index = read('players/index.json').players;
const boxLines = new Map();
for (const league of ['prep', 'college', 'pro']) {
  for (const file of readdirSync(new URL(`leagues/${league}/games/`, root))) {
    const box = read(`leagues/${league}/games/${file}`);
    if (box.day !== home.day) continue;
    for (const row of [...box.box.home, ...box.box.away]) if (row.player_id) boxLines.set(row.player_id, game(row));
  }
}
const lastLogLine = (player) => {
  const log = player.game_log;
  if (!log?.rows?.length) return null;
  const last = Object.fromEntries(log.cols.map((c, i) => [c, log.rows.at(-1)[i]]));
  return last.day === home.day ? game(last) : null;
};

for (const p of index) {
  const player = read(`players/${p.id}.json`);
  const current = player.seasons.filter((s) => s.level === p.level).at(-1);
  if (p.friend) {
    assert.equal(current?.season, home.season, `${p.name} needs a ${home.season} season row`);
    assert.equal(current.team, p.team, `${p.name} season team`);
  }
  assert.equal(p.line, current?.gp ? avg(current) : 'no games yet', `${p.name}: Players card is the season average`);
  const box = boxLines.get(p.id);
  const log = lastLogLine(player);
  if (box && log) assert.equal(log, box, `${p.name}: game log matches the Day ${home.day} box`);
}

for (const e of home.friends) {
  const want = boxLines.get(e.player_id);
  if (want) assert.equal(e.dnp ? 'dnp' : e.line, want, `${e.name}: Home last game matches the box`);
}
for (const e of home.top_performers) {
  const want = boxLines.get(e.player_id) || lastLogLine(read(`players/${e.player_id}.json`));
  if (want) assert.equal(e.line, want, `${e.name}: top performer line matches the box or game log`);
}
const pts = home.top_performers.map((e) => Number.parseInt(e.line, 10));
assert.deepEqual(pts, [...pts].sort((a, b) => b - a), 'Home leads with the biggest scorer');

const universe = read('universe.json');
const records = read('records.json');
assert.equal(records.season, universe.season, 'Records is the same season as Stats');
for (const league of ['prep', 'college', 'pro']) {
  const stats = read(`leagues/${league}/stats.json`);
  const rules = qualifyRules(stats);
  const rows = stats.rows.map((r) => Object.fromEntries(stats.cols.map((c, i) => [c, r[i]])));
  const leaders = read(`leagues/${league}/leaders.json`);
  for (const cat of leaders.categories.filter((c) => ['pts', 'reb', 'ast', 'stl', 'blk'].includes(c.key))) {
    const want = rows.filter((r) => qualifies(r, rules)).map((r) => ({ name: r.name, value: r[cat.key] / r.gp }))
      .sort((a, b) => b.value - a.value)[0];
    assert.equal(`${cat.rows[0].name} ${cat.rows[0].value.toFixed(1)}`, `${want.name} ${want.value.toFixed(1)}`, `${league} ${cat.key}: Home leader is the Leagues leader`);
  }
  const standings = read(`leagues/${league}/standings.json`);
  const finals = read(`leagues/${league}/schedule.json`).games.filter((g) => g.status === 'final' && g.home_score != null).sort((a, b) => a.day - b.day);
  for (const t of standings.teams) {
    const seq = finals.filter((g) => g.home === t.team || g.away === t.team).map((g) => ((g.home_score > g.away_score) === (g.home === t.team) ? 'W' : 'L'));
    if (!seq.length) continue;
    let run = 0;
    while (run < seq.length && seq[seq.length - 1 - run] === seq.at(-1)) run++;
    const n = Number(t.streak.slice(1));
    assert.equal(t.streak[0], seq.at(-1), `${league} ${t.team}: streak ${t.streak} follows the last final`);
    assert.ok(run < seq.length ? n === run : n >= run, `${league} ${t.team}: streak ${t.streak} fits the finals ${seq.join('')}`);
  }
  const block = records.leagues.find((b) => b.key === league);
  const played = Math.max(...standings.teams.map((t) => t.w + t.l));
  assert.equal(block.season, universe.season, `${league} records season`);
  assert.equal(block.rules.played, played, `${league} records count the games Stats counts`);
  const gp = new Map(rows.filter((r) => r.id).map((r) => [r.id, r.gp]));
  for (const table of block.season_bests) {
    for (const r of table.rows.filter((x) => x.season === universe.season && x.player_id)) {
      if (gp.has(r.player_id)) assert.equal(r.gp, gp.get(r.player_id), `${league} ${table.key}: ${r.name} live record games`);
    }
  }
  for (const r of rows) assert.ok(r.gp <= stats.team_games, `${league}: ${r.name} plays ${r.gp} of ${stats.team_games} games`);
  const byId = new Map(rows.filter((r) => r.id).map((r) => [r.id, r]));
  for (const table of block.career) {
    for (const r of table.rows.filter((x) => x.player_id)) {
      const page = read(`players/${r.player_id}.json`);
      const past = page.seasons.filter((s) => s.level === league && s.season < universe.season);
      const now = byId.get(r.player_id);
      const want = past.reduce((sum, s) => sum + Math.round((s[table.key] || 0) * s.gp), now ? now[table.key] : 0);
      const games = past.reduce((sum, s) => sum + s.gp, now ? now.gp : 0);
      assert.equal(r.value, want, `${league} career ${table.key}: ${r.name} adds up to Stats plus earlier seasons`);
      assert.equal(r.gp, games, `${league} career ${table.key}: ${r.name} games`);
      assert.ok(r.to <= universe.season, `${league} career ${table.key}: ${r.name} ends by ${universe.season}`);
    }
  }
  for (const table of block.game_highs) {
    for (const r of table.rows.filter((x) => x.player_id && x.season === universe.season)) {
      const log = read(`players/${r.player_id}.json`).game_log;
      const hit = log && log.rows.map((x) => Object.fromEntries(log.cols.map((c, i) => [c, x[i]]))).find((x) => x.g === r.game);
      if (log?.level === league) assert.equal(hit?.[table.key], r.value, `${league} game high ${table.key}: ${r.name} is in his game log`);
    }
  }
}

const WORDS = { two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7 };
const nick = new Map(universe.leagues.flatMap((l) => l.teams.map((t) => [t.nickname, [l.key, t.id]])));
for (const h of home.headlines) {
  const m = /^The (.+) have (won|lost) (\w+) (?:straight|in a row)/.exec(h.text);
  if (!m) continue;
  const [league, id] = nick.get(m[1]);
  const team = read(`leagues/${league}/standings.json`).teams.find((t) => t.team === id);
  assert.equal(team.streak, (m[2] === 'won' ? 'W' : 'L') + (WORDS[m[3]] || m[3]), `Home headline "${h.text}" matches the standings`);
}

const teamsById = Object.fromEntries(universe.leagues.flatMap((l) => l.teams.map((t) => [t.id, t])));
const fansBoard = read('fans/leaderboard.json').players;
for (const p of index.filter((x) => x.friend)) {
  const profile = read(`players/${p.id}.json`);
  const fan = read(`fans/${p.id}.json`).player;
  const row = fansBoard.find((b) => b.public_id === p.id);
  const want = kitFor(p, teamsById);
  assert.ok(want.jersey_color && want.number != null, `${p.name}: index knows team color and number`);
  for (const [where, other] of [['profile', profile], ['fans page', fan], ['fans board', row]]) {
    assert.deepEqual(kitFor(other, teamsById), want, `${p.name}: ${where} wears the same uniform as the Players list`);
    if (other.avatar) assert.deepEqual({ ...other.avatar, number: want.number }, p.avatar, `${p.name}: ${where} has the same look`);
  }
}

for (const p of index.filter((x) => x.friend)) {
  const player = read(`players/${p.id}.json`);
  if (hasGames(player) || !boxLines.has(p.id)) continue;
  const schedule = read(`leagues/${p.level}/schedule.json`);
  const final = schedule.games.find((g) => g.day === home.day && (g.home === p.team || g.away === p.team));
  const log = dayLog(player, home, schedule, read(`leagues/${p.level}/games/${final.id}.json`));
  const last = Object.fromEntries(log.cols.map((c, i) => [c, log.rows[0][i]]));
  assert.equal(game(last), boxLines.get(p.id), `${p.name}: profile fallback shows the Day ${home.day} box line`);
  assert.equal(last.g, final.id, `${p.name}: profile fallback links the same game`);
}

// Review 3, finding 2: every game a fan moment brags about is a real game in that player's log, and every big game
// in the log made the fan log. Without a log, a regular season claim still has to fit the Records board.
const boardOf = (league) => (records.leagues.find((b) => b.key === league)?.game_highs.find((t) => t.key === 'pts')?.rows || [])
  .filter((r) => r.season === universe.season);
const asGames = (log) => (log?.rows || []).map((r) => Object.fromEntries(log.cols.map((c, i) => [c, r[i]])));
for (const p of index.filter((x) => x.friend)) {
  const fanLog = read(`fans/${p.id}.json`).log;
  const glog = read(`players/${p.id}.json`).game_log;
  const covered = (row) => glog && glog.season === row.season && glog.level === row.level;
  for (const row of fanLog) {
    for (const moment of row.moments || []) {
      const text = momentText(moment);
      assert.ok(text && !text.includes('[object'), `${p.name}: every fan moment has words (sim ${row.sim_id})`);
      const hit = momentGame(moment, row, glog, teamsById);
      if (moment.g && covered(row)) {
        const g = asGames(glog).find((x) => x.g === moment.g);
        assert.ok(g, `${p.name}: "${text}" points at ${moment.g}, a game in the log`);
        assert.equal(g.day, moment.day, `${p.name}: "${text}" has the log's day`);
        const said = Number(/^Dropped (\d+)/.exec(text)?.[1]);
        if (said) assert.equal(g.pts, said, `${p.name}: "${text}" has the log's points`);
      }
      if (!hit || hit.pre) continue;
      if (covered(row)) assert.ok(hit.game, `${p.name}: fan moment "${text}" ('${String(row.season).slice(-2)} ${row.kind} ${row.number}) is a game in the log`);
      const pts = Number(/^Dropped (\d+)/.exec(text)?.[1]);
      const board = boardOf(row.level);
      if (pts && row.season === universe.season && board.length && pts > Math.min(...board.map((r) => r.value))) {
        assert.ok(board.some((r) => r.player_id === p.id && r.value >= pts), `${p.name}: "${text}" would put him on the ${row.level} Records board`);
      }
    }
  }
  for (const g of asGames(glog).filter((x) => x.pts >= 30)) {
    const told = fanLog.some((row) => covered(row) && (row.moments || []).some((t) => momentGame(t, row, glog, teamsById)?.game?.g === g.g));
    assert.ok(told, `${p.name}: ${g.pts} on day ${g.day} is in the game log but not in the fan moments`);
  }
}

// One average, one number: profile, Players line, Stats, team and Records must agree (halves round up).
const halfUp = (total, gp) => (Math.floor((total * 20 + gp) / (2 * gp)) / 10).toFixed(1);
const bests = new Map();
for (const lg of records.leagues) for (const cat of lg.season_bests || []) {
  for (const r of cat.rows) if (r.live && r.player_id) bests.set(`${r.player_id}:${cat.key}`, r.value);
}
for (const league of ['prep', 'college', 'pro']) {
  const st = read(`leagues/${league}/stats.json`);
  for (const raw of st.rows) {
    const s = Object.fromEntries(st.cols.map((c, i) => [c, raw[i]]));
    const p = index.find((x) => x.id === s.id);
    if (!p || p.level !== league || !s.gp) continue;
    const cur = read(`players/${p.id}.json`).seasons.filter((x) => x.level === league).at(-1);
    for (const k of ['pts', 'reb', 'ast', 'stl', 'blk']) {
      const want = halfUp(s[k], s.gp);
      assert.equal((s[k] / s.gp).toFixed(1), want, `${p.name} ${k}: Stats and team pages would show ${(s[k] / s.gp).toFixed(1)}`);
      assert.equal(cur[k].toFixed(1), want, `${p.name} ${k}: profile says ${cur[k]}, totals say ${want}`);
      if (bests.has(`${p.id}:${k}`)) assert.equal(bests.get(`${p.id}:${k}`).toFixed(1), want, `${p.name} ${k}: Records says ${bests.get(`${p.id}:${k}`)}`);
    }
    if (p.line) assert.equal(p.line, avg(cur), `${p.name}: Players line`);
  }
}

// Home lines carry their own day and game, and the game is that team's game on that day.
for (const e of [...home.friends, ...home.top_performers]) {
  if (e.g == null) continue;
  const g = read(`leagues/${e.league}/schedule.json`).games.find((x) => x.id === e.g);
  assert.ok(g, `${e.name}: Home game ${e.g} is not in the ${e.league} schedule`);
  assert.equal(g.day, e.day, `${e.name}: Home line day`);
  assert.ok([g.home, g.away].includes(e.team), `${e.name}: ${e.team} did not play in ${e.g}`);
}

console.log('ok friend-story.test');
