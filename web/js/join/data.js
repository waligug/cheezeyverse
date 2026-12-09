const FILES = ['creator', 'interview', 'archetypes'];
const BASES = [
  new URL('../../../game/', import.meta.url),
  new URL('../../data/game/', import.meta.url),
  new URL('/game/', location.href),
];

async function fromBase(base) {
  const parts = await Promise.all(FILES.map(async (name) => {
    const res = await fetch(new URL(`${name}.json`, base));
    if (!res.ok) throw new Error(`${name}.json ${res.status}`);
    return res.json();
  }));
  return Object.fromEntries(FILES.map((name, i) => [name, parts[i]]));
}

export async function loadGameData() {
  let last;
  for (const base of BASES) {
    try {
      return await fromBase(base);
    } catch (err) {
      last = err;
    }
  }
  throw last;
}
