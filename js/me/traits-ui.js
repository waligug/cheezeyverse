import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { LEVELS } from '../lib/format.js?v=017155518b';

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
  const lv = LEVELS[level] || '';
  const unitLabel = (n) => `${lv ? lv + ' ' : ''}${many(t, n)}`;
  const have = `${count.toLocaleString('en-US')} ${many(t, count)}`;
  const left = Number(t.left) || 0;
  const goal = maxed ? `${have}. Top tier.`
    : t.left ? `${have} so far. About ${left.toLocaleString('en-US')} more ${unitLabel(left)} for ${t.next_label}.`
    : `${have} so far.`;
  const season = t.season && LEVEL[level] ? `A good ${LEVEL[level]} season is about ${t.season} ${many(t, t.season)}.` : '';
  const need = !maxed && left ? `${left.toLocaleString('en-US')} more ${unitLabel(left)}` : '';
  return { id: t.id, name: t.name, does: t.does, tier: t.tier || 0, label: t.label || 'Locked', worn: !!t.worn, pct, goal,
    season, tone: (t.label || 'locked').toLowerCase(), next: maxed ? '' : t.next_label, nextTone: maxed ? '' : String(t.next_label || '').toLowerCase(),
    need, have: `${count.toLocaleString('en-US')} career ${many(t, count)}`, capped: !!(t.worn && t.capped), raw: t };
}

/** Compute next-sim worn IDs locally from authoritative auto order and live pin. */
export function resolveLoadout(ownerTraits, pinnedTrait = null) {
  const auto = Array.isArray(ownerTraits?.auto) ? ownerTraits.auto : [];
  const earned = new Set(Array.isArray(ownerTraits?.earned) ? ownerTraits.earned : auto);
  const slots = Number(ownerTraits?.slots) || 2;
  const pin = pinnedTrait && earned.has(pinnedTrait) ? pinnedTrait : null;
  if (auto.length) {
    const ordered = pin ? [pin, ...auto.filter((id) => id !== pin)] : [...auto];
    return { pin, worn: ordered.slice(0, slots), auto, earned, slots, preview: null };
  }
  const preview = ownerTraits?.preview_active && ownerTraits?.preview ? ownerTraits.preview : null;
  return { pin: null, worn: preview ? [preview] : [], auto, earned, slots, preview };
}

export function traitsView(traits, opts = null) {
  if (!traits || !Array.isArray(traits.list) || !traits.list.length) return null;
  const rows = traits.list.map((t) => row(t, traits.level));
  const loadoutOn = opts?.loadoutOn === true && opts?.ownerTraits && typeof opts.ownerTraits === 'object';
  if (!loadoutOn) {
    const worn = rows.filter((r) => r.worn);
    const spare = rows.filter((r) => r.tier && !r.worn).sort((a, b) => b.tier - a.tier || b.pct - a.pct);
    const locked = rows.filter((r) => !r.tier).sort((a, b) => b.pct - a.pct);
    const slots = traits.slots || worn.length;
    const note = `Reach a goal below to unlock that trait. Your top ${slots} are worn automatically and work in games.`;
    const guess = traits.estimate ? ' Some games from before we kept count are a best guess.' : '';
    return { slots, worn, spare, near: locked.slice(0, SHOWN_LOCKED), far: locked.slice(SHOWN_LOCKED), note: note + guess,
      fresh: (traits.new || []).map((t) => `${t.label} ${t.name}`), loadoutOn: false };
  }
  const ot = opts.ownerTraits;
  const livePin = opts.pinnedTrait !== undefined ? opts.pinnedTrait : (ot.last_pin ?? null);
  const load = resolveLoadout(ot, livePin);
  const wornSet = new Set(load.worn);
  const nameById = new Map(rows.map((r) => [r.id, r.name]));
  const enriched = rows.map((r) => {
    const isPreview = load.preview === r.id;
    const isNextPreview = !ot.retired && !ot.preview && ot.next_preview === r.id && Number(ot.left_to_preview) > 0;
    const isWorn = wornSet.has(r.id);
    let pinAction = null;
    if (r.tier > 0 && load.earned.has(r.id)) {
      if (load.pin === r.id) {
        pinAction = { pinned: true, value: '', label: 'Unpin', hint: 'Back to automatic picks.' };
      } else if (isWorn) {
        pinAction = { pinned: false, value: r.id, label: 'Pin', hint: 'Keeps this spot.' };
      } else {
        const cand = [r.id, ...load.auto.filter((id) => id !== r.id)].slice(0, load.slots);
        const outId = load.worn.find((id) => !cand.includes(id));
        const hint = outId ? `${r.name} in. ${nameById.get(outId) || outId} sits.` : `${r.name} in.`;
        pinAction = { pinned: false, value: r.id, label: 'Pin', hint };
      }
    }
    const previewHint = isNextPreview
      ? `${Number(ot.left_to_preview).toLocaleString('en-US')} more ${many(r.raw, Number(ot.left_to_preview))} for a preview.`
      : '';
    return { ...r, worn: isWorn, isPreview, previewHint, pinAction };
  });
  const worn = load.worn.map((id) => enriched.find((r) => r.id === id)).filter(Boolean);
  const spare = enriched.filter((r) => r.tier && !wornSet.has(r.id)).sort((a, b) => b.tier - a.tier || b.pct - a.pct);
  const locked = enriched.filter((r) => !r.tier && !r.isPreview).sort((a, b) => {
    if (a.previewHint && !b.previewHint) return -1;
    if (!a.previewHint && b.previewHint) return 1;
    return b.pct - a.pct;
  });
  const slots = load.slots;
  const guess = traits.estimate ? ' Some games from before we kept count are a best guess.' : '';
  const note = `Pin one. Coach fills the other spots.${guess}`;
  return { slots, worn, spare, near: locked.slice(0, SHOWN_LOCKED), far: locked.slice(SHOWN_LOCKED), note,
    fresh: (traits.new || []).map((t) => `${t.label} ${t.name}`), loadoutOn: true,
    disabled: Boolean(opts.locked || opts.busy || opts.flagsFailed), flagsFailed: Boolean(opts.flagsFailed) };
}

/** The closest next tier, for the line under his name. Picks from what the engine sent; no tiers worked out here. */
export function nearestTrait(traits) {
  const v = traitsView(traits);
  if (!v) return null;
  return [...v.worn, ...v.spare, ...v.near, ...v.far].filter((r) => r.need).sort((a, b) => b.pct - a.pct)[0] || null;
}

function goalLine(r) {
  if (r.need) return html`<b class="tr-need">${r.need}</b> for ${r.next} <span class="tr-have">· ${r.have}</span>`;
  return r.goal;
}

function item(r, disabled = false) {
  return html`<li class="tr-row tr-${r.tone}${r.worn ? ' on' : ''}" ${r.nextTone ? html`data-next="${r.nextTone}"` : ''}>
    <div class="tr-top"><b>${r.name}</b>${r.isPreview ? html`<span class="tr-preview-badge">Preview</span>` : html`<span class="tr-tier">${r.label}</span>${r.worn ? html`<span class="tr-worn">Wearing</span>` : ''}`}</div>
    <p class="tr-does">${r.does}</p>
    ${r.isPreview ? html`<small class="tr-goal">Half strength until your first Bronze.</small>` : ''}
    <div class="tr-bar" role="img" aria-label="${r.goal}" title="${r.season}"><i style="width:${r.pct}%"></i></div>
    <small class="tr-goal">${goalLine(r)}</small>
    ${r.previewHint ? html`<small class="tr-goal">${r.previewHint}</small>` : ''}
    ${r.capped ? html`<small class="tr-goal tr-cap">Capped by your other shooting traits.</small>` : ''}
    ${r.pinAction ? html`<div class="tr-pin-row">
      <button type="button" class="tr-pin-btn${r.pinAction.pinned ? ' pinned' : ''}" data-pin-trait="${r.pinAction.value}" ${disabled ? raw('disabled') : ''}>${r.pinAction.label}</button>
      <span class="tr-pin-hint">${r.pinAction.hint}</span>
    </div>` : ''}
  </li>`;
}

export function traitsBlock(traits, opts = null) {
  const v = traitsView(traits, opts);
  if (!v) return '';
  return html`<section class="panel traits" aria-labelledby="h-traits" id="traits">
    <div class="panel-title"><h2 id="h-traits">Traits</h2><span class="muted">Wearing ${v.worn.length} of ${v.slots}</span></div>
    ${v.fresh.length ? html`<p class="tr-new">New: ${v.fresh.join(', ')}</p>` : ''}
    ${v.flagsFailed ? html`<p class="pacing-err" role="alert">Reload to check your choices.</p>` : ''}
    <p class="tr-note">${v.note}</p>
    <ul class="tr-list">${v.worn.map((r) => item(r, v.disabled))}${v.spare.map((r) => item(r, v.disabled))}${v.near.map((r) => item(r, v.disabled))}</ul>
    ${v.far.length ? html`<details class="fold tr-more"><summary><span>All traits</span><small>${v.far.length} more to chase</small></summary><ul class="tr-list">${v.far.map((r) => item(r, v.disabled))}</ul></details>` : ''}
  </section>`;
}
