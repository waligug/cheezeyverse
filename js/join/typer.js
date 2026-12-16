export function createTyper(el, { speed = 24 } = {}) {
  let timer = null;
  let full = '';
  let done = null;
  let instant = false;
  const shown = document.createElement('span');
  const ghost = document.createElement('span');
  ghost.className = 'typer-rest';
  ghost.setAttribute('aria-hidden', 'true');

  function paint(i) {
    if (shown.parentNode !== el) el.replaceChildren(shown, ghost);
    shown.textContent = full.slice(0, i);
    ghost.textContent = full.slice(i);
  }

  function finish() {
    clearTimeout(timer);
    timer = null;
    paint(full.length);
    const cb = done;
    done = null;
    cb?.();
  }

  function type(text, onDone) {
    clearTimeout(timer);
    full = text;
    done = onDone;
    paint(0);
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce || instant) return finish();
    let i = 0;
    const step = () => {
      i += 1;
      paint(i);
      if (i >= full.length) return finish();
      const ch = full[i - 1];
      timer = setTimeout(step, '.!?'.includes(ch) ? speed * 8 : ch === ',' ? speed * 4 : speed);
    };
    timer = setTimeout(step, speed);
  }

  return {
    type,
    skip() { if (timer) finish(); },
    get busy() { return timer !== null; },
    get instant() { return instant; },
    set instant(on) { instant = on; if (on && timer) finish(); },
  };
}
