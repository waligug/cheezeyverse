import { esc, html } from '../lib/dom.js?v=fe694eb2db';
import { dealProgress, fanCount } from './model.js?v=cd59f55090';

const pts = (n) => `${n} pt${n === 1 ? '' : 's'}`;
const TIER = ['', 'Local', 'Regional', 'Big time'];
const ENDED = { done: 'Finished', dropped: 'Dropped', expired: 'Expired', passed: 'Passed' };

export function offerWindow(offer, nextSeq) {
  if (offer.expires_seq == null || nextSeq == null) return 'Open for now';
  const left = offer.expires_seq - nextSeq + 1;
  if (left <= 0) return 'Expired';
  return left === 1 ? 'Pick before the next sim' : `Open for ${left} more sims`;
}

function goalText(deal) {
  const g = deal.goal || {};
  return g.text ? `${g.text} for +${g.bonus ?? 1}` : '';
}

function dealCard(deal, page, kind) {
  const prog = dealProgress(deal);
  return html`<li class="fd-card tier-${deal.tier}">
    <div class="fd-top"><b>${deal.name}</b><span class="fd-tier">${TIER[deal.tier] || ''}</span></div>
    ${deal.blurb ? html`<p class="fd-pitch">${deal.blurb}</p>` : ''}
    <dl class="fd-facts"><div><dt>Pay</dt><dd>${pts(deal.pay)} a sim</dd></div><div><dt>Length</dt><dd>${deal.sims} sims</dd></div>
      <div><dt>Buzz</dt><dd>+${fanCount(deal.exposure)} fans a sim</dd></div></dl>
    ${goalText(deal) ? html`<p class="fd-goal"><b>Bonus goal:</b> ${goalText(deal)}${kind === 'active' ? html` <span class="muted">Hit ${deal.goals_hit || 0} time${deal.goals_hit === 1 ? '' : 's'}.</span>` : ''}</p>` : ''}
    ${kind === 'active' ? html`<div class="fd-prog"><div class="meter" role="progressbar" aria-label="${deal.name} progress" aria-valuenow="${prog.pct}" aria-valuemin="0" aria-valuemax="100"><span class="meter-fill" style="--w:${prog.pct}%"></span></div>
      <small>${deal.sims_left} of ${deal.sims} sims left. Paid ${pts(deal.paid || 0)} so far.</small></div>
      <button type="button" class="btn ghost small" data-drop="${deal.id}">Drop deal</button>` : ''}
    ${kind === 'offer' ? html`<p class="fd-when">${offerWindow(deal, page.next_seq)}</p>
      <button type="button" class="btn go" data-pick="${deal.id}" aria-label="Sign with ${deal.name}">Sign it</button>` : ''}
  </li>`;
}

export function manageHtml(page) {
  if (!page.owner) return '';
  if (!page.enabled) {
    return html`<section class="panel fm-off" aria-labelledby="h-manage"><div class="panel-title"><h2 id="h-manage">Sponsors</h2></div>
      <p>Sponsors are still lacing up. Offers show up here once fans go live.</p></section>`;
  }
  const active = (page.deals || []).filter((d) => d.status === 'active');
  const history = (page.deals || []).filter((d) => ['done', 'dropped'].includes(d.status)).slice(0, 8);
  const offers = (page.offers || []).filter((o) => offerWindow(o, page.next_seq) !== 'Expired');
  const full = active.length >= (page.slots || 1);
  return html`<section class="panel fd" aria-labelledby="h-manage">
    <div class="panel-title"><h2 id="h-manage">Your sponsors</h2><span class="muted">${active.length} of ${page.slots || 1} slot${page.slots === 1 ? '' : 's'} used</span></div>
    <p class="fd-status" role="status" aria-live="polite"></p>
    ${active.length ? html`<ul class="fd-list">${active.map((d) => dealCard(d, page, 'active'))}</ul>` : ''}
    ${offers.length ? html`<h3 class="fd-sub">Offers on the table</h3>
      ${full ? html`<p class="muted">Your slots are full. Drop a deal to sign a new one.</p>` : html`<p class="muted">Pick one. The rest walk away.</p>`}
      <ul class="fd-list offers ${full ? 'full' : ''}">${offers.map((o) => dealCard(o, page, 'offer'))}</ul>` : ''}
    ${!active.length && !offers.length ? html`<p class="fd-empty">No offers right now. Sponsors call every few sims once enough people know your name. Keep stacking big nights.</p>` : ''}
    ${history.length ? html`<details class="fd-history"><summary>Past deals (${history.length})</summary><ul>${history.map((d) => html`<li><b>${d.name}</b> <span>${ENDED[d.status]}</span> <span class="muted">Paid ${pts(d.paid || 0)}${d.drop_fans ? `, cost ${d.drop_fans} fans` : ''}</span></li>`)}</ul></details>` : ''}
  </section>`;
}

export function confirmBox({ title, text, yes, no = 'Never mind' }) {
  return new Promise((resolve) => {
    const dlg = document.createElement('dialog');
    dlg.className = 'fd-dialog';
    dlg.setAttribute('aria-label', title);
    dlg.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3><p>${esc(text)}</p><div class="fd-dialog-actions"><button class="btn go" value="yes">${esc(yes)}</button><button class="btn ghost" value="no">${esc(no)}</button></div></form>`;
    dlg.addEventListener('close', () => { resolve(dlg.returnValue === 'yes'); dlg.remove(); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

export function wireManage(root, getPage, { pick, drop, after }) {
  const say = (text, bad = false) => {
    const status = root.querySelector('.fd-status');
    if (status) { status.textContent = text; status.dataset.kind = bad ? 'bad' : 'good'; }
  };
  root.addEventListener('click', async (e) => {
    const pickBtn = e.target.closest('[data-pick]');
    const dropBtn = e.target.closest('[data-drop]');
    if (!pickBtn && !dropBtn) return;
    const id = Number((pickBtn || dropBtn).dataset.pick || (pickBtn || dropBtn).dataset.drop);
    if (pickBtn) {
      const page = getPage();
      const offer = page.offers.find((o) => o.id === id);
      const sure = await confirmBox({ title: `Sign with ${offer.name}?`, text: `${pts(offer.pay)} a sim for ${offer.sims} sims. Once you sign, the other offers walk.`, yes: 'Sign it' });
      if (!sure) return;
      try { await pick(id); await after(); say(`Signed with ${offer.name}. Smile for the billboard.`); } catch (err) { say(err.message || 'That did not work.', true); }
    } else {
      const page = getPage();
      const deal = page.deals.find((d) => d.id === id);
      const sure = await confirmBox({ title: `Drop ${deal.name}?`, text: `Walking away costs ${fanCount(page.drop_cost)} fans. People talk.`, yes: 'Drop it', no: 'Keep the deal' });
      if (!sure) return;
      try { await drop(id); await after(); say(`Dropped ${deal.name}. Lost ${fanCount(page.drop_cost)} fans.`); } catch (err) { say(err.message || 'That did not work.', true); }
    }
  });
}
