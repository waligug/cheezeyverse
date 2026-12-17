import { CHALLENGE_PAY, nodeState } from './rules.js?v=a92b5e133b';
import { movePending } from './moves-ui.js?v=0780ac2911';
import { bandOf, stepsFor, summerOpen } from './summer.js?v=693356dbed';
import { cardDue, closedText, moveState, nowFor, pickState, simState } from './due.js?v=6b138427d7';
import { activeContracts } from './contracts-ui.js?v=b4795760a3';

export function buyableCount(me, index) {
  const owned = new Set(me.nodes || []);
  return index.tree.nodes.filter((n) => nodeState(n, me.player, owned, index).state === 'buyable').length;
}

// Crew, two picks for each of four weeks, a finale. Pages that do not load the summer content still count to ten.
export const SUMMER_STEPS = 10;

function summerLeft(me, summer) {
  if (!summerOpen(me)) return 0;
  const run = me.player.summer_run;
  const made = run?.season === me.next_sim?.season ? run.picks?.length || 0 : 0;
  return Math.max(0, (summer ? stepsFor(summer, bandOf(me.player.level, me.player.age)) : SUMMER_STEPS) - made);
}

const OFF = { kind: 'offseason' };
const pausedSub = (me, sub) => closedText(me, 'paused') + ' ' + sub;

/** Cards grouped by the sim that settles them, soonest first. Expired and settling cards are no longer actions. */
function cardTasks(me) {
  const groups = new Map();
  for (const d of me.open_cards || []) {
    if (d.answer) continue;
    const c = cardDue(d, me);
    if (c.expired) continue;
    const key = c.state + ':' + c.left;
    if (!groups.has(key)) groups.set(key, { ...c, n: 0 });
    groups.get(key).n += 1;
  }
  return [...groups.values()].sort((a, b) => a.left - b.left).map((c) => ({
    label: c.n > 1 ? 'Answer your ' + c.n + ' cards' : 'Answer your card', href: '#cards', icon: 'megaphone',
    sub: c.open ? c.text + '. No answer takes the safe pick.' : c.text, tone: 'hot', due: c.open && c.tonight, at: c.iso,
  }));
}

/** Every task with `due: true` is open now and closes at the next sim. The rest can wait, and their `sub` says until when.
 * Each task's state comes from simState, the same rule the database applies, so the list never asks for a refused action. */
export function todoList(me, index, summer = null, now = nowFor(me)) {
  const items = [];
  const offseason = me.next_sim?.kind === 'offseason';
  if (summerOpen(me)) {
    const left = summerLeft(me, summer);
    const started = left && left < (summer ? stepsFor(summer, bandOf(me.player.level, me.player.age)) : SUMMER_STEPS);
    const state = simState(me, { ...OFF, needsTime: true }, now);
    const weeks = Math.min(4, Math.max(0, Math.floor(((me.player.summer_run?.picks?.length || 0) - 1) / 2)));
    if (!left) items.push({ label: 'View summer journal', href: '#summer', icon: 'sneaker', sub: 'Locked in. It lands when the offseason sim runs.', tone: 'sky', quiet: true });
    else if (state === 'settling') { if (started) items.push({ label: 'See your summer', href: '#summer', icon: 'sneaker', sub: weeks + (weeks === 1 ? ' week' : ' weeks') + ' saved. The rest go bust.', tone: 'sky', quiet: true }); }
    else if (state === 'paused') items.push({ label: 'Play your summer', href: '#summer', icon: 'sneaker', sub: closedText(me, state), tone: 'sky' });
    else items.push({ label: 'Play your summer', href: '#summer', icon: 'sneaker', sub: started ? left + (left === 1 ? ' pick left' : ' picks left') + '. Skipped weeks go bust.' : 'Pick your crew and plan your weeks', tone: 'hot', due: true });
  }
  items.push(...cardTasks(me));
  const pick = pickState(me, now);
  const college = me.college_offers || [];
  if (me.player.level === 'prep' && college.length && !college.some((o) => o.status === 'picked') && pick !== 'settling') {
    const sub = (offseason ? 'Pick before the offseason sim or we pick for you.' : 'Before the offseason sim.') + ' This one is for keeps.';
    items.push({ label: 'Pick a college', href: '#college', icon: 'house', sub: pick === 'paused' ? pausedSub(me, sub) : sub, tone: 'hot', due: offseason && pick === 'open' });
  }
  const deals = activeContracts(me);
  if (me.player.level === 'pro' && deals.length && !deals.some((o) => o.status === 'picked') && pick !== 'settling') {
    const sub = 'Your deal is up. Pick before free agency runs.';
    items.push({ label: 'Pick a contract', href: '#contracts', icon: 'star', sub: pick === 'paused' ? pausedSub(me, sub) : sub, tone: 'hot', due: offseason && pick === 'open' });
  }
  if (me.declare_open && me.can_declare !== false && !me.player.declare_early && simState(me, OFF, now) === 'open') items.push({ label: 'Enter the draft early?', href: '#declare', icon: 'star', sub: 'Optional. The window closes when the offseason sim runs.', tone: 'gold' });
  const move = moveState(me, now);
  if (movePending(me) && move !== 'settling') items.push({ label: 'Pick a new team', href: '#minutes', icon: 'house', sub: move === 'paused' ? pausedSub(me, 'Before the offseason sim.') : 'Before the offseason sim', tone: 'hot', due: offseason && move === 'open' });
  const week = simState(me, {}, now);
  if (week === 'open') {
    // One job, one line: the challenge is picked on the same panel and goes in with the same Save.
    const pickGoal = !offseason && !me.week?.challenge_id && (me.challenge_offers || []).length;
    if (!me.week) items.push({ label: 'Save your week', href: '#week', icon: 'whistle', sub: pickGoal ? 'Pick a challenge for bonus skill points, then save. Skip it and last week carries over.' : 'Skip it and last week carries over', tone: 'sky', due: true });
    else if (pickGoal) items.push({ label: 'Pick a challenge', href: '#week', icon: 'target', sub: 'Bonus skill points', tone: 'sky', due: true });
  }
  const goal = !offseason && goalWords(me);
  if (goal) {
    items.push({ label: goal, href: '#week', icon: 'target', sub: week === 'open' ? 'Change it until the sim.' : 'Locked in. The sim settles it.', tone: 'sky', quiet: true });
  }
  const buy = index ? buyableCount(me, index) : 0;
  if (buy) items.push({ label: buy + (buy === 1 ? ' skill' : ' skills') + ' you can buy', href: '#spend', icon: 'star', sub: 'Optional. Your skill points keep.', tone: 'gold' });
  return items.map((t) => ({ ...t, due: Boolean(t.due) }));
}

/** The saved weekly challenge with its reward unit, like "Get one steal in one game. Earn 6 skill points if you do." '' with none saved. */
export function goalWords(me) {
  const id = me?.week?.challenge_id;
  const o = id && (me.challenge_offers || []).find((x) => x.challenge_id === id);
  if (!o?.text) return '';
  const text = o.text.replace(/[.!]+$/, '');
  const pay = CHALLENGE_PAY[o.tier] || 0;
  return `${text[0].toUpperCase() + text.slice(1)}. Earn ${pay} skill point${pay === 1 ? '' : 's'} if you do.`;
}

/** The transfer state Home and My Player both read, so both list a due transfer. */
export function moveFor(me, call) {
  if (me?.player?.status !== 'active') return Promise.resolve(null);
  return Promise.resolve().then(() => call('cv2_my_move', {})).catch((err) => { console.warn(err); return { failed: true }; });
}

export const dueCount = (items) => items.filter((t) => t.due).length;

/** The same list split for display: what closes at the next sim, and everything optional or later. */
export function todoGroups(me, index, summer = null) {
  const items = todoList(me, index, summer);
  return { due: items.filter((t) => t.due), later: items.filter((t) => !t.due && !t.quiet), quiet: items.filter((t) => t.quiet) };
}
