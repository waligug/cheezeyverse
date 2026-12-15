import assert from 'node:assert/strict';
import { boardRows, defaultLeague, featuredRecord, gapText, leaguesOf, seasonRule, valueText } from './records.js';
import { qualifies, qualifyRules, ruleText } from './qualify.js';

const rows = (n, friendAt = []) => Array.from({ length: n }, (_, i) => ({ rank: i + 1, name: 'P' + i, value: 100 - i, friend: friendAt.includes(i + 1), player_id: 'p_' + i }));

{
  const leagues = leaguesOf({ leagues: [{ key: 'pro' }, { key: 'prep' }, { key: 'college' }] });
  assert.deepEqual(leagues.map((l) => l.key), ['prep', 'college', 'pro']);
  assert.equal(defaultLeague(leagues, []), 'prep');
  assert.equal(defaultLeague(leagues, [{ friend: true, level: 'pro' }, { friend: true, level: 'pro' }, { friend: true, level: 'college' }]), 'pro');
  assert.equal(defaultLeague(leagues, [{ friend: true, level: 'college' }, { friend: true, level: 'pro' }]), 'college');
  assert.equal(defaultLeague(leagues, [{ friend: true, level: 'pro' }], 'college'), 'college');
  assert.equal(defaultLeague(leagues, [], 'nope'), 'prep');
  assert.deepEqual(leaguesOf({ all_time: [] }), []);
}

{
  const table = { rows: [...rows(10), { rank: 53, name: 'Tom', value: 60, friend: true, player_id: 'p_t' }] };
  assert.equal(boardRows(table).length, 10);
  assert.deepEqual(boardRows(table, { friends: true }).map((r) => r.name), ['Tom']);
  assert.deepEqual(boardRows(table, { friends: true, friendIds: new Set(['p_2']) }).map((r) => r.name), ['P2', 'Tom']);
  assert.equal(gapText(table.rows[10], table, 'career'), '31 short of the top 10');
  assert.equal(gapText(table.rows[0], table, 'career'), 'In the top 10');
  assert.equal(gapText({ rank: 40, value: 88.65 }, { rows: rows(10).map((r) => ({ ...r, value: r.value - 0.1 })) }, 'season'), '2.3 short of the top 10');
}

{
  assert.equal(valueText(14.75, 'season'), '14.8');
  assert.equal(valueText(1234, 'career'), (1234).toLocaleString());
  assert.match(seasonRule({ season_games: 10, played: 13, length: 30, final: false }), /13 of 30 games played, it takes 10 so far/);
  assert.match(seasonRule({ season_games: 21, played: 30, length: 30, final: true }), /that is 21 games/);
  assert.equal(seasonRule({}), '');
}

{
  const records = { leagues: [{ key: 'prep', season_bests: [{ label: 'Points per game', rows: [] }], career: [{ label: 'Points', rows: [{ rank: 1, name: 'A', value: 9 }] }] }] };
  const rec = featuredRecord(records, []);
  assert.equal(rec.part, 'career');
  assert.equal(rec.row.name, 'A');
  assert.equal(featuredRecord({ all_time: [] }), null);
}

{
  const prep = qualifyRules({ league: 'prep', team_games: 13 });
  assert.deepEqual(prep, { games: 7, team_games: 13, fga: 59, tpa: 20, fta: 16 });
  assert.equal(qualifies({ gp: 13, fga: 22 }, prep, 'fga'), false);
  assert.equal(qualifies({ gp: 13, fga: 70 }, prep, 'fga'), true);
  assert.equal(qualifies({ gp: 6, fga: 70 }, prep, 'fga'), false);
  assert.equal(qualifies({ gp: 7 }, prep), true);
  assert.equal(qualifyRules({ qualify: { games: 3, fga: 9 } }).fga, 9);
  assert.equal(ruleText(prep, 'fga'), '7+ games and 59+ shots');
}

console.log('records.test.mjs ok');
