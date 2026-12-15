import assert from 'node:assert/strict';
import { TILES, mapSvg, placeName, shadeMap } from './usmap.js';

assert.equal(Object.keys(TILES).length, 51, '50 states and DC');
const spots = new Set(Object.values(TILES).map(([c, r]) => c + ',' + r));
assert.equal(spots.size, 51, 'no two states share a tile');

const quiet = shadeMap({ home: 'IA', teams: ['AR'], split: { home: 100, local: 100, national: 0 } });
assert.equal(quiet.states.IA.role, 'home');
assert.equal(quiet.states.AR.role, 'team');
assert.equal(quiet.states.CA.tone, 0, 'no national fans, no national shading');
assert.equal(quiet.reach, 0);

const famous = shadeMap({ home: 'IN', teams: ['WI', 'WI', 'TX'], split: { home: 10, local: 30, national: 60 } });
assert.equal(famous.reach, 60);
assert.ok(famous.states.CA.tone >= 2, 'national reach shades the whole map');
assert.ok(famous.states.IN.tone > famous.states.WI.tone, 'home outranks team');
assert.equal(famous.states.TX.role, 'old team');

const same = shadeMap({ home: 'WI', teams: ['WI'], split: { home: 1, local: 1, national: 1 } });
assert.equal(same.states.WI.role, 'home', 'home wins when he plays in his home state');

const abroad = shadeMap({ home: 'AB', teams: ['SK', 'ENG'], split: { local: 5 } });
assert.deepEqual(abroad.away.map((a) => a.code), ['SK', 'ENG', 'AB']);
assert.equal(placeName('SK'), 'Saskatchewan');

const svg = mapSvg(famous, { label: 'Fans "here"' });
assert.ok(svg.startsWith('<svg') && svg.includes('aria-label="Fans &quot;here&quot;"'));
assert.equal((svg.match(/<rect/g) || []).length, 51);
console.log('usmap ok');
