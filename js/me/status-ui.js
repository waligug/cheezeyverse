import { html } from '../lib/dom.js?v=f1078e2427';
import { oneDecimal } from '../lib/format.js?v=017155518b';
import { gamesFor, logRows } from './recap.js?v=8023e4f813';
import { spotFacts } from './spot-ui.js?v=9d71bf1a53';
import { coachView, signed } from './coach-ui.js?v=7aa00c813c';
import { todoList } from './todo.js?v=8572b07ad0';
import { nearestTrait } from './traits-ui.js?v=f57b2ef236';

const avgMin = (rows) => (rows.length ? rows.reduce((s, r) => s + Number(r.min || 0), 0) / rows.length : null);

/** What happened to him: last game, minutes this sim against the one before, role, trust, next deadline. */
export function statusFacts(ctx) {
  const { me, publicPlayer: pub } = ctx;
  const sim = me.last_sim;
  const level = pub?.level || me.player.level;
  const log = pub?.game_log && (!sim || pub.game_log.season === sim.season) && pub.game_log.level === level ? pub.game_log : null;
  const sched = ctx.schedule && (!sim || ctx.schedule.season === sim.season) && ctx.schedule.league === level ? ctx.schedule : null;
  const team = pub?.team || me.player.team;
  const days = sim && sim.kind !== 'offseason' ? Number(sim.summary?.days?.[level] || 0) : 0;
  const hasSched = Boolean((sched?.games || []).some((g) => g.status === 'final' && ['regular', 'playoffs'].includes(g.phase)));
  const now = days ? gamesFor(log, days, sched, team) : [];
  const before = days ? gamesFor(log, days, sched, team, 1) : [];
  const played = logRows(log).filter((r) => r.ph === 'r' || r.ph === 'p').sort((a, b) => a.day - b.day);
  const row = now.at(-1) || played.at(-1) || null;
  const recent = pub?.recent_games?.[0] || null;
  const last = row ? { day: row.day, opp: row.opp, home: Boolean(Number(row.home)), won: Number(row.tm) > Number(row.op), tm: row.tm, op: row.op,
    min: Number(row.min) || 0, pts: Number(row.pts) || 0, reb: Number(row.reb) || 0, ast: Number(row.ast) || 0, line: `${row.pts} pts, ${row.reb} reb, ${row.ast} ast` }
    : recent ? { day: recent.day, opp: recent.opp, won: recent.result === 'W', home: true, min: recent.min ?? null, line: recent.line || '' } : null;
  const simMin = avgMin(now);
  const prevMin = avgMin(before);
  const spot = spotFacts(ctx);
  const todos = todoList(me, ctx.index, ctx.summer);
  return { last, simMin, prevMin, simGames: now.length, hasSched, simDays: days, spot, coach: coachView(pub?.coach, pub?.depth), todos };
}

function tile(href, kicker, value, sub, cls = '') {
  return html`<a class="mst ${cls}" href="${href}"><span class="mst-k">${kicker}</span><b class="mst-v">${value}</b>${sub ? html`<span class="mst-s">${sub}</span>` : ''}</a>`;
}

function change(n, unit, vs = 'vs the sim before') {
  const r = Math.round(n * 10) / 10;
  if (!r) return html`Same ${vs}`;
  return html`<i class="${r > 0 ? 'up' : 'down'}">${r > 0 ? '+' : '−'}${oneDecimal(Math.abs(r))}${unit}</i> ${vs}`;
}

/** Last night beside his face: the score is the biggest number on the screen, his line right under it. */
export function resultLine(ctx, f = statusFacts(ctx)) {
  const g = f.last;
  if (!g) return '';
  const opp = ctx.teams?.[g.opp]?.nickname || g.opp;
  const line = g.min === 0 ? 'Did not play' : [g.line, g.min != null ? g.min + '\u00a0min' : ''].filter(Boolean).join(' · ');
  return html`<a class="me-result ${g.won ? 'won' : 'lost'}" href="#spot-games">
    <span class="mr-top"><span class="mr-wl">${g.won ? 'W' : 'L'}</span>${g.tm != null ? html`<b class="mr-score num">${g.tm}–${g.op}</b>` : ''}<span class="mr-opp">${g.home ? 'vs' : 'at'} ${opp}</span></span>
    <span class="mr-line"><span class="mr-day">Last game</span> · ${line}${g.day ? html`<span class="mr-day"> · Day ${g.day}</span>` : ''}</span>
    <span class="sr-only">. Last game, ${g.won ? 'a win' : 'a loss'}.</span></a>`;
}

export function statusSection(ctx, f = statusFacts(ctx)) {
  const s = f.spot;
  const tiles = [];
  if (f.simMin != null) {
    const kind = f.hasSched ? 'team' : 'logged';
    const games = f.simGames + ' ' + kind + (f.simGames === 1 ? ' game' : ' games');
    const vs = f.simDays ? `vs the ${f.simDays} days before` : 'vs the sim before';
    tiles.push(tile('#spot', 'Minutes last sim', html`${oneDecimal(f.simMin)} <small>a game · ${games}</small>`,
      f.prevMin != null ? change(f.simMin - f.prevMin, '', vs) : '', 'mst-min'));
  } else if (s.mpg) {
    tiles.push(tile('#spot', 'Season avg min', html`${oneDecimal(s.mpg)} <small>min per game</small>`, 'This season'));
  }
  if (s.mpg || s.gp) tiles.push(tile('#spot', 'Role', s.tier, s.rankText ? `${s.rankText} on the ${s.tname} in minutes` : ''));
  if (f.coach) {
    const net = f.coach.rows.length ? f.coach.net : null;
    tiles.push(tile('#coach', "Coach's trust", html`${f.coach.trust} <small>/ 100</small><span class="mst-bar" aria-hidden="true"><i style="width:${f.coach.trust}%"></i></span>`,
      html`${f.coach.label}${net != null ? html` · <i class="${net > 0 ? 'up' : net < 0 ? 'down' : ''}">${signed(net)}</i> last sim` : ''}`));
  }
  const t = nearestTrait(ctx.publicPlayer?.traits);
  if (t) {
    tiles.push(tile('#traits', 'Closest trait', html`${t.name}<span class="mst-bar tr-fill" data-next="${t.nextTone}" aria-hidden="true"><i style="width:${t.pct}%"></i></span>`,
      `${t.need} to ${t.next}`, 'mst-trait'));
  }
  return html`<div class="me-status" role="group" aria-label="How you are doing"><div class="mst-grid">${tiles}</div></div>`;
}
