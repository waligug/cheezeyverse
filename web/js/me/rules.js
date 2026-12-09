export const LEVEL_RANK = { prep: 1, college: 2, pro: 3 };
export const LEVEL_NAME = { prep: 'Prep', college: 'College', pro: 'Pro' };
export const BIG_KINDS = new Set(['path', 'specialty', 'signature']);
export const CHALLENGE_PAY = { easy: 3, medium: 6, hard: 10 };

export function indexTree(tree) {
  const byId = new Map(tree.nodes.map((n) => [n.id, n]));
  const closes = new Map(tree.nodes.map((n) => [n.id, new Set(n.excludes || [])]));
  for (const n of tree.nodes) for (const x of n.excludes || []) closes.get(x)?.add(n.id);
  const paths = new Map(tree.paths.map((p) => [p.id, p]));
  const specialties = new Map(tree.specialties.map((s) => [s.id, s]));
  return { tree, byId, closes, paths, specialties };
}

const onPath = (node) => node.path && node.path !== 'core' && node.path !== 'any';

export function nodeState(node, player, owned, index) {
  if (owned.has(node.id)) return { state: 'owned', reason: 'You have this.' };
  if ((LEVEL_RANK[node.level] || 0) > (LEVEL_RANK[player.level] || 1)) {
    return { state: 'later', reason: 'Opens at the ' + LEVEL_NAME[node.level] + ' level.' };
  }
  const closer = [...index.closes.get(node.id)].find((id) => owned.has(id));
  if (closer) return { state: 'blocked', reason: 'You closed this when you took ' + index.byId.get(closer).name + '.' };
  if (onPath(node) && player.path && player.path !== node.path) {
    return { state: 'blocked', reason: 'You went ' + (index.paths.get(player.path)?.name || player.path) + '. This is for another path.' };
  }
  if (node.specialty && player.specialty && player.specialty !== node.specialty) {
    return { state: 'blocked', reason: 'You already picked a different specialty.' };
  }
  if (node.kind === 'signature' && player.signature) return { state: 'blocked', reason: 'You already have a signature move.' };
  const missing = (node.requires || []).filter((id) => !owned.has(id)).map((id) => index.byId.get(id)?.name || id);
  if (missing.length) return { state: 'locked', reason: 'Needs ' + missing.join(' and ') + ' first.' };
  if (node.cost > (player.points || 0)) return { state: 'expensive', reason: 'You need ' + (node.cost - (player.points || 0)) + ' more points.' };
  return { state: 'buyable', reason: 'You can take this now.' };
}

export function closesFor(node, owned, index) {
  if (node.kind === 'path') return ['every other path'];
  if (node.kind === 'signature') return ['every other signature move'];
  const names = [...index.closes.get(node.id)].filter((id) => !owned.has(id)).map((id) => index.byId.get(id)?.name || id);
  if (node.kind === 'specialty') return names.length ? names.concat('their branches') : names;
  return names;
}

export function buyError(node, player, owned, index) {
  if (!node) return 'That skill does not exist.';
  const { state, reason } = nodeState(node, player, owned, index);
  if (state === 'owned') return 'You already own ' + node.name + '.';
  if (state === 'buyable') return null;
  if (state === 'expensive') return 'You need ' + node.cost + ' points for ' + node.name + ' and you have ' + player.points + '.';
  return reason;
}

export function sliderRange(player, style) {
  const r = player.slider_ranges?.[style];
  if (Array.isArray(r)) return [Number(r[0]), Number(r[1])];
  const n = Number.isFinite(Number(r)) ? Number(r) : 1;
  return [-n, n];
}
