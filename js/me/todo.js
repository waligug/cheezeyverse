import { nodeState } from './rules.js?v=a92b5e133b';
import { weekLocked } from './week-ui.js?v=12a8b19975';
import { movePending } from './moves-ui.js?v=4d9dc4d003';

export function buyableCount(me, index) {
  const owned = new Set(me.nodes || []);
  return index.tree.nodes.filter((n) => nodeState(n, me.player, owned, index).state === 'buyable').length;
}

export function todoList(me, index) {
  const items = [];
  const cards = (me.open_cards || []).filter((d) => !d.answer);
  if (cards.length) items.push({ label: cards.length > 1 ? 'Answer your ' + cards.length + ' cards' : 'Answer your card', href: '#cards', icon: 'megaphone', sub: 'Gone after the sim', tone: 'hot' });
  const college = me.college_offers || [];
  if (me.player.level === 'prep' && college.length && !college.some((o) => o.status === 'picked')) items.push({ label: 'Pick a college', href: '#college', icon: 'house', sub: 'This one is for keeps', tone: 'hot' });
  const deals = me.contract_offers || [];
  if (me.player.level === 'pro' && deals.length && !deals.some((o) => o.status === 'picked')) items.push({ label: 'Pick a contract', href: '#contracts', icon: 'star', sub: 'Your deal is up', tone: 'hot' });
  if (movePending(me)) items.push({ label: 'Pick a new team', href: '#minutes', icon: 'house', sub: 'Before the offseason sim', tone: 'hot' });
  if (!weekLocked(me)) {
    if (!me.week?.challenge_id && (me.challenge_offers || []).length) items.push({ label: 'Pick a challenge', href: '#week', icon: 'target', sub: 'Free bonus points', tone: 'sky' });
    if (!me.week) items.push({ label: 'Save your week', href: '#week', icon: 'whistle', sub: 'Focus and how you play', tone: 'sky' });
  }
  const buy = index ? buyableCount(me, index) : 0;
  if (buy) items.push({ label: buy + (buy === 1 ? ' skill' : ' skills') + ' you can buy', href: '#tree', icon: 'star', sub: 'Spend your points', tone: 'gold' });
  return items;
}
