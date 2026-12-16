import { html } from '../lib/dom.js?v=f1078e2427';

const SHOWN_LOCKED = 3;

const LEVEL = { prep: 'prep', college: 'college', pro: 'pro' };

function many(t, n) {
  const [one, lots] = Array.isArray(t.noun) && t.noun.length === 2 ? t.noun : [t.what, t.what];
  return n === 1 ? one : lots;
}

function row(t, level) {
  const count = Number(t.count) || 0;
  const maxed = !t.next_label;
  const pct = maxed ? 100 : Math.max(0, Math.min(100, Number(t.pct) || 0));
  const have = `${count.toLocaleString('en-US')} ${many(t, count)}`;
  const goal = maxed ? `${have}. Top tier.`
    : t.left ? `${have} so far. About ${Number(t.left).toLocaleString('en-US')} more at this level for ${t.next_label}.`
    : `${have} so far.`;
  const season = t.season && LEVEL[level] ? `A good ${LEVEL[level]} season is about ${t.season} ${many(t, t.season)}.` : '';
  const left = Number(t.left) || 0;
  const need = !maxed && left ? `${left.toLocaleString('en-US')} more ${many(t, left)}` : '';
  return { id: t.id, name: t.name, does: t.does, tier: t.tier || 0, label: t.label || 'Locked', worn: !!t.worn, pct, goal,
    season, tone: (t.label || 'locked').toLowerCase(), next: maxed ? '' : t.next_label, nextTone: maxed ? '' : String(t.next_label || '').toLowerCase(),
    need, have: `${count.toLocaleString('en-US')} so far`, capped: !!(t.worn && t.capped) };
}

export function traitsView(traits) {
  if (!traits || !Array.isArray(traits.list) || !traits.list.length) return null;
  const rows = traits.list.map((t) => row(t, traits.level));
  const worn = rows.filter((r) => r.worn);
  const spare = rows.filter((r) => r.tier && !r.worn).sort((a, b) => b.tier - a.tier || b.pct - a.pct);
  const locked = rows.filter((r) => !r.tier).sort((a, b) => b.pct - a.pct);
  const slots = traits.slots || worn.length;
  const note = !worn.length ? 'Traits come from what you really do in games. Earn one and you play better at that thing.'
    : spare.length ? `You wear your best ${slots}. The rest wait their turn.`
    : `You wear ${worn.length} of ${slots}. Earn more by playing your game.`;
  const guess = traits.estimate ? ' Some games from before we kept count are a best guess.' : '';
  return { slots, worn, spare, near: locked.slice(0, SHOWN_LOCKED), far: locked.slice(SHOWN_LOCKED), note: note + guess,
    fresh: (traits.new || []).map((t) => `${t.label} ${t.name}`) };
}

/** The closest next tier, for the line under his name. Picks from what the engine sent; no tiers worked out here. */
export function nearestTrait(traits) {
  const v = traitsView(traits);
  if (!v) return null;
  return [...v.worn, ...v.spare, ...v.near, ...v.far].filter((r) => r.need).sort((a, b) => b.pct - a.pct)[0] || null;
}

function goalLine(r) {
  if (r.need) return html`<b class="tr-need">${r.need}</b> at this level for ${r.next} <span class="tr-have">· ${r.have}</span>`;
  return r.goal;
}

function item(r) {
  return html`<li class="tr-row tr-${r.tone}${r.worn ? ' on' : ''}" ${r.nextTone ? html`data-next="${r.nextTone}"` : ''}>
    <div class="tr-top"><b>${r.name}</b><span class="tr-tier">${r.label}</span>${r.worn ? html`<span class="tr-worn">Wearing</span>` : ''}</div>
    <p class="tr-does">${r.does}</p>
    <div class="tr-bar" role="img" aria-label="${r.goal}" title="${r.season}"><i style="width:${r.pct}%"></i></div>
    <small class="tr-goal">${goalLine(r)}</small>
    ${r.capped ? html`<small class="tr-goal tr-cap">Capped by your other shooting traits.</small>` : ''}
  </li>`;
}

export function traitsBlock(traits) {
  const v = traitsView(traits);
  if (!v) return '';
  return html`<section class="panel traits" aria-labelledby="h-traits" id="traits">
    <div class="panel-title"><h2 id="h-traits">Traits</h2><span class="muted">${v.worn.length} of ${v.slots} worn</span></div>
    ${v.fresh.length ? html`<p class="tr-new">New: ${v.fresh.join(', ')}</p>` : ''}
    <p class="tr-note">${v.note}</p>
    <ul class="tr-list">${v.worn.map(item)}${v.spare.map(item)}${v.near.map(item)}</ul>
    ${v.far.length ? html`<details class="fold tr-more"><summary><span>All traits</span><small>${v.far.length} more to chase</small></summary><ul class="tr-list">${v.far.map(item)}</ul></details>` : ''}
  </section>`;
}
