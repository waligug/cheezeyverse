import { html } from '../lib/dom.js?v=f1078e2427';
import { ratingLabel } from '../lib/format.js?v=017155518b';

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

const fillIn = (line, fill) => cap(String(line).replace(/\{(\w+)\}/g, (all, k) => (fill[k] ?? all)));

export function scoutTake(ctx, prev) {
  const pool = ctx.data.colby.scout_takes;
  const p = ctx.me.player;
  const ratings = p.ratings || ctx.publicPlayer?.ratings;
  if (!pool?.strength || !ratings) return null;
  const ids = Object.keys(SKILL_WORD).filter((k) => ratings[k] != null);
  if (ids.length < 3) return null;
  const top = [...ids].sort((a, b) => ratings[b] - ratings[a]);
  const keys = (KEY[p.position] || KEY.SF).filter((k) => ratings[k] != null && !top.slice(0, 2).includes(k));
  const weak = [...keys].sort((a, b) => ratings[a] - ratings[b])[0];
  const moves = ids.map((k) => [k, prev?.[k] != null ? Number(ratings[k]) - Number(prev[k]) : 0]);
  const total = moves.reduce((s, [, d]) => s + d, 0);
  const best = [...moves].sort((a, b) => (total < 0 ? a[1] - b[1] : b[1] - a[1]))[0];
  const trend = total > 0 && best[1] > 0 ? 'trend_up' : total < 0 && best[1] < 0 ? 'trend_down' : 'steady';
  const fill = { trend_skill: SKILL_WORD[best[0]], n: Math.abs(best[1]) };
  const labelOf = (k) => ctx.data?.creator?.ratings?.find((r) => r.id === k)?.label || ratingLabel(k);
  const pick = seeded((p.id || p.first_name + p.last_name) + ':' + (ctx.me.next_sim?.id ?? ctx.universe?.day ?? 0));
  const tag = (list, salt, extra = {}) => (list?.length ? fillIn(pick(list, salt), { ...fill, ...extra }) : null);
  const chip = (list, salt, k) => {
    const val = Number(ratings[k]);
    const label = labelOf(k);
    const text = tag(list, salt, { rating: label, value: val });
    if (!text) return null;
    const fact = text.includes(String(val)) ? '' : `${label} ${val}`;
    return { text, fact };
  };
  const good = top.slice(0, 2).map((k, i) => chip(pool.strength[k], 1 + i, k)).filter(Boolean);
  const bad = weak ? chip(pool.weakness?.[weak], 3, weak) : null;
  const trendTag = trend !== 'steady' ? (() => {
    const k = best[0];
    const val = Number(ratings[k]);
    const label = labelOf(k);
    const text = tag(pool[trend], 4, { rating: label, value: val });
    return text ? { text, fact: text.includes(String(val)) ? '' : `${label} ${val}` } : null;
  })() : null;
  return {
    groups: [
      { kind: 'strength', label: 'Strengths', tags: good },
      { kind: 'weakness', label: 'Work on', tags: bad ? [bad] : [] },
      { kind: trend, label: 'This sim', tags: trendTag ? [trendTag] : [] },
    ].filter((g) => g.tags.length),
  };
}

const MARK = { strength: '★', weakness: '▲', trend_up: '↗', trend_down: '↘', steady: '→' };

export function scoutCard(take) {
  if (!take) return '';
  return html`<div class="scout" id="scout" role="region" aria-label="Scout's take">
    <div class="scout-head"><canvas class="scout-face" id="scout-face" aria-hidden="true"></canvas><div><b>Scout's take</b><small>Colby's notes, new every sim</small></div></div>
    <dl class="scout-rows">${take.groups.map((g) => html`<div class="sr sr-${g.kind}"><dt>${g.label}</dt><dd>${g.tags.map((t) => {
      const text = typeof t === 'string' ? t : t.text;
      const fact = typeof t === 'string' ? '' : t.fact;
      return html`<span class="stag"><i aria-hidden="true">${MARK[g.kind]}</i><span>${text}</span>${fact ? html`<small class="stag-fact">${fact}</small>` : ''}</span>`;
    })}</dd></div>`)}</dl>
  </div>`;
}
