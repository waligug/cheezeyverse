import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { staticShell } from './shell.js';

export const PAGES = {
  'index.html': ['index.html'],
  'leagues.html': ['leagues.html'],
  'stats.html': ['stats.html'],
  'players.html': ['players.html'],
  'records.html': ['records.html'],
  'draft.html': ['draft.html'],
  'fans.html': ['fans.html'],
  'player.html': ['players.html', ['players.html', 'Players']],
  'team.html': ['leagues.html', ['leagues.html', 'Standings']],
  'me.html': ['me.html'],
  'join.html': ['join.html'],
};
const IN_NAV = ['index.html', 'leagues.html', 'stats.html', 'players.html', 'records.html', 'draft.html', 'fans.html'];

const norm = (s) => s.replace(/\s*\/>/g, '>').replace(/<\/(path|circle|rect)>/g, '').replace(/=""/g, '').replace(/>\s+</g, '><').trim();
const block = (page) => {
  const src = readFileSync(new URL('../../' + page, import.meta.url), 'utf8');
  const m = src.match(/<header class="site-head[^"]*" data-shell-ph>[\s\S]*?<\/header>\s*<nav class="tabbar" data-shell-ph[\s\S]*?<\/div><\/nav>/);
  assert.ok(m, page + ' has no static header and tab bar');
  return m[0];
};

for (const [page, [active, back]] of Object.entries(PAGES)) {
  assert.equal(norm(block(page)), norm(staticShell(active, back)), page + ' static header drifted from shell.js. Paste staticShell(' + JSON.stringify(active) + ') back in.');
  const cur = block(page).match(/<nav class="nav"[\s\S]*?<\/nav>/)[0].match(/href="([^"]+)"[^>]*aria-current="page"/g) || [];
  assert.deepEqual(cur.map((s) => s.match(/href="([^"]+)"/)[1]), IN_NAV.includes(active) ? [active] : [], page + ' marks the wrong nav item');
  const head = block(page).match(/<div class="head-actions">[\s\S]*?<\/div><\/div><\/header>/)[0];
  if (!IN_NAV.includes(active)) assert.ok(head.includes(`href="${active}" aria-current="page"`), page + ' marks its own header button');
}
assert.notEqual(norm(staticShell('stats.html')), norm(staticShell('records.html')));
console.log('ok shell.test');

// Review 2, finding 14: a kept-alive page checks for a new sim when it comes back.
{
  const { watchPublication } = await import('./shell.js');
  const tick = () => new Promise((r) => setTimeout(r, 0));
  const rig = (active, changed, { prerendering = false, handle = false } = {}) => {
    const win = new EventTarget();
    const doc = new EventTarget();
    doc.prerendering = prerendering;
    doc.visibilityState = 'visible';
    let t = 0;
    const out = { win, doc, checks: 0, reloads: 0, events: 0, at: (ms) => { t = ms; } };
    if (handle) win.addEventListener('cv:published', (e) => { out.events++; e.preventDefault(); });
    watchPublication(active, { win, doc, now: () => t, check: async () => { out.checks++; return changed; }, reload: () => { out.reloads++; } });
    return out;
  };
  const show = (persisted) => Object.assign(new Event('pageshow'), { persisted });
  let r = rig('leagues.html', true, { prerendering: true });
  r.doc.dispatchEvent(new Event('prerenderingchange'));
  await tick(); await tick();
  assert.deepEqual([r.checks, r.reloads], [1, 1], 'a prerendered page checks on activation and reloads after a new sim');
  r = rig('leagues.html', false);
  r.win.dispatchEvent(show(false));
  r.win.dispatchEvent(show(true));
  await tick(); await tick();
  assert.deepEqual([r.checks, r.reloads], [1, 0], 'only a persisted pageshow checks, and an unchanged universe never reloads');
  r = rig('me.html', true, { handle: true });
  r.win.dispatchEvent(show(true));
  await tick(); await tick();
  assert.deepEqual([r.events, r.reloads], [1, 0], 'My Player refreshes itself and keeps unsaved edits');
  r = rig('join.html', true);
  r.win.dispatchEvent(show(true));
  await tick(); await tick();
  assert.equal(r.reloads, 0, 'Join never reloads under a half-made player');
  r = rig('index.html', true);
  r.doc.visibilityState = 'hidden'; r.at(1000); r.doc.dispatchEvent(new Event('visibilitychange'));
  r.doc.visibilityState = 'visible'; r.at(5000); r.doc.dispatchEvent(new Event('visibilitychange'));
  await tick(); await tick();
  assert.equal(r.checks, 0, 'a quick tab switch does not check');
  r.doc.visibilityState = 'hidden'; r.at(10_000); r.doc.dispatchEvent(new Event('visibilitychange'));
  r.doc.visibilityState = 'visible'; r.at(10_000 + 61_000); r.doc.dispatchEvent(new Event('visibilitychange'));
  await tick(); await tick();
  assert.deepEqual([r.checks, r.reloads], [1, 1], 'a tab left in the background checks when it comes back');
  console.log('ok shell.test publication');
}
{
  const { authHint } = await import('./shell.js');
  const store = (o) => ({ getItem: (k) => o[k] ?? null });
  const hint = JSON.stringify({ auth: 'in', player: 'yes', players: '' });
  assert.deepEqual(authHint(store({}), store({})), {}, 'a stranger gets the signed-out shape');
  assert.deepEqual(authHint(store({}), store({ cv_session: 'x', 'cv2.authHint': hint })), { auth: 'in', player: 'yes', session: '1' }, 'a new tab borrows the last hint');
  assert.deepEqual(authHint(store({}), store({ 'cv2.authHint': hint })), {}, 'no stored session: never claims signed in');
  assert.deepEqual(authHint(store({ 'cv2.authHint': JSON.stringify({ auth: 'out' }) }), store({})), { auth: 'out' });
  assert.deepEqual(authHint(store({}), store({ cv_demo_player: '{}' })), { session: '1', player: 'yes' }, 'demo player');
  console.log('ok shell.test auth hint');
}
