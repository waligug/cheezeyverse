// Warm key light from the upper left, cool reflected light in the shadows.
const ramps = new Map();
const tones = new Map();

export function mix(a, b, t) {
  const x = parseInt(a.slice(1), 16);
  const y = parseInt(b.slice(1), 16);
  const channel = (s) => Math.round(((x >> s) & 255) * (1 - t) + ((y >> s) & 255) * t);
  return '#' + ((channel(16) << 16) | (channel(8) << 8) | channel(0)).toString(16).padStart(6, '0');
}

export function ramp(c) {
  if (ramps.has(c)) return ramps.get(c);
  const r = {
    shine: mix(c, '#fff7de', 0.48), light: mix(c, '#edeaff', 0.24),
    base: c, dark: mix(c, '#161036', 0.32), deep: mix(c, '#0e0c25', 0.62),
  };
  if (ramps.size >= 512) ramps.clear();
  ramps.set(c, r);
  return r;
}

export function complexion(c) {
  if (tones.has(c)) return tones.get(c);
  const depth = 1 - parseInt(c.slice(1, 3), 16) / 255;
  const base = mix(c, '#fa9963', depth * depth * 0.27);
  const r = {
    shine: mix(base, '#fff2c8', 0.53 - depth * 0.21),
    light: mix(base, '#fff0c5', 0.23),
    base,
    dark: mix(c, '#9d3342', 0.28 - depth * 0.23),
    deep: mix(c, '#43162b', 0.43 + depth * 0.18),
    ink: mix(c, '#190e20', 0.78),
  };
  if (tones.size >= 64) tones.clear();
  tones.set(c, r);
  return r;
}
