import { nodeState } from './rules.js';
import { weekLocked } from './week-ui.js';

export function buyableCount(me, index) {
  const owned = new Set(me.nodes || []);
  return index.tree.nodes.filter((n) => nodeState(n, me.player, owned, index).state === 'buyable').length;
}

export function todoList(me, index) {
  const items = [];
  const cards = (me.open_cards || []).filter((d) => !d.answer);
  if (cards.length) items.push({ label: cards.length > 1 ? 'Answer your ' + cards.length + ' cards' : 'Answer your card', href: '#cards', icon: 'megaphone' });
  const college = me.college_offers || [];
  if (me.player.level === 'prep' && college.length && !college.some((o) => o.status === 'picked')) items.push({ label: 'Pick a college', href: '#college', icon: 'house' });
  if (!weekLocked(me)) {
    if (!me.week?.challenge_id && (me.challenge_offers || []).length) items.push({ label: 'Pick a challenge', href: '#week', icon: 'target' });
    if (!me.week) items.push({ label: 'Save your week', href: '#week', icon: 'whistle' });
  }
  const buy = index ? buyableCount(me, index) : 0;
  if (buy) items.push({ label: buy + (buy === 1 ? ' skill' : ' skills') + ' you can buy', href: '#tree', icon: 'star' });
  return items;
}
