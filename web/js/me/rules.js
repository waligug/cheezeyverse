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
const DEFAULT_SIDE = { opens_at: 'college', open_cost: 25, price_mult: 1.5, tiers: { college: ['prep'], pro: ['prep', 'college'] } };

export function sideRules(index) {
  return { ...DEFAULT_SIDE, ...(index.tree.side_path || {}) };
}

export function sideOpen(player, index) {
  return Boolean(player.path) && (LEVEL_RANK[player.level] || 1) >= (LEVEL_RANK[sideRules(index).opens_at] || 2);
}

export function isSideNode(node, player) {
  return Boolean(player.side_path) && node.path === player.side_path && player.path !== node.path;
}

export function sidePrice(node, index) {
  return Math.ceil(node.cost * (Number(sideRules(index).price_mult) || 1.5));
}

function sideState(node, player, owned, index) {
  const rules = sideRules(index);
  const cost = sidePrice(node, index);
  const pathName = index.paths.get(node.path)?.name || node.path;
  if (node.kind !== 'node' || node.specialty) return { state: 'blocked', cost, reason: 'This stays with full ' + pathName + ' players. Side paths get the plain skills.' };
  if (!(rules.tiers[player.level] || []).includes(node.level)) return { state: 'later', cost, reason: 'Opens on your side path at the next level.' };
  const closer = [...index.closes.get(node.id)].find((id) => owned.has(id));
  if (closer) return { state: 'blocked', cost, reason: 'You closed this when you took ' + index.byId.get(closer).name + '.' };
  const missing = (node.requires || []).filter((id) => !owned.has(id) && index.byId.get(id)?.kind !== 'path').map((id) => index.byId.get(id)?.name || id);
  if (missing.length) return { state: 'locked', cost, reason: 'Needs ' + missing.join(' and ') + ' first.' };
  if (cost > (player.points || 0)) return { state: 'expensive', cost, reason: 'You need ' + (cost - (player.points || 0)) + ' more points.' };
  return { state: 'buyable', cost, reason: 'Side path skill. Costs a bit more than on your main path.' };
}

function otherPathState(node, player, index) {
  const mine = index.paths.get(player.path)?.name || player.path;
  const plain = node.kind === 'node' && !node.specialty;
  if (!plain || player.side_path) return { state: 'blocked', reason: 'You went ' + mine + '. This is for another path.' };
  const opens = LEVEL_NAME[sideRules(index).opens_at] || 'College';
  return sideOpen(player, index)
    ? { state: 'later', reason: 'Make ' + (index.paths.get(node.path)?.name || node.path) + ' your side path to learn this.' }
    : { state: 'later', reason: 'You went ' + mine + '. In ' + opens + ' you can pick a side path and learn some of this.' };
}

export function nodeState(node, player, owned, index) {
  const st = rawState(node, player, owned, index);
  return 'cost' in st ? st : { ...st, cost: node.cost };
}

function rawState(node, player, owned, index) {
  if (owned.has(node.id)) return { state: 'owned', reason: 'You have this.' };
  if (isSideNode(node, player)) return sideState(node, player, owned, index);
  if ((LEVEL_RANK[node.level] || 0) > (LEVEL_RANK[player.level] || 1)) {
    return { state: 'later', reason: 'Opens at the ' + LEVEL_NAME[node.level] + ' level.' };
  }
  const closer = [...index.closes.get(node.id)].find((id) => owned.has(id));
  if (closer) return { state: 'blocked', reason: 'You closed this when you took ' + index.byId.get(closer).name + '.' };
  if (onPath(node) && player.path && player.path !== node.path) return otherPathState(node, player, index);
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
  if (state === 'expensive') return 'You need ' + nodeState(node, player, owned, index).cost + ' points for ' + node.name + ' and you have ' + player.points + '.';
  return reason;
}

export function sliderRange(player, style) {
  const r = player.slider_ranges?.[style];
  return { lo: Number.isFinite(Number(r?.lo)) ? Number(r.lo) : -1, hi: Number.isFinite(Number(r?.hi)) ? Number(r.hi) : 1 };
}
