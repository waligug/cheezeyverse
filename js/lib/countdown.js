function clock(ms) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const parts = [Math.floor(total / 3600), Math.floor(total / 60) % 60, total % 60];
  return parts.map((n) => String(n).padStart(2, '0')).join(':');
}

export function startCountdown(target, iso) {
  const due = new Date(iso).getTime();
  const tick = () => {
    const left = due - Date.now();
    target.textContent = left > 0 ? clock(left) : 'Any minute now';
  };
  tick();
  return setInterval(tick, 1000);
}
