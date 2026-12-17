import { html } from '../lib/dom.js?v=f1078e2427';

const MINUS = '\u2212';

const DIRECT_MAP = {
  '3pShot': 'tp',
  FtShot: 'ft',
  JumpShot: 'fg',
  InsideScoring: 'ins',
  Handling: 'drb',
  Passing: 'pss',
  Jumping: 'jmp',
  Strength: 'stre',
  Quickness: 'spd',
  Stamina: 'endu',
};

const COMPOSITE_NAME = {
  oiq: 'Offensive IQ',
  diq: 'Defensive IQ',
  dnk: 'Dunking',
  reb: 'Rebounding',
};

const TRUST_LABELS = [[85, "Coach's favorite"], [68, 'Trusted'], [45, 'Proving it'], [28, 'On thin ice'], [0, 'Doghouse']];
const joinList = (items) => (items.length <= 1 ? items[0] || '' : items.slice(0, -1).join(', ') + ' and ' + items.at(-1));

export function trustLabelOf(trust) {
  const t = Math.max(0, Math.min(100, Math.round(Number(trust) || 0)));
  return (TRUST_LABELS.find(([floor]) => t >= floor) || TRUST_LABELS.at(-1))[1];
}

/** Normalize negative zero and format a signed two-decimal value using typographic minus. */
export function fmtSigned(n) {
  const v = Number(n) || 0;
  const fixed = Math.abs(v) < 0.005 ? '0.00' : Math.abs(v).toFixed(2);
  if (fixed === '0.00') return '+0.00';
  return (v < 0 ? MINUS : '+') + fixed;
}

/** Format a signed integer using typographic minus. */
export function fmtSignedInt(n) {
  const v = Math.trunc(Number(n) || 0);
  if (v === 0) return '+0';
  return (v < 0 ? MINUS : '+') + Math.abs(v);
}

/** Format an unsigned distance to two decimals. Strictly positive values rounding to 0.00 show "<0.01". */
export function fmtDistance(n) {
  const v = Number(n);
  if (!Number.isFinite(v) || v <= 0) return '0.00';
  const fixed = v.toFixed(2);
  return fixed === '0.00' ? '<0.01' : fixed;
}

/** Format a fractional progress value. Never shows 1.00 or -1.00 before a whole rating point lands. */
export function fmtProgress(n) {
  const v = Number(n) || 0;
  if (Math.abs(v) < 0.005) return '0.00';
  if (v > 0 && v < 1 && v.toFixed(2) === '1.00') return '<1.00';
  if (v < 0 && v > -1 && (-v).toFixed(2) === '1.00') return `>${MINUS}1.00`;
  return v < 0 ? MINUS + Math.abs(v).toFixed(2) : v.toFixed(2);
}

/** Build the single-line My week summary when progress_view_v1 is enabled. */
export function weekProgressLine(training, draftFocus, focusObj, eff, labelOf = (k) => k) {
  const changed = Boolean(draftFocus && training?.focus && draftFocus !== training.focus);
  if (!changed && training && Array.isArray(training.rows) && training.rows.length) {
    const wholes = training.rows.filter((r) => Math.trunc(Number(r.whole) || 0) !== 0);
    const focusRows = training.rows.filter((r) => Math.abs(Number(r.focus) || 0) >= 1e-9);
    const pool = focusRows.length ? focusRows : training.rows;
    let body = '';
    if (wholes.length) {
      const parts = wholes.map((r) => {
        const name = labelOf(r.id);
        const w = Math.trunc(Number(r.whole) || 0);
        return w > 0 ? `${name} rose from ${r.before} to ${r.after}` : `${name} dropped from ${r.before} to ${r.after}`;
      });
      body = `Last practice · ${parts.join(', ')}.`;
    } else {
      const uncapped = pool
        .filter((r) => r.to_up != null && Number(r.stored ?? r.after) < 125)
        .sort((a, b) => Number(a.to_up) - Number(b.to_up));
      const best = uncapped.find((r) => (Number(r.net) || 0) > 0) || uncapped[0];
      if (best) {
        const target = Number(best.stored ?? best.after) + 1;
        body = `Last practice · ${labelOf(best.id)} needs ${fmtDistance(best.to_up)} more to reach ${target}.`;
      } else {
        body = 'Last practice · Maximum rating reached.';
      }
    }
    const same = !training.confirmed ? ' Same focus as last week.' : '';
    return html`<p class="pr-week-note" id="training-progress"><span>${body}${same}</span> <a href="#ratings">See ratings</a></p>`;
  }
  if (!focusObj) return html`<p class="pr-week-note muted" id="training-progress">Pick one thing to work on this week.</p>`;
  if (eff?.items?.length) {
    const open = eff.items.filter((x) => !x.capped);
    const capped = eff.items.filter((x) => x.capped);
    const capText = capped.length ? ` Maximum rating reached for ${joinList(capped.map((x) => x.label))}.` : '';
    if (!eff.ageKnown) {
      return html`<p class="pr-week-note" id="training-progress">Next practice · Trains ${joinList(eff.items.map((x) => x.label))}.${capText}</p>`;
    }
    if (!open.length) {
      return html`<p class="pr-week-note" id="training-progress">Next practice · Maximum rating reached for ${joinList(capped.map((x) => x.label))}.</p>`;
    }
    if (open.every((x) => x.step === open[0].step)) {
      return html`<p class="pr-week-note" id="training-progress">Next practice · About +${open[0].step.toFixed(2)} each for ${joinList(open.map((x) => x.label))}.${capText}</p>`;
    }
    const each = joinList(open.map((x) => `+${x.step.toFixed(2)} for ${x.label}`));
    return html`<p class="pr-week-note" id="training-progress">Next practice · About ${each}.${capText}</p>`;
  }
  return html`<p class="pr-week-note muted" id="training-progress">Your next practice will show here.</p>`;
}

/** Build the clipped game-limit note and composite notes for one training row. */
export function mappingNotes(row) {
  const out = [];
  const mapped = row.mapped || {};
  const directKey = DIRECT_MAP[row.id];
  const stored = Number(row.stored ?? row.after);
  if (directKey && mapped[directKey] != null && Number(mapped[directKey]) < stored) {
    out.push(`Rating ${stored} · Counts as ${mapped[directKey]} in games`);
  }
  const comps = Object.entries(mapped)
    .filter(([k]) => COMPOSITE_NAME[k])
    .map(([k, v]) => `${COMPOSITE_NAME[k]} (${v})`);
  if (comps.length) out.push(`Also affects ${comps.join(', ')}`);
  return out;
}

/** Build the inline progress summary and expandable plain-language detail for one rating row in Ratings. */
export function ratingProgressBlock(row) {
  if (!row) return '';
  const after = Number(row.after ?? row.stored);
  const stored = Number(row.stored ?? row.after);
  const net = Number(row.net) || 0;
  const whole = Math.trunc(Number(row.whole) || 0);
  const atFloor = stored <= 25 && (Boolean(row.floor) || whole < 0 || (net < 0 && row.to_down == null));
  const maxed = stored >= 125 || row.to_up == null;
  const directKey = DIRECT_MAP[row.id];
  const directClip = Boolean(directKey && row.mapped?.[directKey] != null && Number(row.mapped[directKey]) < stored);
  const tone = maxed || (atFloor && whole === 0) ? 'flat' : (whole > 0 || net > 0) ? 'up' : (whole < 0 || net < 0) ? 'down' : 'flat';

  let summary = '';
  if (maxed) {
    summary = directClip ? `Maxed at 125 · Games use ${row.mapped[directKey]}` : 'Maxed at 125';
  } else if (whole > 0) {
    summary = stored !== after
      ? `Practice raised it to ${after}. Now ${stored}.`
      : `Rose to ${after} · ${fmtProgress(row.accum)} toward ${after + 1}`;
  } else if (whole < 0) {
    summary = stored <= 25 || row.to_down == null
      ? `Dropped to ${after} · Sliders can't lower this below 25`
      : `Dropped to ${after} · ${fmtDistance(row.to_down)} more lost would lower this rating to ${stored - 1}`;
  } else if (atFloor) {
    summary = "Sliders can't lower this below 25";
  } else if (net < 0) {
    summary = `${fmtSigned(net)} · ${fmtDistance(row.to_down)} more lost would lower this rating to ${stored - 1}`;
  } else {
    summary = `${fmtSigned(net)} · ${fmtDistance(row.to_up)} to reach ${stored + 1}`;
  }

  const sources = [];
  if (Math.abs(Number(row.focus) || 0) >= 0.0005) sources.push(`Practice ${fmtSigned(row.focus)}`);
  if (Math.abs(Number(row.slider) || 0) >= 0.0005) sources.push(`Slider gains ${fmtSigned(row.slider)}`);
  if (Math.abs(Number(row.drift) || 0) >= 0.0005) sources.push(`Slider losses ${fmtSigned(row.drift)}`);

  const lines = [];
  if (sources.length) lines.push({ cls: '', text: sources.join(' · ') });
  if (!maxed && !atFloor && whole === 0 && net >= 0) {
    lines.push({ cls: '', text: `Progress toward ${stored + 1} · ${fmtProgress(row.carry_in)} → ${fmtProgress(row.accum)}` });
  }
  const notes = mappingNotes(row).filter((n) => !(maxed && n.startsWith('Rating 125')));
  for (const n of notes) lines.push({ cls: 'pr-map', text: n });

  if (!lines.length) {
    return html`<p class="pr-row-plain"><span class="pr-net ${tone}">${summary}</span></p>`;
  }
  return html`<details class="pr-row-detail">
    <summary class="pr-row-sum"><span class="pr-net ${tone}">${summary}</span></summary>
    <div class="pr-lines">
      ${lines.map((l) => (l.cls ? html`<p class="${l.cls}">${l.text}</p>` : html`<p>${l.text}</p>`))}
    </div>
  </details>`;
}

function trustRowLabel(r) {
  const key = String(r.reason || '').split(':')[0];
  if (key === 'practice') return 'Practice';
  if (key === 'ask') return /practic/i.test(String(r.text || '')) ? 'Practice' : "Coach's ask";
  if (key === 'form') return 'How you played';
  if (key === 'new_team') return 'New coach';
  if (key === 'summer') return 'Summer';
  if (key === 'card') return 'Choice card';
  return 'Coach';
}

/** Render the private trust breakdown above the coach ask when progress_view_v1 is enabled. */
export function trustProgressBlock(ownerTrust, fallbackTrust = null) {
  if (!ownerTrust) {
    return html`<div class="pr-trust" id="trust-progress"><p class="muted">Coach has no new feedback yet.</p></div>`;
  }
  const end = ownerTrust.end ?? fallbackTrust;
  if (!Array.isArray(ownerTrust.rows) || ownerTrust.start == null) {
    return html`<div class="pr-trust" id="trust-progress"><p class="pr-trust-head">Last sim · <b class="num">${end}</b></p></div>`;
  }
  const rows = ownerTrust.rows;
  if (!rows.length) {
    return html`<div class="pr-trust" id="trust-progress">
      <details class="pr-trust-fold">
        <summary class="pr-trust-head"><span>Last sim · <b class="num">No change · ${end}</b></span><small>See breakdown</small></summary>
        <p class="pr-t-note muted">Pull toward 50 · 0</p>
      </details>
    </div>`;
  }
  const hasDrift = rows.some((r) => r.reason === 'drift');
  return html`<div class="pr-trust" id="trust-progress">
    <details class="pr-trust-fold">
      <summary class="pr-trust-head"><span>Last sim · <b class="num">${ownerTrust.start} → ${end}</b></span><small>See breakdown</small></summary>
      <ul class="pr-trust-rows">${rows.map((r) => {
        const amt = Math.trunc(Number(r.amount) || 0);
        const tone = amt > 0 ? 'up' : amt < 0 ? 'down' : 'flat';
        if (r.reason === 'drift') {
          return html`<li class="pr-t-drift">
            <span class="pr-t-main">Trust moves toward 50 · <b class="num ${tone}">${fmtSignedInt(amt)}</b> → <span class="num">${r.after}</span></span>
          </li>`;
        }
        const tag = trustRowLabel(r);
        return html`<li>
          <span class="pr-t-main"><b>${tag}</b> <b class="num ${tone}">${fmtSignedInt(amt)}</b> → <span class="num">${r.after}</span></span>
          ${r.text ? html`<span class="pr-t-text">${r.text}</span>` : ''}
        </li>`;
      })}</ul>
      ${!hasDrift ? html`<p class="pr-t-note muted">Pull toward 50 · 0</p>` : ''}
    </details>
  </div>`;
}
