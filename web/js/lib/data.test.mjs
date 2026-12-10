import assert from 'node:assert/strict';
import { sampleAllowed } from './data.js';

const at = (url) => { const u = new URL(url); return { hostname: u.hostname, search: u.search }; };
assert.equal(sampleAllowed(at('http://localhost:8000/index.html')), true);
assert.equal(sampleAllowed(at('http://127.0.0.1/player.html?id=p_1')), true);
assert.equal(sampleAllowed(at('https://waligug.github.io/cheezeyverse/')), false);
assert.equal(sampleAllowed(at('https://waligug.github.io/cheezeyverse/?sample')), true);
assert.equal(sampleAllowed(undefined), false);
console.log('ok data.test');
