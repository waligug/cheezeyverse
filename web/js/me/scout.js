import { html } from '../lib/dom.js';

export const SKILL_WORD = {
  InsideScoring: 'finishing', JumpShot: 'jumper', '3pShot': 'three', FtShot: 'free throws', Handling: 'handle', Passing: 'passing',
  PerimeterDefense: 'perimeter D', PostDefense: 'post D', Stealing: 'hands', Blocking: 'shot blocking', OReb: 'offensive boards',
  DReb: 'defensive boards', Quickness: 'quickness', Jumping: 'hops', Strength: 'strength', Stamina: 'stamina',
};
const KEY = {
  PG: ['Handling', 'Passing', 'Quickness', 'PerimeterDefense', 'JumpShot'],
  SG: ['3pShot', 'JumpShot', 'PerimeterDefense', 'Handling', 'Quickness'],
  SF: ['JumpShot', 'InsideScoring', 'PerimeterDefense', 'Quickness', 'DReb'],
  PF: ['InsideScoring', 'DReb', 'PostDefense', 'Strength', 'Jumping'],
  C: ['InsideScoring', 'Blocking', 'DReb', 'PostDefense', 'Strength'],
};

function seeded(seed) {
  let h = 2166136261;
  for (const c of String(seed)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return (list, salt) => {
    let x = Math.imul(h ^ salt * 2654435761, 1597334677) >>> 0;
    x ^= x >>> 15;
    return list[(x >>> 0) % list.length];
  };
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

export function scoutTake(ctx, prev) {
  const pool = ctx.data.colby.scout_takes;
  const p = ctx.me.player;
  const ratings = p.ratings || ctx.publicPlayer?.ratings;
  if (!pool || !ratings) return null;
  const ids = Object.keys(SKILL_WORD).filter((k) => ratings[k] != null);
  if (ids.length < 3) return null;
  const top = [...ids].sort((a, b) => ratings[b] - ratings[a]);
  const keys = (KEY[p.position] || KEY.SF).filter((k) => ratings[k] != null);
  const weak = [...keys].sort((a, b) => ratings[a] - ratings[b])[0];
  const moves = ids.map((k) => [k, prev?.[k] != null ? Number(ratings[k]) - Number(prev[k]) : 0]);
  const total = moves.reduce((s, [, d]) => s + d, 0);
  const best = [...moves].sort((a, b) => (total < 0 ? a[1] - b[1] : b[1] - a[1]))[0];
  const trend = total > 0 && best[1] > 0 ? 'trend_up' : total < 0 && best[1] < 0 ? 'trend_down' : 'steady';
  const fill = {
    name: p.first_name, skill: SKILL_WORD[top[0]], skill2: SKILL_WORD[top[1]], value: ratings[top[0]],
    weak: SKILL_WORD[weak], weak_value: ratings[weak], trend_skill: SKILL_WORD[best[0]], n: Math.abs(best[1]),
    pos: p.position, team: ctx.teams[p.team]?.nickname || 'your team',
  };
  const pick = seeded((p.id || p.first_name + p.last_name) + ':' + (ctx.me.next_sim?.id ?? ctx.universe?.day ?? 0));
  const say = (slot, salt) => {
    const line = pick(pool[slot] || [''], salt);
    return cap(line.replace(/\{(\w+)\}/g, (all, k) => (fill[k] ?? all)));
  };
  return {
    rows: [
      { kind: 'strength', label: 'Strength', text: say('strength', 1) },
      { kind: 'weakness', label: 'Work on', text: say('weakness', 2) },
      { kind: trend, label: trend === 'trend_up' ? 'Trending up' : trend === 'trend_down' ? 'Trending down' : 'Trend', text: say(trend, 3) },
    ],
    fun: say('fun', 4),
  };
}

export function scoutCard(take) {
  if (!take) return '';
  return html`<div class="scout" id="scout" role="region" aria-label="Scout's take">
    <div class="scout-head"><canvas class="scout-face" id="scout-face" aria-hidden="true"></canvas><div><b>Scout's take</b><small>Colby's notes. New ones every sim.</small></div></div>
    <dl class="scout-rows">${take.rows.map((r) => html`<div class="sr sr-${r.kind}"><dt>${r.label}</dt><dd>${r.text}</dd></div>`)}</dl>
    <p class="scout-fun">${take.fun}</p>
  </div>`;
}
