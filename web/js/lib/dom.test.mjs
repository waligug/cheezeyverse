import assert from 'node:assert/strict';
import { lastUpdateText } from './dom.js';

assert.equal(lastUpdateText(null), '');
const now = Date.parse('2026-12-15T12:00:00Z');
const text = lastUpdateText({ season: 2028, day: 38, seen: now - 3 * 3600_000, ran_at: '2026-12-15T03:53:58Z' }, now);
assert.match(text, /^Last good update we saw: Season 2028, day 38, 3 hours ago\. The last sim ran /);
assert.match(lastUpdateText({ seen: now - 30_000 }, now), /this season, just now\.$/);
console.log('ok dom.test');
