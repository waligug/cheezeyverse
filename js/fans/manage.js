import { esc, html, raw } from '../lib/dom.js?v=f1078e2427';
import { atLock, closedText, simState, syncClock } from '../me/due.js?v=6b138427d7';
import { gateButton } from '../lib/countdown.js?v=de97c88ce4';
import { dealProgress, fanCount } from './model.js?v=da44c21b66';

const pts = (n) => `${n} pt${n === 1 ? '' : 's'}`;
const TIER = ['', 'Local', 'Regional', 'Big time'];
const ENDED = { done: 'Finished', dropped: 'Dropped', expired: 'Expired', passed: 'Passed' };

export function offerWindow(offer, nextSeq) {
  if (offer.expires_seq == null || nextSeq == null) return 'Open for now';
  const left = offer.expires_seq - nextSeq + 1;
  if (left <= 0) return 'Expired';
  return left === 1 ? 'Pick before the next sim' : `Open for ${left} more sims`;
}

/** Signing and dropping go through the same sim lock as My Player. The page sends next_sim, sim_running and now;
 * an older payload has only next_seq, and no next_seq means no sim is scheduled. */
export function sponsorLock(page) {
  if (page.now && page.clockOffset == null) syncClock(page);
  const sim = { next_sim: page.next_sim ?? (page.next_seq != null ? { seq: page.next_seq, status: 'scheduled' } : null),
    sim_running: Boolean(page.sim_running), clockOffset: page.clockOffset };
  return closedText(sim, simState(sim));
}

/** Offers he can sign: not expired, and from his level (offers dealt before a promotion stay behind). */
export const liveOffers = (page) => (page.offers || []).filter((o) => offerWindow(o, page.next_seq) !== 'Expired'
  && (!o.level || !page.player?.level || o.level === page.player.level));
/** The database's slots-full flag when it sends one, else counted here. */
export const slotsFull = (page) => page.slots_full ?? (page.deals || []).filter((d) => d.status === 'active').length >= (page.slots || 1);
const activeDeal = (page, brand) => (page?.deals || []).some((d) => d.status === 'active' && d.brand_id === brand);

function goalText(deal) {
  const g = deal.goal || {};
  return g.text ? `${g.text} for +${g.bonus ?? 1}` : '';
}

function dealCard(deal, page, kind, shut = '', full = false) {
  const prog = dealProgress(deal);
  return html`<li class="fd-card tier-${deal.tier}">
    <div class="fd-top"><b>${deal.name}</b><span class="fd-tier">${TIER[deal.tier] || ''}</span></div>
    ${deal.blurb ? html`<p class="fd-pitch">${deal.blurb}</p>` : ''}
    <dl class="fd-facts"><div><dt>Pay</dt><dd>${pts(deal.pay)} a sim</dd></div><div><dt>Length</dt><dd>${deal.sims} sims</dd></div>
      <div><dt>Buzz</dt><dd>+${fanCount(deal.exposure)} fans a sim</dd></div></dl>
    ${goalText(deal) ? html`<p class="fd-goal"><b>Bonus goal:</b> ${goalText(deal)}${kind === 'active' ? html` <span class="muted">Hit ${deal.goals_hit || 0} time${deal.goals_hit === 1 ? '' : 's'}.</span>` : ''}</p>` : ''}
    ${kind === 'active' ? html`<div class="fd-prog"><div class="meter" role="progressbar" aria-label="${deal.name} progress" aria-valuenow="${prog.pct}" aria-valuemin="0" aria-valuemax="100"><span class="meter-fill" style="--w:${prog.pct}%"></span></div>
      <small>${deal.sims_left} of ${deal.sims} sims left. Paid ${pts(deal.paid || 0)} so far.</small></div>
      <button type="button" class="btn ghost small" data-drop="${deal.id}" ${shut ? raw('disabled') : ''}>Drop deal</button>` : ''}
    ${kind === 'offer' ? html`<p class="fd-when">${shut ? 'Paused for now. ' : ''}${offerWindow(deal, page.next_seq)}</p>
      <button type="button" class="btn go" data-pick="${deal.id}" aria-label="Sign with ${deal.name}" ${shut || full ? raw('disabled') : ''}>Sign it</button>` : ''}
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
  const offers = liveOffers(page);
  const full = slotsFull(page);
  const shut = sponsorLock(page);
  return html`<section class="panel fd" aria-labelledby="h-manage">
    <div class="panel-title"><h2 id="h-manage">Your sponsors</h2><span class="muted">${active.length} of ${page.slots || 1} slot${page.slots === 1 ? '' : 's'} used</span></div>
    <p class="fd-status" role="status" aria-live="polite" data-kind="${shut ? 'bad' : ''}">${shut}</p>
    ${active.length ? html`<ul class="fd-list">${active.map((d) => dealCard(d, page, 'active', shut))}</ul>` : ''}
    ${offers.length ? html`<h3 class="fd-sub">Offers on the table</h3>
      ${full ? html`<p class="muted">Your slots are full. Drop a deal to sign a new one.</p>` : html`<p class="muted">Pick one. The rest walk away.</p>`}
      <ul class="fd-list offers ${full ? 'full' : ''}">${offers.map((o) => dealCard(o, page, 'offer', shut, full))}</ul>` : ''}
    ${!active.length && !offers.length ? html`<p class="fd-empty">No offers right now. Sponsors call every few sims once enough people know your name. Keep stacking big nights.</p>` : ''}
    ${history.length ? html`<details class="fd-history"><summary>Past deals (${history.length})</summary><ul>${history.map((d) => html`<li><b>${d.name}</b> <span>${ENDED[d.status]}</span> <span class="muted">Paid ${pts(d.paid || 0)}${d.drop_fans ? `, cost ${d.drop_fans} fans` : ''}</span></li>`)}</ul></details>` : ''}
  </section>`;
}

export function confirmBox({ title, text, yes, no = 'Never mind', check = null }) {
  return new Promise((resolve) => {
    const dlg = document.createElement('dialog');
    dlg.className = 'fd-dialog';
    dlg.setAttribute('aria-label', title);
    dlg.innerHTML = `<form method="dialog"><h3>${esc(title)}</h3><p>${esc(text)}</p><p class="fd-status fd-why" data-kind="bad" role="status" aria-live="assertive" hidden></p><div class="fd-dialog-actions"><button class="btn go" value="yes">${esc(yes)}</button><button class="btn ghost" value="no">${esc(no)}</button></div></form>`;
    const go = dlg.querySelector('[value="yes"]');
    const gate = gateButton(go, dlg.querySelector('.fd-why'), check);
    go.addEventListener('click', (e) => { if (gate.run()) e.preventDefault(); });
    dlg.addEventListener('close', () => { gate.stop(); resolve(dlg.returnValue === 'yes' && !gate.run()); dlg.remove(); });
    document.body.append(dlg);
    dlg.showModal();
  });
}

export function wireManage(root, getPage, { pick, drop, after }) {
  const say = (text, bad = false) => {
    const status = root.querySelector('.fd-status');
    if (status) { status.textContent = text; status.dataset.kind = bad ? 'bad' : 'good'; }
  };
  // A refusal means the page was out of date: reload it so the buttons match, then say why.
  const refused = async (err, stood) => {
    try { await after(); } catch { /* keep the old view */ }
    say(`${err.message || 'That did not work.'} ${stood(getPage())}`, true);
  };
  const lock = () => sponsorLock(getPage());
  const signShut = () => lock() || (slotsFull(getPage()) ? 'Your slots are full. Drop a deal to sign a new one.' : '');
  // At the sim's start time the buttons lock without a reload.
  atLock(getPage() || {}, () => {
    root.querySelectorAll('[data-pick],[data-drop]').forEach((b) => { b.disabled = true; });
    say(sponsorLock(getPage()) || 'The sim is about to run. This opens again after it.', true);
    root.querySelectorAll('.fd-when').forEach((w) => { if (!w.textContent.startsWith('Paused')) w.textContent = 'Paused for now. ' + w.textContent; });
  });
  root.addEventListener('click', async (e) => {
    const pickBtn = e.target.closest('[data-pick]');
    const dropBtn = e.target.closest('[data-drop]');
    if (!pickBtn && !dropBtn) return;
    const id = Number((pickBtn || dropBtn).dataset.pick || (pickBtn || dropBtn).dataset.drop);
    if (pickBtn) {
      const page = getPage();
      const offer = page.offers.find((o) => o.id === id);
      const sure = await confirmBox({ title: `Sign with ${offer.name}?`, text: `${pts(offer.pay)} a sim for ${offer.sims} sims. Once you sign, the other offers walk.`, yes: 'Sign it', check: signShut });
      if (!sure) return;
      const stood = (p) => (activeDeal(p, offer.brand_id) ? `${offer.name} is signed.` : `${offer.name} is not signed. Your deals stay as they were.`);
      if (signShut()) return refused(new Error(signShut()), stood);
      try { await pick(id); await after(); say(`Signed with ${offer.name}. Smile for the billboard.`); } catch (err) { await refused(err, stood); }
    } else {
      const page = getPage();
      const deal = page.deals.find((d) => d.id === id);
      const sure = await confirmBox({ title: `Drop ${deal.name}?`, text: `Walking away costs ${fanCount(page.drop_cost)} fans. People talk.`, yes: 'Drop it', no: 'Keep the deal', check: lock });
      if (!sure) return;
      const stood = (p) => (activeDeal(p, deal.brand_id) ? `${deal.name} is still your sponsor. No fans lost.` : `${deal.name} is gone.`);
      if (lock()) return refused(new Error(lock()), stood);
      try { await drop(id); await after(); say(`Dropped ${deal.name}. Lost ${fanCount(page.drop_cost)} fans.`); } catch (err) { await refused(err, stood); }
    }
  });
}
