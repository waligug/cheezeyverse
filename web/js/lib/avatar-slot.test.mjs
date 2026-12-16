import assert from 'node:assert/strict';

class FakeCanvas {
  constructor() { this.style = {}; this.attrs = {}; this.classes = new Set(); this.classList = { add: (c) => this.classes.add(c) }; }
  setAttribute(k, v) { this.attrs[k] = v; }
  closest() { return null; }
  getContext() {
    return { createImageData: (w, h) => ({ data: new Uint8ClampedArray(w * h * 4) }), putImageData: (img) => { this.painted = Buffer.from(img.data).toString('base64'); } };
  }
}
globalThis.HTMLCanvasElement = FakeCanvas;
globalThis.matchMedia = () => ({ matches: true });

const { mountSprite } = await import('./avatar-slot.js');
const { renderAvatar } = await import('../join/avatar.js');

const spec = { skin: 's2', hair: 'buzz', jersey_color: '#3366cc', number: 7 };
const page = new FakeCanvas();
await mountSprite(page, spec, { size: 200, crop: 'full', seed: 'p_test', name: 'Test', blink: true, pose: 'stand' });
assert.ok(page.painted, 'player sprite painted');
assert.ok(page.classes.has('av-fade'), 'sprite fades in');

const paint = (blink) => { const c = new FakeCanvas(); renderAvatar(c, spec, 200, { crop: 'full', pose: 'stand', blink }); return c.painted; };
const lookPainted = new FakeCanvas();
await mountSprite(lookPainted, spec, { size: 200, crop: 'full', seed: 'p_test', name: 'Test', blink: false, pose: 'stand' });
assert.equal(page.painted, lookPainted.painted, 'first frame on the player page has eyes open');
assert.notEqual(paint(true), paint(false), 'blink frame really differs, so the check above means something');

// Animated: even the unluckiest random start keeps the eyes open for the first 2 seconds (150 ms ticks).
{
  const open = paint(false);
  const shut = paint(true);
  const timers = [];
  const real = { setInterval: globalThis.setInterval, random: Math.random, doc: globalThis.document };
  globalThis.matchMedia = () => ({ matches: false });
  globalThis.document ??= { hidden: false };
  globalThis.setInterval = (fn) => { timers.push(fn); return timers.length; };
  for (const r of [0, 0.5, 0.999]) {
    Math.random = () => r;
    timers.length = 0;
    const live = new FakeCanvas();
    live.isConnected = true;
    await mountSprite(live, spec, { size: 200, crop: 'full', seed: 'p_test', name: 'Test', blink: true, pose: 'stand' });
    assert.equal(live.painted, open, 'first frame has eyes open');
    const seen = [];
    for (let i = 0; i < 40; i++) { timers.at(-1)(); seen.push(live.painted === shut); }
    assert.ok(!seen.slice(0, 13).includes(true), `no blink in the first 2 s (random ${r})`);
    assert.ok(seen.includes(true), 'it does blink later');
  }
  Object.assign(globalThis, { setInterval: real.setInterval, document: real.doc });
  Math.random = real.random;
  globalThis.matchMedia = () => ({ matches: true });
}
console.log('ok avatar-slot.test');
