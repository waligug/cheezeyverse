import { activeContracts, contractSection } from './contracts-ui.js';

let checks = 0;
const ok = (cond, msg) => { checks++; if (!cond) { console.error('FAIL', msg); process.exit(1); } };
const RAW = (s) => s[Object.getOwnPropertySymbols(s)[0]];

const old = { id: 1, season: 2031, team: 'AAA', salary: 900000, years: 2, status: 'picked' };
const open = { id: 2, season: 2032, team: 'BBB', salary: 800000, years: 3, status: 'offered' };
const me = (offers, nextSim) => ({ player: { level: 'pro', team: 'CCC' }, next_sim: nextSim, contract_offers: offers });

ok(activeContracts(me([old, open], { season: 2032, kind: 'offseason' })).map((o) => o.id).join() === '2', 'last year\'s pick is not this year\'s');
ok(activeContracts(me([old, open], null)).map((o) => o.id).join() === '2', 'with no sim scheduled the newest season counts');
ok(activeContracts(me([old], { season: 2032, kind: 'preseason' })).length === 0, 'offers from a finished season are gone');
ok(activeContracts(me([], null)).length === 0, 'no offers, nothing');

const out = RAW(contractSection({ teams: {}, me: me([old, open], { season: 2032, kind: 'offseason' }) }));
ok(out.includes('Pick where you sign next') && !out.includes('Your pick'), 'an old pick does not stand in for this year');
ok(out.includes('1 team'), 'only this season is counted');
ok(contractSection({ teams: {}, me: me([old], { season: 2032, kind: 'preseason' }) }) === '', 'the panel hides when nothing is open');

console.log(`ok contracts-ui (${checks} checks)`);
