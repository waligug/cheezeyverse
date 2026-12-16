import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { lockLine, pickState } from './due.js?v=6b138427d7';

const ORD = ['th', 'st', 'nd', 'rd'];
const ordinal = (n) => n + (ORD[(n % 100 > 10 && n % 100 < 14) ? 0 : n % 10] || 'th');
const ROLES = [[4, 'Starter'], [-4, 'Rotation'], [-Infinity, 'Bench']];

function hash(text) {
  let h = 7;
  for (const c of String(text)) h = (h * 31 + c.charCodeAt(0)) | 0;
  return Math.abs(h);
}

function overall(ratings) {
  const vals = Object.entries(ratings || {}).filter(([k]) => !['3pUsage', 'Fouling'].includes(k)).map(([, v]) => Number(v));
  return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : 45;
}

export function offerFacts(offer, ctx) {
  const team = ctx.teams[offer.team] || {};
  const table = ctx.collegeStandings?.teams || [];
  const row = table.find((t) => t.team === offer.team);
  const div = table.filter((t) => t.division === team.division).sort((a, b) => b.pct - a.pct);
  const place = row ? div.indexOf(row) + 1 : 0;
  const pct = row ? row.pct : 0.5;
  const d = offer.details || {};
  const edge = overall(ctx.me.player.ratings) - (34 + pct * 14) + (hash(offer.team + ctx.me.player.first_name) % 7) - 3;
  const role = d.role || ROLES.find(([min]) => edge >= min)[1];
  const fit = Math.round(Math.max(18, Math.min(97, d.fit ?? 60 + edge * 3 + (hash(offer.team) % 9))));
  return { team, row, place, role, fit };
}

export function pitchFor(offer, ctx) {
  const lines = ctx.data?.college_pitches?.[offer.team];
  const p = ctx.me.player;
  if (!lines?.length) return offer.pitch || '';
  const team = ctx.teams[offer.team];
  const fill = { pos: p.position || 'player', name: p.first_name, team: team?.nickname || offer.team };
  return lines[hash(offer.team + p.first_name + p.last_name) % lines.length].replace(/\{(\w+)\}/g, (all, k) => fill[k] ?? all);
}

function fitWord(fit) {
  return fit >= 80 ? 'Great fit' : fit >= 62 ? 'Good fit' : fit >= 45 ? 'Okay fit' : 'Long shot';
}

function crest(team, id) {
  const tag = (team.abbrev || id || '').slice(0, 3);
  return html`<span class="crest" style="--tc:${team.color || 'var(--college)'}" aria-hidden="true">${tag}</span>`;
}

function offerCard(o, ctx, picked, shut) {
  const { team, row, place, role, fit } = offerFacts(o, ctx);
  const mine = o.status === 'picked';
  const state = picked ? (mine ? 'mine' : 'passed') : '';
  const name = team.city ? team.city + ' ' + team.nickname : o.team;
  const pitch = pitchFor(o, ctx);
  return html`<article class="offer-card ${state}" style="--tc:${team.color || 'var(--college)'}" data-offer-card="${o.id}">
    <div class="oc-band">${crest(team, o.team)}${mine ? html`<span class="oc-flag">Committed</span>` : ''}</div>
    <div class="oc-body">
      <p class="oc-div">College · Division ${team.division ?? '?'}</p>
      <h3 class="oc-name"><span>${team.city || o.team}</span>${team.nickname || ''}</h3>
      <span class="oc-role role-${role.toLowerCase()}">${role}</span>
      <div class="oc-fit"><div class="oc-fit-top"><span>${fitWord(fit)}</span><b class="num">${fit}</b></div><span class="meter" role="img" aria-label="Fit ${fit} out of 100"><i style="width:${fit}%"></i></span></div>
      <dl class="oc-facts">
        <div><dt>Record</dt><dd class="num">${row ? row.w + '-' + row.l : 'New'}${place ? html` <small>${ordinal(place)} in div</small>` : ''}</dd></div>
        <div><dt>Home court</dt><dd>${team.arena || 'TBD'}</dd></div>
      </dl>
      ${pitch ? html`<p class="oc-pitch">"${pitch}"</p>` : ''}
    </div>
    <div class="oc-foot">${picked
      ? html`<span class="oc-done">${mine ? 'This is your school' : 'Passed'}</span>`
      : html`<button type="button" class="btn green" data-offer="${o.id}" data-team="${name}" ${shut ? raw('disabled') : ''}>Commit</button>`}</div>
  </article>`;
}

export function collegeSection(ctx) {
  const offers = ctx.me.college_offers || [];
  if (!offers.length || ctx.me.player.level !== 'prep') return '';
  const picked = offers.find((o) => o.status === 'picked');
  const shut = picked ? '' : lockLine(pickState(ctx.me), ctx.me);
  const name = picked ? (ctx.teams[picked.team] ? ctx.teams[picked.team].city + ' ' + ctx.teams[picked.team].nickname : picked.team) : '';
  return html`<section class="panel college" aria-labelledby="h-college" id="college">
    <div class="panel-title"><h2 id="h-college">College offers</h2><span class="muted">${picked ? 'Decided' : offers.length + ' schools'}</span></div>
    <p class="college-sub">${picked ? html`You're going to <b>${name}</b>. See you on campus.` : shut || 'Pick where you play next year. This one is for keeps.'}</p>
    <div class="offer-row ${picked ? 'decided' : ''}" id="offer-row">${offers.map((o) => offerCard(o, ctx, picked, shut))}</div>
    ${offers.length > 1 ? html`<div class="offer-dots" aria-hidden="true">${offers.map((o, i) => html`<i class="${i ? '' : 'on'}"></i>`)}</div>` : ''}
  </section>`;
}

export function wireOffers(root) {
  const row = root.querySelector('#offer-row');
  const dots = [...root.querySelectorAll('.offer-dots i')];
  if (!row || !dots.length) return;
  const cards = [...row.children];
  const mark = () => {
    const mid = row.scrollLeft + row.clientWidth / 2;
    let best = 0;
    cards.forEach((c, i) => { if (Math.abs(c.offsetLeft - row.offsetLeft + c.offsetWidth / 2 - mid) < Math.abs(cards[best].offsetLeft - row.offsetLeft + cards[best].offsetWidth / 2 - mid)) best = i; });
    dots.forEach((d, i) => d.classList.toggle('on', i === best));
  };
  row.addEventListener('scroll', () => requestAnimationFrame(mark), { passive: true });
}
