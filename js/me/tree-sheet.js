import { html, mount } from '../lib/dom.js?v=f1078e2427';
import { LEVEL_NAME, closesFor } from './rules.js?v=a92b5e133b';
import { iconUrl, nodeIcon, openSheet } from './ui.js?v=08f9c71f49';
import { effectText } from './spend-ui.js?v=709882ffed';

const KIND_TEXT = {
  path: 'Path pick. The biggest choice in the tree.',
  specialty: 'Specialty. One per career, inside your path.',
  signature: 'Signature move. You only get one.',
};
const STATE_TEXT = { owned: 'Yours', buyable: 'Ready', expensive: 'Save up', locked: 'Locked', blocked: 'Closed', later: 'Later' };

function list(names) {
  if (names.length < 3) return names.join(' and ');
  return names.slice(0, -1).join(', ') + ' and ' + names[names.length - 1];
}

function sheetHtml(ctx, node, st, stage) {
  const owned = new Set(ctx.me.nodes);
  const closes = st.state === 'owned' ? [] : closesFor(node, owned, ctx.index);
  const where = node.path && node.path !== 'core' ? ctx.index.paths.get(node.path)?.name : 'Core';
  const points = ctx.me.player.points ?? 0;
  return html`<div class="node-sheet st-${st.state}">
    <div class="ns-head">
      <span class="ns-orb ${node.kind !== 'node' ? 'big' : ''}"><img src="${iconUrl(nodeIcon(node))}" alt="" width="48" height="48"></span>
      <div><p class="ns-kicker">${where || 'Any path'} · ${LEVEL_NAME[node.level]}</p><h3>${node.name}</h3></div>
    </div>
    ${KIND_TEXT[node.kind] ? html`<p class="ns-kind">${KIND_TEXT[node.kind]}</p>` : ''}
    <p class="ns-text">${node.text}</p>
    ${st.state === 'owned' ? '' : html`<p class="ns-effect">${effectText(node, ctx.me.player.ratings || {})}</p>`}
    <div class="ns-facts">
      <span class="ns-state st-${st.state}">${STATE_TEXT[st.state]}</span>
      <span>${st.state === 'owned' ? 'You have this.' : st.reason}</span>
    </div>
    ${closes.length ? html`<p class="ns-closes"><b>Taking this closes:</b> ${list(closes)}.</p>` : ''}
    ${st.state === 'owned' ? '' : html`<p class="ns-cost"><b class="num">${st.cost ?? node.cost}</b> skill points <span class="muted">· you have ${points}</span></p>`}
    <div class="sheet-actions">${actions(st, node, closes, stage)}</div>
  </div>`;
}

function actions(st, node, closes, stage) {
  if (st.state === 'owned') return html`<button type="button" class="btn ghost" data-close>Nice</button>`;
  if (st.state !== 'buyable') return html`<button type="button" class="btn" disabled>${STATE_TEXT[st.state]}</button>`;
  if (stage === 'busy') return html`<button type="button" class="btn go" disabled>Taking it...</button>`;
  if (stage === 'confirm') {
    return html`<p class="ns-sure">This can't be undone unless you respec later. Still want it?</p>
      <button type="button" class="btn go" data-buy>Yes, take it</button><button type="button" class="btn ghost" data-back>Let me think</button>`;
  }
  return html`<button type="button" class="btn go" data-buy="${closes.length ? 'ask' : ''}">Take it for ${st.cost ?? node.cost} skill points</button>`;
}

/** After a buy the receipt sits in the spend box. The balance flashes where he is looking, and screen readers hear the receipt once. */
function boughtNote(text) {
  document.querySelectorAll('#me-points, .spend-bal .num').forEach((el) => {
    el.classList.remove('flash');
    void el.offsetWidth;
    el.classList.add('flash');
  });
  let live = document.getElementById('buy-live');
  if (!live) {
    live = document.createElement('p');
    live.id = 'buy-live';
    live.className = 'sr-only';
    live.setAttribute('role', 'status');
    document.body.append(live);
  }
  live.textContent = text || '';
}

export function openNodeSheet(ctx, node, st, buy) {
  const sheet = openSheet('', { label: node.name });
  const draw = (stage) => {
    mount(sheet.body, sheetHtml(ctx, node, st, stage));
    sheet.body.querySelector('.btn:not(:disabled)')?.focus({ preventScroll: true });
  };
  sheet.body.addEventListener('click', async (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    if (btn.matches('[data-close]')) return sheet.close();
    if (btn.matches('[data-back]')) return draw('start');
    if (!btn.matches('[data-buy]')) return;
    if (btn.dataset.buy === 'ask') return draw('confirm');
    draw('busy');
    const ok = await buy(node);
    if (ok) {
      sheet.close();
      boughtNote(ctx.lastBuy);
    } else draw('start');
  });
  draw('start');
}
