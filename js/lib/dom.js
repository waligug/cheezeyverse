import { lastGood } from './data.js?v=4887853df1';

const RAW = Symbol('raw');

export function raw(value) {
  return { [RAW]: String(value) };
}

export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

function part(value) {
  if (Array.isArray(value)) return value.map(part).join('');
  if (value && value[RAW] !== undefined) return value[RAW];
  return esc(value);
}

export function html(strings, ...values) {
  return raw(strings.reduce((out, s, i) => out + s + (i < values.length ? part(values[i]) : ''), ''));
}

export function mount(target, content) {
  target.innerHTML = content && content[RAW] !== undefined ? content[RAW] : part(content);
}

export function loadingMessage(target, text = 'Loading...') {
  mount(target, html`<div class="loading" role="status">${text}</div>`);
}

function ago(ms) {
  const min = Math.round(ms / 60000);
  if (min < 2) return 'just now';
  if (min < 90) return min + ' minutes ago';
  const hrs = Math.round(min / 60);
  return hrs < 36 ? hrs + ' hours ago' : Math.round(hrs / 24) + ' days ago';
}

export function lastUpdateText(got = lastGood(), now = Date.now()) {
  if (!got) return '';
  const when = got.ran_at ? new Date(got.ran_at) : null;
  const sim = when && !Number.isNaN(when.getTime())
    ? ' The last sim ran ' + when.toLocaleString(undefined, { weekday: 'short', hour: 'numeric', minute: '2-digit' }) + '.' : '';
  return 'Last good update we saw: ' + (got.season ? 'Season ' + got.season + ', day ' + got.day : 'this season') + ', ' + ago(now - got.seen) + '.' + sim;
}

const here = () => (globalThis.location?.pathname.split('/').pop() || 'index.html');

function stateLinks(...links) {
  return links.filter(([href]) => href !== here()).map(([href, label]) => html`<a class="btn ghost small" href="${href}">${label}</a>`);
}

function wireRetry(target, retry) {
  target.querySelector('[data-retry]')?.addEventListener('click', () => {
    loadingMessage(target, 'Trying again...');
    (retry || (() => location.reload()))();
  });
}

export function errorMessage(target, text = '', { retry } = {}) {
  const offline = globalThis.navigator?.onLine === false;
  const last = lastUpdateText();
  mount(target, html`<section class="panel state-card is-error" role="alert">
    <img src="img/logo.svg" alt="" width="44" height="44">
    <h2>${offline ? 'You look offline' : 'This did not load'}</h2>
    <p>${offline ? 'Check your connection, then try again.' : text || 'We could not reach the league data. Your player is safe. This one is on us.'}</p>
    ${last ? html`<p class="state-when">${last}</p>` : ''}
    <div class="pe-links"><button type="button" class="btn go small" data-retry>Retry</button>${stateLinks(['me.html', 'My Player'], ['index.html', 'Home'])}</div>
  </section>`);
  wireRetry(target, retry);
}

export function noDataMessage(target, text = 'No games have been played yet.', { retry } = {}) {
  mount(target, html`<section class="panel state-card pregame-empty" role="status">
    <img src="img/logo.svg" alt="" width="44" height="44">
    <h2>No season data here yet</h2>
    <p>${text}</p>
    <p class="state-when">Already have a player? They are saved. This page fills in once games are played.</p>
    <div class="pe-links"><button type="button" class="btn ghost small" data-retry>Check again</button>${stateLinks(['me.html', 'My Player'], ['join.html', 'Make your player'])}</div>
  </section>`);
  wireRetry(target, retry);
}

export async function runPage(target, work, { empty, delay = 160 } = {}) {
  let done = false;
  const timer = delay > 0
    ? setTimeout(() => { if (!done && !target.childElementCount) loadingMessage(target); }, delay)
    : (loadingMessage(target), 0);
  try {
    await work();
  } catch (error) {
    if (error?.name === 'NoDataError') return noDataMessage(target, empty);
    console.error(error);
    errorMessage(target);
  } finally {
    done = true;
    clearTimeout(timer);
  }
}

let nearObserver = null;
const nearJobs = new Map();
const idleJobs = new Set();
let draining = false;

function runJob(el) {
  const job = nearJobs.get(el);
  if (!job) return;
  nearJobs.delete(el);
  idleJobs.delete(el);
  nearObserver?.unobserve(el);
  job();
}

function drain() {
  if (draining || !('requestIdleCallback' in window)) return;
  draining = true;
  const step = (deadline) => {
    for (const el of idleJobs) {
      if (deadline.timeRemaining() < 6) break;
      idleJobs.delete(el);
      runJob(el);
    }
    if (idleJobs.size) requestIdleCallback(step, { timeout: 2000 });
    else draining = false;
  };
  setTimeout(() => requestIdleCallback(step, { timeout: 2000 }), 600);
}

// Runs after the browser has painted the current state. Use before navigating so a pressed state is actually seen.
export function afterPaint(job) {
  requestAnimationFrame(() => setTimeout(job, 0));
}

export function whenNear(el, job, margin = '400px', idle = true) {
  if (!('IntersectionObserver' in window)) return job();
  nearObserver ||= new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) runJob(e.target);
  }, { rootMargin: margin });
  nearJobs.set(el, job);
  nearObserver.observe(el);
  if (idle) { idleJobs.add(el); drain(); }
}
