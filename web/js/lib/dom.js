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

export function errorMessage(target, text = 'Could not load this page. Try again in a minute.') {
  mount(target, html`<div class="panel empty" role="alert">${text}</div>`);
}

export async function runPage(target, work) {
  loadingMessage(target);
  try {
    await work();
  } catch (error) {
    console.error(error);
    errorMessage(target);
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

export function whenNear(el, job, margin = '400px', idle = true) {
  if (!('IntersectionObserver' in window)) return job();
  nearObserver ||= new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) runJob(e.target);
  }, { rootMargin: margin });
  nearJobs.set(el, job);
  nearObserver.observe(el);
  if (idle) { idleJobs.add(el); drain(); }
}
