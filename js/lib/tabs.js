import { html, mount } from './dom.js?v=f1078e2427';

export function renderTabs(container, tabs, activeId, onChange, { label = 'Sections', panelId = '', className = '', initial = true } = {}) {
  const buttons = () => [...container.querySelectorAll('[role="tab"]')];
  const sync = (current) => {
    for (const btn of buttons()) {
      const active = btn.dataset.id === current;
      btn.setAttribute('aria-selected', String(active));
      btn.tabIndex = active ? 0 : -1;
    }
  };
  container.setAttribute('role', 'tablist');
  container.setAttribute('aria-label', label);
  container.className = ('tabs ' + className).trim();
  mount(container, tabs.map((tab) => html`
    <button type="button" role="tab" class="tab ${tab.className || ''}" id="tab-${panelId}-${tab.id}"
      data-id="${tab.id}" aria-selected="${tab.id === activeId}" tabindex="${tab.id === activeId ? 0 : -1}"
      ${panelId ? html`aria-controls="${panelId}"` : ''}>${tab.label}</button>`));
  let current = activeId;
  const select = (id, focus) => {
    if (id === current) return;
    current = id;
    sync(current);
    if (focus) container.querySelector('[aria-selected="true"]')?.focus();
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
  if (initial) onChange(current);
}
