export const TILES = {
  AK: [0, 0], ME: [11, 0], WI: [6, 1], VT: [10, 1], NH: [11, 1],
  WA: [1, 2], ID: [2, 2], MT: [3, 2], ND: [4, 2], MN: [5, 2], IL: [6, 2], MI: [7, 2], NY: [9, 2], MA: [10, 2],
  OR: [1, 3], NV: [2, 3], WY: [3, 3], SD: [4, 3], IA: [5, 3], IN: [6, 3], OH: [7, 3], PA: [8, 3], NJ: [9, 3], CT: [10, 3], RI: [11, 3],
  CA: [1, 4], UT: [2, 4], CO: [3, 4], NE: [4, 4], MO: [5, 4], KY: [6, 4], WV: [7, 4], VA: [8, 4], MD: [9, 4], DE: [10, 4],
  AZ: [2, 5], NM: [3, 5], KS: [4, 5], AR: [5, 5], TN: [6, 5], NC: [7, 5], SC: [8, 5], DC: [9, 5],
  OK: [4, 6], LA: [5, 6], MS: [6, 6], AL: [7, 6], GA: [8, 6],
  HI: [0, 7], TX: [4, 7], FL: [9, 7],
};
const PLACES = {
  AB: 'Alberta', SK: 'Saskatchewan', MB: 'Manitoba', QC: 'Quebec', ON: 'Ontario', BC: 'British Columbia',
  ENG: 'England', FRA: 'France', GER: 'Germany', ITA: 'Italy', NLD: 'the Netherlands', ISR: 'Israel',
};

export function placeName(code) {
  return PLACES[code] || code;
}

export function shadeMap({ home, teams = [], split = {} }) {
  const fans = Math.max(1, (split.home || 0) + (split.local || 0) + (split.national || 0));
  const reach = Math.min(1, (split.national || 0) / fans);
  const base = Math.round(reach * 3);
  const states = {};
  for (const code of Object.keys(TILES)) states[code] = { tone: base, role: base ? 'reach' : '' };
  const away = [];
  const mark = (code, tone, role) => {
    if (!code) return;
    if (!TILES[code]) { if (!away.some((a) => a.code === code)) away.push({ code, name: placeName(code), role }); return; }
    if (states[code].tone <= tone) states[code] = { tone, role };
  };
  teams.forEach((t, i) => mark(t, i === 0 ? 5 : 4, i === 0 ? 'team' : 'old team'));
  mark(home, 6, 'home');
  return { states, away, reach: Math.round(reach * 100) };
}

export function mapSvg(shade, { label = 'Fan map' } = {}) {
  const size = 30;
  const gap = 3;
  const cells = Object.entries(TILES).map(([code, [c, r]]) => {
    const s = shade.states[code] || { tone: 0, role: '' };
    const x = c * (size + gap);
    const y = r * (size + gap);
    const title = code + (s.role ? ': ' + s.role : '');
    return `<g class="um-tile t${s.tone}${s.role === 'home' ? ' home' : ''}"><title>${title}</title><rect x="${x}" y="${y}" width="${size}" height="${size}" rx="4"/><text x="${x + size / 2}" y="${y + size / 2 + 4}" text-anchor="middle">${code}</text></g>`;
  }).join('');
  const w = 12 * (size + gap) - gap;
  const h = 8 * (size + gap) - gap;
  return `<svg class="um" viewBox="0 0 ${w} ${h}" role="img" aria-label="${String(label).replace(/"/g, "&quot;")}">${cells}</svg>`;
}
