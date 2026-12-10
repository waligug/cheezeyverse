import { withLines } from './build.js?v=b0dbe701a1';
const GAME = [
  new URL('../../data/game/', import.meta.url),
  new URL('../../../game/', import.meta.url),
  new URL('/game/', location.href),
];
const CONTENT = [
  new URL('../../data/content/', import.meta.url),
  new URL('../../../content/', import.meta.url),
  new URL('/content/', location.href),
];
const working = new Map();
const probes = new Map();
const files = new Map();

async function fetchFirst(bases, name) {
  const start = working.get(bases) ?? 0;
  let last;
  for (let i = start; i < bases.length; i++) {
    try {
      const res = await fetch(new URL(`${name}.json`, bases[i]));
      if (!res.ok) throw new Error(`${name}.json ${res.status}`);
      const body = await res.json();
      working.set(bases, i);
      return body;
    } catch (err) {
      last = err;
    }
  }
  throw last;
}

function load(bases, name) {
  const probe = probes.get(bases);
  if (probe) return probe.catch(() => null).then(() => fetchFirst(bases, name));
  const first = fetchFirst(bases, name);
  probes.set(bases, first);
  return first;
}

function cached(bases, name) {
  const key = (bases === GAME ? 'game/' : 'content/') + name;
  if (!files.has(key)) {
    const pending = load(bases, name);
    files.set(key, pending);
    pending.catch(() => files.delete(key));
  }
  return files.get(key);
}

export const loadGameFile = (name) => cached(GAME, name);
export const loadContentFile = (name) => cached(CONTENT, name);

export async function loadGameData() {
  const names = ['creator', 'interview', 'archetypes', 'countries'];
  const [parts, lines] = await Promise.all([Promise.all(names.map(loadGameFile)), loadContentFile('interview_lines')]);
  const out = Object.fromEntries(names.map((name, i) => [name, parts[i]]));
  out.interview = withLines(out.interview, lines);
  return out;
}
