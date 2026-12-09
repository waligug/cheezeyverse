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
