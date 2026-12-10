import { html, mount } from './dom.js?v=fe694eb2db';

export function renderTabs(container, tabs, activeId, onChange, { label = 'Sections', panelId = '', className = '' } = {}) {
  const draw = (current) => {
    mount(container, tabs.map((tab) => html`
      <button type="button" role="tab" class="tab ${tab.className || ''}" id="tab-${panelId}-${tab.id}"
        data-id="${tab.id}" aria-selected="${tab.id === current}" tabindex="${tab.id === current ? 0 : -1}"
        ${panelId ? html`aria-controls="${panelId}"` : ''}>${tab.label}</button>`));
  };
  container.setAttribute('role', 'tablist');
  container.setAttribute('aria-label', label);
  container.className = ('tabs ' + className).trim();
  let current = activeId;
  const select = (id, focus) => {
    current = id;
    draw(current);
    if (focus) container.querySelector('[aria-selected="true"]').focus();
    onChange(id);
  };
  container.onclick = (event) => {
    const button = event.target.closest('[role="tab"]');
    if (button) select(button.dataset.id, false);
  };
  container.onkeydown = (event) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!step) return;
    const index = tabs.findIndex((t) => t.id === current);
    select(tabs[(index + step + tabs.length) % tabs.length].id, true);
    event.preventDefault();
  };
  draw(current);
  onChange(current);
}
