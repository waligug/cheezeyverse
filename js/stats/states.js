import { errorMessage, html, loadingMessage, mount } from '../lib/dom.js?v=f1078e2427';

const linkBtn = ([href, label, primary]) => html`<a class="btn ${primary ? 'go' : 'ghost'} small" href="${href}">${label}</a>`;

/** A designed card for "nothing here" states. tone: empty (the file says nothing yet) or wait (not posted yet). */
export function stateCard(host, { tone = 'empty', badge = '', title, text, actions = [], retry = null, retryLabel = 'Check again' }) {
  mount(host, html`<section class="panel st-state is-${tone}" role="status">
    <span class="st-state-art" aria-hidden="true"><img src="img/logo.svg" alt="" width="48" height="48"></span>
    ${badge ? html`<span class="st-state-badge">${badge}</span>` : ''}
    <h2>${title}</h2>
    <p>${text}</p>
    ${actions.length || retry ? html`<div class="pe-links">${actions.map(linkBtn)}${retry ? html`<button type="button" class="btn ghost small" data-again>${retryLabel}</button>` : ''}</div>` : ''}
  </section>`);
  const again = host.querySelector('[data-again]');
  if (again) again.onclick = () => { loadingMessage(host, 'Checking again...'); retry(); };
}

/** The shared Retry card, plus extra links (for example the league schedule). */
export function failCard(host, text, { retry, links = [] } = {}) {
  errorMessage(host, text, { retry });
  const row = host.querySelector('.pe-links');
  if (!row || !links.length) return;
  const tmp = document.createElement('div');
  mount(tmp, links.map(linkBtn));
  row.append(...tmp.childNodes);
}
