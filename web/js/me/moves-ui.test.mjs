import { costLine, currentRequest, minutesSection, movePending } from './moves-ui.js';

let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) { console.error('FAIL', msg); process.exit(1); } };
const RAW = (s) => s[Object.getOwnPropertySymbols(s)[0]];

const teams = { ARI: { city: 'Arizona', nickname: 'Suns', color: '#c60' }, BUF: { city: 'Buffalo', nickname: 'Wings' } };
const ctx = (move, level = 'prep') => ({ teams, me: { next_sim: { season: 2026 }, player: { level, status: 'active', team: 'ALB' }, move } });
const watch = { buried: 2, need: 3, rank: 11, mpg: 4.6 };

ok(minutesSection(ctx({ enabled: false, watch })) === '', 'hidden while the switch is off');
ok(minutesSection(ctx(null)) === '', 'hidden when the move data did not load');
let out = RAW(minutesSection(ctx({ enabled: true, eligible: false, watch })));
ok(out.includes('Outside the rotation 2 of 3 sims') && out.includes('No. 11 in minutes, 4.6 a game'), 'meter shows the count');
ok(!out.includes('data-move-ask'), 'no ask button before he is eligible');
out = RAW(minutesSection(ctx({ enabled: true, eligible: true, watch: { ...watch, buried: 3 }, cost: { fans: 30, mood: 3 } }, 'college')));
ok(out.includes('Enter the portal') && out.includes('30 fans and 3 mood'), 'college asks for the portal and states the cost');
ok(costLine({}) === 'It costs 30 fans and 3 mood. No points.', 'cost line defaults');
ok(!/—/.test(out), 'no em dashes');

const offers = [{ id: 1, team: 'ARI', status: 'offered', details: { now: 11, would_be: 4, friends: ['Bo Gouda'] } },
  { id: 2, team: 'BUF', status: 'offered', details: { now: 11, would_be: 6, friends: [] } }];
const offered = { enabled: true, watch, offers, request: { season: 2026, kind: 'transfer', status: 'offered', pick: null } };
out = RAW(minutesSection(ctx(offered)));
ok(out.includes('Would be No. 4') && out.includes('Friends here: Bo Gouda') && out.includes('No friends here yet'), 'offers show depth and friends');
ok(out.includes('data-move-pick="1"') && movePending(ctx(offered).me), 'prep offers get a pick button and a to-do');
const trade = { ...offered, request: { ...offered.request, kind: 'trade' } };
out = RAW(minutesSection(ctx(trade, 'pro')));
ok(out.includes('data-move-rank="2"') && !out.includes('data-move-pick') && !movePending(ctx(trade, 'pro').me), 'pro offers are ranked');
const old = { enabled: true, watch, request: { season: 2025, kind: 'trade', status: 'stayed', result: { reason: 'no_deal' } } };
ok(currentRequest(ctx(old).me) === null, 'last season closed request does not block the meter');
out = RAW(minutesSection(ctx({ ...old, request: { ...old.request, season: 2026 } })));
ok(out.includes('No team bit this time'), 'a denied request explains itself');
out = RAW(minutesSection(ctx({ enabled: true, watch, request: { season: 2026, kind: 'portal', status: 'moved', result: { to: 'ARI', would_be: 4 } } })));
ok(out.includes('Arizona Suns') && out.includes('projected No. 4') && out.includes('earn'), 'a finished move says minutes are earned');

// Review 2, finding 12: after rollover he still sees why he stayed or moved, through the first sim of the new season.
const reset = { buried: 0, need: 3 };
const rolled = (request, last, extra = {}) => ({ teams, me: { next_sim: { season: 2026, kind: 'regular' }, last_sim: last, player: { level: 'college', status: 'active', team: 'ALB' },
  move: { enabled: true, eligible: false, watch: reset, request, ...extra } } });
const stayed = { season: 2025, kind: 'portal', status: 'stayed', result: { reason: 'no_offers' } };
out = RAW(minutesSection(rolled(stayed, { season: 2025, kind: 'offseason', number: 1 })));
ok(out.includes('Nobody had a spot where you would play more') && out.includes('Last offseason'), 'right after the offseason sim the denial is still there');
out = RAW(minutesSection(rolled(stayed, { season: 2026, kind: 'preseason', number: 1 })));
ok(out.includes('Nobody had a spot where you would play more'), 'and through the first recap of the new season');
ok(minutesSection(rolled(stayed, { season: 2026, kind: 'regular', number: 3 })) === '', 'gone a few sims into the new season');
out = RAW(minutesSection(rolled({ ...stayed, status: 'moved', result: { to: 'ARI' } }, { season: 2025, kind: 'offseason', number: 1 })));
ok(out.includes('Arizona Suns'), 'a finished move stays visible after rollover too');
out = RAW(minutesSection(rolled(stayed, { season: 2025, kind: 'offseason', number: 1 }, { eligible: true, watch: { buried: 3, need: 3 } })));
ok(out.includes('Nobody had a spot') && out.includes('data-move-ask'), 'last outcome and a new ask are separate');
ok(currentRequest(rolled(stayed, { season: 2025, kind: 'offseason', number: 1 }).me) === null && !movePending(rolled(stayed, null).me), 'an old outcome is not a current request');
out = RAW(minutesSection({ teams, me: { next_sim: { season: 2026 }, player: { level: 'prep', status: 'active' }, move: { failed: true } } }));
ok(out.includes('data-move-retry') && /did not load/.test(out), 'a failed move call shows a retry, not nothing');
ok(minutesSection({ teams, me: { player: { level: 'prep', status: 'pending' }, move: { failed: true } } }) === '', 'no retry for a player who is not active');
console.log('ok moves-ui', checks, 'checks');
