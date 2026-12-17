import { html, mount, raw } from '../lib/dom.js?v=f1078e2427';
import { ratingLabel } from '../lib/format.js?v=017155518b';
import { renderAvatar } from '../join/avatar.js?v=7c815eeba1';
import { dueCount, todoList } from './todo.js?v=8572b07ad0';
import { seenValue, writeSeen } from './recap.js?v=da524e0c17';

const signed = (n) => (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n).toLocaleString();
const still = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

function tile(label, value, tone) {
  if (value == null) return '';
  return html`<div class="rc-tile ${tone}"><b class="num" data-count="${value}">${signed(value)}</b><span>${label}</span></div>`;
}

function gamesBlock(g, teams) {
  if (!g) return '';
  if (!g.played) {
    return html`<section class="rc-sec"><h3>On the court</h3><p class="rc-quiet">No minutes this sim. ${g.games} ${g.games === 1 ? 'game' : 'games'} on the bench. Minutes are earned, so keep stacking skills.</p></section>`;
  }
  const top = Math.max(10, ...g.bars.map((b) => b.pts));
  const opp = (id) => teams?.[id]?.nickname || id;
  const b = g.best;
  return html`<section class="rc-sec">
    <div class="rc-row"><h3>On the court</h3><span class="rc-rec">${g.played < g.games ? `Played ${g.played} of ${g.games} · ` : ''}Team ${g.wins}-${g.losses}</span></div>
    <div class="rc-avgs"><span><b class="num">${g.avg.pts}</b>pts</span><span><b class="num">${g.avg.reb}</b>reb</span><span><b class="num">${g.avg.ast}</b>ast</span><span><b class="num">${g.avg.min}</b>min</span></div>
    <div class="rc-bars" role="img" aria-label="Points each game: ${g.bars.map((x) => x.pts).join(', ')}">${g.bars.map((x, i) => html`<i class="${x.won ? 'w' : 'l'} ${x.dnp ? 'dnp' : ''}" style="--h:${Math.max(4, Math.round((x.pts / top) * 100))}%;--j:${i}" title="${x.dnp ? 'Bench' : x.pts + ' pts'} vs ${opp(x.opp)}"></i>`)}</div>
    <p class="rc-legend"><span><i class="w"></i>Win</span><span><i class="l"></i>Loss</span>${g.played < g.games ? html`<span><i class="dnp"></i>Bench</span>` : ''}<span class="muted">Points each game</span></p>
    ${b ? html`<p class="rc-best"><span>Best night</span><b>${b.pts} pts, ${b.reb} reb, ${b.ast} ast</b> ${b.home ? 'vs' : 'at'} ${opp(b.opp)}. ${b.won ? 'Won' : 'Lost'} ${b.tm}-${b.op}.</p>` : ''}
  </section>`;
}

function ratingsBlock(r) {
  if (!r.moves.length) return '';
  const shown = r.moves.length > 8 ? [...r.moves.filter((m) => m.diff > 0).slice(0, 6), ...r.moves.filter((m) => m.diff < 0).slice(-2)] : r.moves;
  return html`<section class="rc-sec"><h3>Ratings that moved</h3>
    <ul class="rc-chips">${shown.map((m) => html`<li class="${m.diff > 0 ? 'up' : 'down'}"><b>${signed(m.diff)}</b>${ratingLabel(m.key)}<small>${m.value}</small></li>`)}</ul>
  </section>`;
}

function pointsBlock(p) {
  if (!p.rows.length) return '';
  return html`<section class="rc-sec"><h3>Where your skill points came from</h3>
    <ul class="rc-pay">${p.rows.map((r) => html`<li><span>${r.label}</span><b class="${r.delta < 0 ? 'down' : ''}">${signed(r.delta)}</b></li>`)}</ul>
  </section>`;
}

function fansBlock(f) {
  if (!f?.moment) return '';
  return html`<section class="rc-sec"><h3>The fans noticed</h3><p class="rc-quote">${f.moment}</p></section>`;
}

function cardsBlock(cards) {
  if (!cards.length) return '';
  return html`<section class="rc-sec"><h3>${cards.length > 1 ? 'Your cards played out' : 'Your card played out'}</h3>
    ${cards.map((d) => html`<p class="rc-card"><b>${d.title || 'Your choice'}</b>${d.result?.text || ''}</p>`)}
    <a class="rc-link" href="#outcomes" data-recap-go="#outcomes">See the details</a>
  </section>`;
}

function body(ctx, recap) {
  const p = ctx.me.player;
  const todos = dueCount(todoList(ctx.me, ctx.index, ctx.summer));
  const tiles = html`<div class="rc-tiles">${tile('skill points', recap.points.rows.length ? recap.points.total : null, 'gold')}${tile('fans', recap.fans ? recap.fans.gain : null, 'aqua')}${tile('overall', recap.ratings.ovr || null, 'sky')}</div>`;
  const blocks = [gamesBlock(recap.games, ctx.teams), tiles, ratingsBlock(recap.ratings), pointsBlock(recap.points), fansBlock(recap.fans), cardsBlock(recap.cards)].filter(Boolean);
  return html`<button type="button" class="rc-x" data-recap-close aria-label="Close">${raw('<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>')}</button>
    <header class="rc-head rc-in" style="--i:0"><div class="rc-av" id="rc-av"></div>
      <div><p class="rc-kicker">While you were away</p><h2 id="recap-h">${recap.title}</h2><p class="rc-sub">${p.first_name} ${p.last_name}${recap.kicker ? ' · ' + recap.kicker : ''}</p></div></header>
    ${blocks.map((b, i) => html`<div class="rc-in" style="--i:${i + 1}">${b}</div>`)}
    <footer class="rc-foot rc-in" style="--i:${blocks.length + 1}">
      ${todos ? html`<button type="button" class="btn ghost" data-recap-go="#me-todo">${todos} due</button>` : ''}
      <button type="button" class="btn go" data-recap-close>Let's go</button>
    </footer>`;
}

function countUp(root) {
  if (still()) return;
  root.querySelectorAll('[data-count]').forEach((el, n) => {
    const end = Number(el.dataset.count);
    if (!end) return;
    const start = performance.now() + 260 + n * 90;
    const step = (t) => {
      const k = Math.min(1, Math.max(0, (t - start) / 900));
      el.textContent = signed(Math.round(end * (1 - Math.pow(1 - k, 3))));
      if (k < 1) requestAnimationFrame(step);
    };
    el.textContent = '0';
    requestAnimationFrame(step);
  });
}

export function openRecap(ctx) {
  const recap = ctx.recap;
  if (!recap || document.querySelector('.recap')) return;
  const dlg = document.createElement('dialog');
  dlg.className = 'recap';
  dlg.setAttribute('aria-labelledby', 'recap-h');
  const inner = document.createElement('div');
  inner.className = 'rc-inner';
  mount(inner, body(ctx, recap));
  dlg.append(inner);
  document.body.append(dlg);
  const p = ctx.me.player;
  renderAvatar(dlg.querySelector('#rc-av'), { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 64, { crop: 'bust', label: p.first_name });
  writeSeen(p.id, seenValue(recap.simId, ctx.recapFresh));
  let closing = false;
  const close = (go) => {
    if (closing) return;
    closing = true;
    dlg.classList.add('out');
    setTimeout(() => {
      dlg.close();
      dlg.remove();
      if (go) document.querySelector(go)?.scrollIntoView({ behavior: still() ? 'auto' : 'smooth', block: 'start' });
    }, still() ? 0 : 240);
  };
  dlg.addEventListener('cancel', (e) => { e.preventDefault(); close(); });
  dlg.addEventListener('click', (e) => {
    if (e.target === dlg) return close();
    const go = e.target.closest('[data-recap-go]');
    if (go) { e.preventDefault(); return close(go.dataset.recapGo); }
    if (e.target.closest('[data-recap-close]')) close();
  });
  dlg.showModal();
  dlg.querySelector('.rc-foot .go').focus({ preventScroll: true });
  countUp(dlg);
}
