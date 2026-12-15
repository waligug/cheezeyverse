import { html, mount } from '../lib/dom.js?v=fe694eb2db';
import { rankMark, teamAbbr } from '../lib/format.js?v=33de6c4aba';
import { friendsOnly, mountFriendToggle, overallTag, withOverallRank } from '../lib/friend-filter.js?v=0df6534881';
import { decode, gameScore, trueShooting } from './calc.js?v=ecbfbfb59a';
import { qualifies, qualifyRules, ruleText } from './qualify.js?v=cdcf0eab6d';

export const LEADER_STATS = [
  { key: 'pts', label: 'PTS', long: 'Points' },
  { key: 'reb', label: 'REB', long: 'Rebounds' },
  { key: 'ast', label: 'AST', long: 'Assists' },
  { key: 'stl', label: 'STL', long: 'Steals' },
  { key: 'blk', label: 'BLK', long: 'Blocks' },
  { key: 'tpm', label: '3PM', long: 'Threes made' },
  { key: 'fg_pct', label: 'FG%', long: 'Field goal percentage', rate: true },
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
    .sort((a, b) => b.value - a.value || b.gp - a.gp);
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

export function leadersBoard(host, stats, teams, friendIds) {
  const rows = decode(stats).map((p) => withDerived({ ...p, friend: p.friend || friendIds.has(p.id) }));
  const rules = qualifyRules(stats);
  const anyFriendPlayed = rows.some((p) => p.friend && p.gp > 0);
  const state = { stat: 'pts', mode: 'pg', qualified: true, more: false, friends: friendsOnly() };

  mount(host, html`<section class="panel ldr" aria-labelledby="ldr-h">
    <div class="panel-title"><h2 id="ldr-h">League leaders</h2><span class="muted">${stats.season} season</span></div>
    <div class="ff-bar" id="ldr-ff"></div>
    <div class="ldr-ctl">
      <div class="seg ldr-stats" role="radiogroup" aria-label="Stat" id="ldr-stat">${LEADER_STATS.map((s) => html`
        <button type="button" role="radio" aria-checked="${s.key === state.stat}" data-stat="${s.key}" title="${s.long}">${s.label}</button>`)}</div>
      <div class="ldr-row">
        <div class="seg" role="radiogroup" aria-label="Per game or totals" id="ldr-mode">
          <button type="button" role="radio" data-mode="pg" aria-checked="true">Per game</button>
          <button type="button" role="radio" data-mode="tot" aria-checked="false">Totals</button>
        </div>
        <label class="check"><input type="checkbox" id="ldr-q" checked> Qualified only</label>
      </div>
      <p class="ldr-rule" id="ldr-rule"></p>
    </div>
    <ol class="ldr-list" id="ldr-list" aria-live="polite"></ol>
    <div id="ldr-foot"></div>
  </section>`);

  const list = host.querySelector('#ldr-list');
  const foot = host.querySelector('#ldr-foot');
  const rule = host.querySelector('#ldr-rule');
  const modeSeg = host.querySelector('#ldr-mode');

  const paint = () => {
    const def = LEADER_STATS.find((s) => s.key === state.stat);
    const everyone = rankPlayers(rows, { ...state, rules });
    const ranked = state.friends ? withOverallRank(everyone, (p) => p.friend) : everyone;
    const cut = state.more ? MORE : SHOWN;
    const shown = ranked.slice(0, cut);
    const top = everyone.length ? Math.max(everyone[0].value, 0) : 0;
    modeSeg.classList.toggle('off', !!def.rate);
    modeSeg.querySelectorAll('button').forEach((b) => { b.disabled = !!def.rate; });
    const count = state.friends ? ranked.length + ' of ' + everyone.length + ' players are friends.' : everyone.length + ' players.';
    rule.textContent = state.qualified
      ? 'Qualified: ' + ruleText(rules, def.rate ? 'fga' : null) + '. ' + count
      : 'Everyone with a game. ' + count;
    const none = !state.friends ? 'Nobody qualifies yet.'
      : state.qualified && anyFriendPlayed ? 'None of your friends qualify yet. Try turning off Qualified only.' : 'None of your friends have played in this league yet.';
    mount(list, shown.length ? shown.map((p, i) => rowHtml(p, i, def, state.mode, teams, top, state.friends)) : html`<li class="ldr-empty">${none}</li>`);
    const below = state.friends ? [] : ranked.map((p, i) => ({ ...p, rank: i + 1 })).filter((p) => p.friend && p.rank > cut);
    mount(foot, html`${ranked.length > SHOWN ? html`<button type="button" class="btn ghost small ldr-more" aria-expanded="${state.more}">${state.more ? 'Show top ' + SHOWN : 'Show top ' + Math.min(MORE, ranked.length)}</button>` : ''}
      ${below.length ? html`<div class="ldr-friends"><p class="adv-sub">Friends further down</p><ul>${below.map((p) => html`<li><span class="ldr-rank">${p.rank}</span>
        ${p.id ? html`<a href="player.html?id=${encodeURIComponent(p.id)}">${p.name}</a>` : p.name}<b>${valueText(def, state.mode, p.value)}</b></li>`)}</ul></div>` : ''}`);
  };

  host.onclick = (e) => {
    const s = e.target.closest('[data-stat]');
    const m = e.target.closest('[data-mode]');
    if (s) {
      state.stat = s.dataset.stat;
      host.querySelectorAll('[data-stat]').forEach((b) => b.setAttribute('aria-checked', b === s));
    } else if (m && !m.disabled) {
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
  mountFriendToggle(host.querySelector('#ldr-ff'), (on) => { state.friends = on; state.more = false; paint(); });
  paint();
}
