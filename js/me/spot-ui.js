import { html } from '../lib/dom.js?v=f1078e2427';
import { getJson } from '../lib/data.js?v=4887853df1';
import { oneDecimal } from '../lib/format.js?v=017155518b';
import { SKILL_WORD } from './scout.js?v=242841ed08';

const KEYS = {
  PG: ['Handling', 'Passing', 'Quickness', 'PerimeterDefense'],
  SG: ['3pShot', 'JumpShot', 'PerimeterDefense', 'Handling'],
  SF: ['JumpShot', 'InsideScoring', 'PerimeterDefense', 'Quickness'],
  PF: ['InsideScoring', 'DReb', 'PostDefense', 'Strength'],
  C: ['InsideScoring', 'Blocking', 'DReb', 'PostDefense'],
};
const NEAR = { PG: ['SG'], SG: ['PG', 'SF'], SF: ['SG', 'PF'], PF: ['SF', 'C'], C: ['PF'] };
const ORD = (n) => n + ((n % 100 > 10 && n % 100 < 14) ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] || 'th');

function seasonRow(pub) {
  return pub?.current?.gp ? pub.current : (pub?.seasons || []).slice(-1)[0] || null;
}

async function boxes(level, team) {
  const sched = await getJson('leagues/' + level + '/schedule.json').catch(() => null);
  const ids = (sched?.games || []).filter((g) => g.has_box && g.status === 'final' && (g.home === team || g.away === team))
    .sort((a, b) => b.day - a.day).slice(0, 5).map((g) => g.id);
  const games = await Promise.all(ids.map((id) => getJson('leagues/' + level + '/games/' + id + '.json').catch(() => null)));
  return games.filter(Boolean).map((g) => ({ day: g.day, rows: g.box?.[g.home === team ? 'home' : 'away'] || [] }));
}

export async function loadSpot(ctx) {
  const p = ctx.me.player;
  if (!p.team || p.status === 'pending') return null;
  const [standings, games] = await Promise.all([
    getJson('leagues/' + p.level + '/standings.json').catch(() => null),
    boxes(p.level, p.team),
  ]);
  return { standings, games };
}

function roster(spot, pub) {
  const sum = new Map();
  const isMe = (r) => (pub && (r.player_id === pub.id || r.name === pub.name));
  for (const g of spot?.games || []) {
    for (const r of g.rows) {
      const key = isMe(r) ? '@me' : r.name;
      const row = sum.get(key) || { name: r.name, pos: r.pos, min: 0, gp: 0, me: key === '@me' };
      row.min += Number(r.min || 0);
      row.gp += 1;
      sum.set(key, row);
    }
  }
  return [...sum.values()].map((r) => ({ ...r, mpg: r.min / r.gp })).sort((a, b) => b.mpg - a.mpg);
}

function tierOf(depth, mpg, rank, gs, gp) {
  if (depth?.tier_name) return depth.tier_name;
  const role = depth?.role || (gp && gs >= gp / 2 ? 'starter' : mpg >= 20 || (rank && rank <= 6 && mpg > 0) ? 'sixth_man' : 'bench');
  if (role === 'starter') return 'Starter';
  if (role === 'sixth_man') return '6th man';
  return mpg >= 14 ? 'Rotation' : mpg >= 6 ? 'Bench' : 'Deep bench';
}

function neighbours(list, pos, depth) {
  if (depth?.ahead !== undefined || depth?.behind !== undefined) return { ahead: depth.ahead || null, behind: depth.behind || null, pos };
  const at = (set) => list.filter((r) => r.me || set.includes(r.pos));
  let group = at([pos]);
  if (group.length < 2) group = at([pos, ...(NEAR[pos] || [])]);
  const i = group.findIndex((r) => r.me);
  if (i < 0) return { ahead: null, behind: null, pos };
  return { ahead: group[i - 1] || null, behind: group[i + 1] || null, pos };
}

function tip(ratings, pos, ahead, tier, label) {
  const keys = (KEYS[pos] || KEYS.SF).filter((k) => ratings?.[k] != null).sort((a, b) => ratings[a] - ratings[b]);
  const word = (k) => SKILL_WORD[k] || label[k] || k;
  if (ahead && keys.length >= 2) return `Raise your ${word(keys[0])} or your ${word(keys[1])} to pass ${ahead.name}.`;
  if (ahead && keys.length) return `Raise your ${word(keys[0])} to pass ${ahead.name}.`;
  if (tier === 'Starter') return (ratings?.Stamina ?? 99) < 60 ? 'Nobody at your spot plays more. More stamina means more time on the floor.' : 'Nobody at your spot plays more. Keep winning games and it stays that way.';
  return keys.length ? `Raise your ${word(keys[0])} and the coach will find you more minutes.` : 'Play well in the minutes you get and more will come.';
}

function stat(label, value, sub, cls = '') {
  return html`<div class="sp-stat ${cls}"><span class="sp-label">${label}</span><b class="num">${value}</b>${sub ? html`<small>${sub}</small>` : ''}</div>`;
}

function ladderRow(r, kind, me) {
  if (!r) return html`<li class="lad lad-none ${kind}"><span class="lad-tag">${kind === 'ahead' ? 'Ahead' : 'Behind'}</span><span class="lad-name muted">${kind === 'ahead' ? 'Nobody. This is your spot.' : 'Nobody right now'}</span><span></span></li>`;
  return html`<li class="lad ${kind}"><span class="lad-tag">${kind === 'me' ? 'You' : kind === 'ahead' ? 'Ahead' : 'Behind'}</span>
    <span class="lad-name">${kind === 'me' ? me : r.name}${r.pos && kind !== 'me' ? html` <small>${r.pos}</small>` : ''}</span><span class="num">${oneDecimal(r.mpg)} <small>mpg</small></span></li>`;
}

export function spotFacts(ctx) {
  const pub = ctx.publicPlayer;
  const p = ctx.me.player;
  const depth = pub?.depth || null;
  const list = roster(ctx.spot, pub);
  const meRow = list.find((r) => r.me);
  const season = seasonRow(pub);
  const mpg = Number(depth?.mpg ?? season?.mpg ?? meRow?.mpg ?? 0);
  const gp = depth?.gp ?? season?.gp ?? null;
  const gs = depth?.gs ?? season?.gs ?? null;
  const rank = depth?.minutes_rank ?? (meRow ? list.indexOf(meRow) + 1 : null);
  const last = ctx.spot?.games?.[0]?.rows.find((r) => r.player_id === pub?.id || r.name === pub?.name);
  const lastMin = last?.min ?? pub?.recent_games?.[0]?.min ?? null;
  const team = ctx.spot?.standings?.teams?.find((t) => t.team === p.team) || null;
  const games = pub?.recent_games || [];
  const tier = tierOf(depth, mpg, rank, gs, gp);
  return { pub, depth, list, meRow, mpg, gp, gs, rank, lastMin, team, games, tier, pos: pub?.pos || p.position,
    tname: ctx.teams?.[p.team]?.nickname || p.team, rankText: rank ? ORD(rank) : '' };
}

export function spotSection(ctx) {
  const p = ctx.me.player;
  const { pub, list, meRow, mpg, gp, gs, rank, lastMin, team, games, tier, pos, tname } = spotFacts(ctx);
  if (!pub && !team) return '';
  if (!gp && !mpg && !team && !games.length) return '';
  const n = neighbours(list, pos, pub?.depth || null);
  const label = Object.fromEntries(ctx.data.creator.ratings.map((r) => [r.id, r.label.toLowerCase()]));
  const diff = lastMin != null && mpg ? Math.round((lastMin - mpg) * 10) / 10 : null;
  const div = team ? ctx.spot.standings.teams.filter((t) => t.division === team.division).sort((a, b) => b.pct - a.pct).indexOf(team) + 1 : 0;
  const meName = p.first_name + ' ' + p.last_name;
  const oppName = (code) => ctx.teams?.[code]?.nickname || code;
  const minSub = lastMin != null ? html`Last game ${lastMin}${diff ? html` (<i class="${diff > 0 ? 'up' : 'down'}">${diff > 0 ? '+' : '−'}${oneDecimal(Math.abs(diff))}</i>)` : ''}` : '';
  return html`<section class="panel spot" aria-labelledby="h-role" id="spot">
    <div class="panel-title"><h2 id="h-role">Your spot</h2>${ctx.mode === 'live' && pub ? html`<a href="player.html?id=${encodeURIComponent(pub.id)}">Public page</a>` : ''}</div>
    <div class="sp-hero"><span class="sp-role tier-${tier.toLowerCase().replace(/\W+/g, '-')}">${tier}</span>
      ${rank ? html`<span class="sp-rank"><b class="num">${ORD(rank)}</b> on the ${tname} in minutes</span>` : ''}</div>
    <div class="sp-stats">
      ${stat('Minutes per game, season', mpg ? oneDecimal(mpg) : '-', minSub)}
      ${stat('Starts', gs != null && gp ? gs : '-', gp ? 'of ' + gp + (gp === 1 ? ' game' : ' games') : 'no games yet')}
      ${stat('Team', team ? team.w + '-' + team.l : '-', div ? ORD(div) + ' in div ' + team.division : '')}
    </div>
    <h3 class="sub-h">At ${n.pos} · Season minutes per game</h3>
    <ol class="ladder">${ladderRow(n.ahead, 'ahead')}${ladderRow({ ...(meRow || { pos }), mpg: mpg || meRow?.mpg || 0 }, 'me', meName)}${ladderRow(n.behind, 'behind')}</ol>
    <p class="sp-tip"><b>More minutes:</b> ${tip(p.ratings, pos, n.ahead, tier, label)}</p>
    ${games.length ? html`<h3 class="sub-h" id="spot-games">Recent games</h3><div class="game-list">${games.slice(0, 5).map((g) => html`
      <div class="game-row"><span><b class="res ${g.result === 'W' ? 'w' : 'l'}">${g.result || ''}</b> ${g.opp ? (g.home === false ? 'at ' : 'vs ') + oppName(g.opp) : g.date || ''}</span><span class="sc">${g.line || ''}</span></div>`)}</div>` : html`<p class="muted">Your games show up here after the sim.</p>`}
  </section>`;
}
