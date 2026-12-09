export function createTyper(el, { speed = 24 } = {}) {
  let timer = null;
  let full = '';
  let done = null;

  function finish() {
    clearTimeout(timer);
    timer = null;
    el.textContent = full;
    const cb = done;
    done = null;
    cb?.();
  }

  function type(text, onDone) {
    clearTimeout(timer);
    full = text;
    done = onDone;
    el.textContent = '';
    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce) return finish();
    let i = 0;
    const step = () => {
      i += 1;
      el.textContent = full.slice(0, i);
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
  };
}
