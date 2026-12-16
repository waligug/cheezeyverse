function clock(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const parts = [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60];
  return parts.map((n) => String(n).padStart(2, '0')).join(':');
}

export function shortLeft(ms) {
  const min = Math.ceil(ms / 60000);
  if (min <= 1) return 'under a minute';
  const h = Math.floor(min / 60);
  return h ? h + 'h ' + String(min % 60).padStart(2, '0') + 'm' : min + 'm';
}

/** now: the clock to count on, such as the database's. at: the moment to count down to, when it is not iso itself. */
export function startCountdown(target, iso, { late = 'Any minute now', short = false, onLate, now = Date.now, at = null } = {}) {
  const due = at ?? new Date(iso).getTime();
  let fired = false;
  let timer = 0;
  const tick = () => {
    const left = due - now();
    if (left > 0) { target.textContent = short ? shortLeft(left) : clock(left); return; }
    target.textContent = late;
    if (!fired && onLate) { fired = true; clearInterval(timer); onLate(); }
  };
  timer = setInterval(tick, 1000);
  tick();
  return timer;
}

/** Calls fn once just after iso passes, so a page can redraw what the cutoff closed. 0 when iso is not ahead. A far
 * cutoff fires early at the timer limit; the redraw then sets a new timer. */
export function atTime(iso, fn, { now = Date.now, set = setTimeout } = {}) {
  const left = Date.parse(iso || '') - now();
  if (!(left > 0)) return 0;
  return set(fn, Math.min(left + 50, 2 ** 31 - 1));
}

/** Keeps an open dialog's Yes button honest. check() says why the pick is closed, or ''. While closed, Yes is grey
 * and the reason shows in the dialog; Cancel is left alone. run() checks again on demand, such as on the Yes tap. */
export function gateButton(yes, why, check, { every = 1000 } = {}) {
  if (!check) return { run: () => '', stop: () => {} };
  const run = () => {
    let reason = '';
    try { reason = check() || ''; } catch { reason = 'Something changed. Close this and try again.'; }
    yes.disabled = Boolean(reason);
    why.textContent = reason;
    why.hidden = !reason;
    return reason;
  };
  run();
  const id = setInterval(run, every);
  return { run, stop: () => clearInterval(id) };
}
