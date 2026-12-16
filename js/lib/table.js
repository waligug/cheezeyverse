import { html, mount, raw } from './dom.js?v=f1078e2427';

let tableCount = 0;

function cellValue(column, row, state) {
  return column.render ? column.render(row, state) : row[column.key];
}

function compare(column, dir) {
  const read = column.sortValue || ((row) => row[column.key]);
  return (a, b) => {
    const x = read(a);
    const y = read(b);
    if (x == null) return 1;
    if (y == null) return -1;
    const result = typeof x === 'number' ? x - y : String(x).localeCompare(String(y));
    return dir === 'asc' ? result : -result;
  };
}

export function createTable(container, { columns, rows, sortKey = null, sortDir = 'desc', footRow = null, rowClass = null, caption = '', pin = null, tools = true, all = null }) {
  const id = 'table-' + ++tableCount;
  const state = { all: all ?? matchMedia('(min-width: 900px)').matches, sortKey, sortDir };
  const hasExtra = columns.some((c) => c.extra);

  let draw = () => {
    const shown = columns.filter((c) => state.all || !c.extra);
    const column = columns.find((c) => c.key === state.sortKey);
    const ordered = column ? [...rows].sort(compare(column, state.sortDir)) : rows;
    const sorted = pin ? [...ordered.filter(pin), ...ordered.filter((r) => !pin(r))] : ordered;
    const cell = (c, row, tag = 'td') => {
      const side = c.left || c === shown[0] ? 'left' : '';
      return html`<${raw(tag)} class="${side} ${c.strong ? 'strong' : ''}">${cellValue(c, row, state)}</${raw(tag)}>`;
    };
    const head = shown.map((c) => {
      const sort = c.key === state.sortKey ? (state.sortDir === 'asc' ? 'ascending' : 'descending') : 'none';
      const side = c.left || c === shown[0] ? 'left' : '';
      const label = c.sortable === false ? c.label : html`<button type="button" data-sort="${c.key}">${c.label}</button>`;
      return html`<th scope="col" class="${side}" aria-sort="${sort}" ${c.title ? html`title="${c.title}"` : ''}>${label}</th>`;
    });
    mount(container, html`
      ${hasExtra && tools ? html`<div class="table-tools"><label class="check"><input type="checkbox" data-all ${state.all ? raw('checked') : ''}> Show all columns</label>${columns.some((c) => c.sortable !== false) ? html`<span class="muted">Tap a heading to sort</span>` : ''}</div>` : ''}
      <div class="table-wrap" tabindex="0" role="region" aria-label="${caption || 'Table'}">
        <table class="data" id="${id}">
          ${caption ? html`<caption class="sr-only">${caption}</caption>` : ''}
          <thead><tr>${head}</tr></thead>
          <tbody>${sorted.map((row) => html`<tr class="${rowClass ? rowClass(row) : ''}">${shown.map((c) => cell(c, row))}</tr>`)}</tbody>
          ${footRow ? html`<tfoot><tr>${shown.map((c) => cell(c, footRow))}</tr></tfoot>` : ''}
        </table>
      </div>`);
  };

  const fit = () => {
    const wrap = container.querySelector('.table-wrap');
    if (!wrap) return;
    wrap.classList.remove('scrolls');
    wrap.classList.toggle('scrolls', wrap.scrollWidth > wrap.clientWidth + 1);
  };
  const redraw = draw;
  draw = () => { redraw(); requestAnimationFrame(fit); };
  addEventListener('resize', fit);

  container.onclick = (event) => {
    const sortButton = event.target.closest('[data-sort]');
    if (!sortButton) return;
    const key = sortButton.dataset.sort;
    state.sortDir = state.sortKey === key && state.sortDir === 'desc' ? 'asc' : 'desc';
    if (state.sortKey !== key && columns.find((c) => c.key === key).left) state.sortDir = 'asc';
    state.sortKey = key;
    draw();
    container.querySelector('[data-sort="' + key + '"]')?.focus();
  };
  container.onchange = (event) => {
    if (!event.target.matches('[data-all]')) return;
    state.all = event.target.checked;
    draw();
    container.querySelector('[data-all]').focus();
  };
  draw();
  return { setAll(on) { state.all = Boolean(on); draw(); } };
}
