import { html, mount } from '../lib/dom.js?v=f1078e2427';
import { rankMark, teamAbbr } from '../lib/format.js?v=017155518b';
import { friendsOnly, mountFriendToggle, overallTag, withOverallRank } from '../lib/friend-filter.js?v=c4db9f2922';
import { GMSC_HINT, decode, gameScore, trueShooting } from './calc.js?v=0a6a3202cb';
import { qualifies, qualifyRules, ruleText } from './qualify.js?v=cdcf0eab6d';

export const LEADER_STATS = [
  { key: 'pts', label: 'PTS', long: 'Points' },
  { key: 'reb', label: 'REB', long: 'Rebounds' },
  { key: 'ast', label: 'AST', long: 'Assists' },
  { key: 'stl', label: 'STL', long: 'Steals' },
  { key: 'blk', label: 'BLK', long: 'Blocks' },
  { key: 'tpm', label: '3PM', long: 'Threes made' },
  { key: 'fg_pct', label: 'FG%', long: 'Field goal percentage', head: 'Field goal %', rate: true },
  { key: 'ts', label: 'TS%', long: 'True shooting', rate: true },
  { key: 'gmsc', label: 'GmSc', long: 'Game score' },
];
const SHOWN = 10;
const MORE = 25;

function withDerived(p) {
  return { ...p, fg_pct: p.fga ? p.fgm / p.fga : null, ts: trueShooting(p), gmsc: gameScore(p) };
}

export function rankPlayers(rows, { stat, mode, qualified, rules }) {
  const def = LEADER_STATS.find((s) => s.key === stat);
  const value = (p) => {
    if (def.rate) return p[stat];
    return mode === 'tot' ? p[stat] : p[stat] / p.gp;
  };
  const ok = (p) => p.gp > 0 && (!qualified || qualifies(p, rules, def.rate ? 'fga' : null));
  return rows.filter(ok).map((p) => ({ ...p, value: value(p) })).filter((p) => p.value != null)
    .sort((a, b) => b.value - a.value || b.gp - a.gp || byKey(a, b));
}

// The same order as engine/cv/export/qualify.py rank_key: ties go to the stable player key, never to row order.
function byKey(a, b) {
  const x = String(a.sid ?? ''), y = String(b.sid ?? '');
  return x < y ? -1 : x > y ? 1 : 0;
}

function valueText(def, mode, v) {
  if (def.rate) return (v * 100).toFixed(1) + '%';
  return mode === 'tot' ? Math.round(v).toLocaleString() : v.toFixed(1);
}

function rowHtml(p, i, def, mode, teams, top, onlyFriends) {
  const name = p.id ? html`<a class="ldr-name" href="player.html?id=${encodeURIComponent(p.id)}">${p.name}</a>` : html`<span class="ldr-name plain">${p.name}</span>`;
  const w = top > 0 ? Math.max(2, (p.value / top) * 100) : 0;
  return html`<li class="${p.friend ? 'is-friend' : ''}">
    ${rankMark(i + 1, 'ldr-rank')}
    <span class="ldr-who">${name}<span class="ldr-meta">${teamAbbr(teams, p.team)} <span class="dotsep"></span> ${p.pos} <span class="dotsep"></span> ${p.gp} GP${onlyFriends ? overallTag(p.overall) : p.friend ? html` <span class="badge friend">Friend</span>` : ''}</span></span>
    <b class="ldr-val">${valueText(def, mode, p.value)}</b>
    <span class="ldr-bar" style="--w:${w.toFixed(1)}%" aria-hidden="true"></span></li>`;
}

/** only: true or false forces the audience for this visit (an explicit link), undefined uses the saved choice. */
export function leadersBoard(host, stats, teams, friendIds, { only, onAudience } = {}) {
  const rows = decode(stats).map((p) => withDerived({ ...p, friend: p.friend || friendIds.has(p.id) }));
  const rules = qualifyRules(stats);
  const anyFriendPlayed = rows.some((p) => p.friend && p.gp > 0);
  const state = { stat: 'pts', mode: 'pg', qualified: true, more: false, friends: only ?? friendsOnly(undefined, anyFriendPlayed) };

  mount(host, html`<section class="panel ldr" aria-labelledby="ldr-h">
    <div class="ldr-top">
      <h2 id="ldr-h"></h2>
      <div id="ldr-ff"></div>
    </div>
    <div class="ldr-stats" role="radiogroup" aria-label="Stat" id="ldr-stat">${LEADER_STATS.map((s) => html`
      <button type="button" role="radio" aria-checked="${s.key === state.stat}" tabindex="${s.key === state.stat ? 0 : -1}" data-stat="${s.key}" title="${s.long}">${s.label}</button>`)}</div>
    <div class="ldr-row"><p class="ldr-rule" id="ldr-rule"></p>
      <button type="button" class="ldr-opt" aria-expanded="false" aria-controls="ldr-opts">Options<span class="st-caret" aria-hidden="true"></span></button></div>
    <div class="ldr-opts" id="ldr-opts" hidden>
      <div class="seg st-mode" role="radiogroup" aria-label="Per game or totals" id="ldr-mode">
        <button type="button" role="radio" data-mode="pg" aria-checked="true">Per game</button>
        <button type="button" role="radio" data-mode="tot" aria-checked="false">Totals</button>
      </div>
      <label class="check ldr-q"><input type="checkbox" id="ldr-q" checked> Qualified only</label>
    </div>
    <p class="ldr-key" id="ldr-key" hidden></p>
    <ol class="ldr-list" id="ldr-list" aria-live="polite"></ol>
    <div id="ldr-foot"></div>
  </section>`);

  const list = host.querySelector('#ldr-list');
  const foot = host.querySelector('#ldr-foot');
  const rule = host.querySelector('#ldr-rule');
  const modeSeg = host.querySelector('#ldr-mode');
  const statSeg = host.querySelector('#ldr-stat');
  const optBtn = host.querySelector('.ldr-opt');
  const opts = host.querySelector('#ldr-opts');

  const paint = () => {
    const def = LEADER_STATS.find((s) => s.key === state.stat);
    const everyone = rankPlayers(rows, { ...state, rules });
    const ranked = state.friends ? withOverallRank(everyone, (p) => p.friend) : everyone;
    const cut = state.more ? MORE : SHOWN;
    const shown = ranked.slice(0, cut);
    const top = everyone.length ? Math.max(everyone[0].value, 0) : 0;
    modeSeg.classList.toggle('off', !!def.rate);
    modeSeg.querySelectorAll('button').forEach((b) => { b.disabled = !!def.rate; });
    host.querySelector('#ldr-h').textContent = def.head || def.long;
    const unit = def.rate ? 'Percent' : state.mode === 'tot' ? 'Totals' : 'Per game';
    const count = everyone.length + (everyone.length === 1 ? ' player' : ' players');
    rule.textContent = [unit, state.qualified ? ruleText(rules, def.rate ? 'fga' : null) : 'Everyone with a game', count].join(' · ') + (def.key === 'gmsc' ? '. ' + GMSC_HINT : '');
    const key = host.querySelector('#ldr-key');
    const best = state.friends && shown[0];
    key.hidden = !best;
    if (best) mount(key, html`<b>${best.name}</b> is 1st among friends${best.overall ? html` and <span class="ff-overall">#${best.overall} overall</span>` : ''}.`);
    const none = !state.friends ? 'Nobody qualifies yet.'
      : state.qualified && anyFriendPlayed ? 'None of your friends qualify yet. Try turning off Qualified only in Options.' : 'None of your friends have played in this league yet.';
    mount(list, shown.length ? shown.map((p, i) => rowHtml(p, i, def, state.mode, teams, top, state.friends)) : html`<li class="ldr-empty">${none}</li>`);
    const below = state.friends ? [] : ranked.map((p, i) => ({ ...p, rank: i + 1 })).filter((p) => p.friend && p.rank > cut);
    mount(foot, html`${ranked.length > SHOWN ? html`<button type="button" class="btn ghost small ldr-more" aria-expanded="${state.more}">${state.more ? 'Show top ' + SHOWN : 'Show top ' + Math.min(MORE, ranked.length)}</button>` : ''}
      ${below.length ? html`<div class="ldr-friends"><p class="adv-sub">Friends further down</p><ul>${below.map((p) => html`<li><span class="ldr-rank">${p.rank}</span>
        ${p.id ? html`<a href="player.html?id=${encodeURIComponent(p.id)}">${p.name}</a>` : p.name}<b>${valueText(def, state.mode, p.value)}</b></li>`)}</ul></div>` : ''}`);
  };

  const pickStat = (s, focus) => {
    state.stat = s.dataset.stat;
    statSeg.querySelectorAll('[data-stat]').forEach((b) => { b.setAttribute('aria-checked', b === s); b.tabIndex = b === s ? 0 : -1; });
    if (focus) s.focus();
    s.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    paint();
  };
  statSeg.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const all = [...statSeg.querySelectorAll('[data-stat]')];
    const at = all.findIndex((b) => b.getAttribute('aria-checked') === 'true');
    pickStat(all[(at + step + all.length) % all.length], true);
  };
  const edge = () => statSeg.classList.toggle('at-end', statSeg.scrollLeft + statSeg.clientWidth >= statSeg.scrollWidth - 2);
  statSeg.addEventListener('scroll', edge, { passive: true });
  requestAnimationFrame(edge);
  host.onclick = (e) => {
    const s = e.target.closest('[data-stat]');
    const m = e.target.closest('[data-mode]');
    if (s) return pickStat(s, false);
    if (e.target.closest('.ldr-opt')) {
      const open = opts.hidden;
      opts.hidden = !open;
      optBtn.setAttribute('aria-expanded', String(open));
      return;
    }
    if (m && !m.disabled) {
      state.mode = m.dataset.mode;
      modeSeg.querySelectorAll('[data-mode]').forEach((b) => b.setAttribute('aria-checked', b === m));
    } else if (e.target.closest('.ldr-more')) {
      state.more = !state.more;
      paint();
      host.querySelector('.ldr-more')?.focus();
      return;
    } else return;
    paint();
  };
  host.querySelector('#ldr-q').onchange = (e) => { state.qualified = e.target.checked; paint(); };
  const ff = host.querySelector('#ldr-ff');
  mountFriendToggle(ff, (on) => { state.friends = on; state.more = false; onAudience?.(on); paint(); }, { fallback: anyFriendPlayed, label: 'Show leaders for' });
  if (only != null) ff.querySelectorAll('[data-ff]').forEach((b) => b.setAttribute('aria-checked', String((b.dataset.ff === 'friends') === only)));
  paint();
}
