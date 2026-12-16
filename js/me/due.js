import { atTime } from '../lib/countdown.js?v=de97c88ce4';
// One source for every deadline on My Player. Sims run once a day, so sim k after the next one is k days later.
const DAY = 86400000;
const midnight = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();

export function simAt(me, k = 0) {
  const next = Date.parse(me?.next_sim?.scheduled_at || '');
  return Number.isFinite(next) ? new Date(next + k * DAY).toISOString() : null;
}

export function clockText(iso) {
  return new Date(iso).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' }).replace(':00', '');
}

export function dayWord(iso, now = new Date()) {
  const at = new Date(iso);
  const days = Math.round((midnight(at) - midnight(now)) / DAY);
  if (days <= 0) return at.getHours() >= 17 ? 'tonight' : 'today';
  if (days === 1) return 'tomorrow';
  if (days < 7) return at.toLocaleDateString('en-US', { weekday: 'long' });
  return at.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
}

export function whenText(iso, now = new Date()) {
  return iso ? dayWord(iso, now) + ' at ' + clockText(iso) : 'before the next sim';
}

export function simName(me, now = new Date()) {
  const iso = simAt(me);
  if (!iso) return 'the next sim';
  const w = dayWord(iso, now);
  return w.includes(',') ? 'the next sim' : w + "'s sim";
}

// A reply takes a moment to arrive, so the page locks a little before the database does, never after.
const GRACE = 1500;

/** cv2_me says what time the database had. The page keeps that offset so a phone with a slow clock does not leave a
 * button live that the database already refuses. The database read its clock somewhere between sending and receipt,
 * so the offset is taken at the midpoint and half the round trip is added to the grace. */
export function syncClock(me, at = Date.now(), sent = at) {
  const server = Date.parse(me?.now || '');
  if (!me || !Number.isFinite(server)) return me;
  const hold = (k, v) => Object.defineProperty(me, k, { value: v, configurable: true, writable: true });
  hold('clockOffset', server - (sent + at) / 2);
  hold('clockSlack', Math.max(0, (at - sent) / 2));
  return me;
}

/** syncClock around a call: the clock goes on its answer. */
export async function timed(load) {
  const sent = Date.now();
  const me = await load();
  return syncClock(me, Date.now(), sent);
}

export const nowFor = (me) => Date.now() + (me?.clockOffset || 0);
export const graceFor = (me) => GRACE + (me?.clockSlack || 0);
/** The one moment the page treats as the cutoff, on the database's clock: the start time less the grace. */
export const lockAt = (me) => {
  const at = Date.parse(me?.next_sim?.scheduled_at || '');
  return Number.isFinite(at) ? at - graceFor(me) : NaN;
};
/** Redraws at that moment. Inside the grace it is already closed, so nothing is needed. 0 when no timer is set. */
export const atLock = (me, fn, set) => atTime(Number.isFinite(lockAt(me)) ? new Date(lockAt(me)).toISOString() : null, fn, { now: () => nowFor(me), set });

/** Where a task stands by the rule the database uses (cv2_lock_sim). open: you can act now. paused: refused for now,
 * because a sim is running, none is scheduled or the next one is due; it comes back. settling: the sim that settles it
 * is due. expired: that sim already started. seq: the sim that settles it (else kind, else the next sim).
 * needsTime: also refused while the next sim has no start time. */
export function simState(me, { seq = null, kind = null, needsTime = false } = {}, now = nowFor(me)) {
  const next = me?.next_sim;
  const scheduled = Boolean(next) && (!next.status || next.status === 'scheduled');
  const passed = seq != null && scheduled && next.seq != null && next.seq > seq;
  if (me?.sim_running || !scheduled) return passed ? 'expired' : 'paused';
  if (passed) return 'expired';
  const at = Date.parse(next.scheduled_at || '');
  if (!Number.isFinite(at)) return needsTime ? 'paused' : 'open';
  if (at - graceFor(me) > Number(now)) return 'open';
  const settles = seq != null ? next.seq == null || next.seq >= seq : !kind || next.kind === kind;
  return settles ? 'settling' : 'paused';
}

/** Why something is closed, saying only what the page knows. '' while it is open. */
export function closedText(me, state) {
  if (state === 'open') return '';
  if (state === 'expired' || state === 'settling') {
    return me?.next_sim?.kind === 'offseason' ? 'The offseason sim is about to run. Your pick is locked.' : 'The sim is about to run. Closed until it finishes.';
  }
  if (me?.sim_running) return 'Closed while the sim runs. It opens again after.';
  if (!me?.next_sim) return 'Closed for now. It opens when the next sim is set.';
  if (!me.next_sim.scheduled_at) return 'Opens once the next sim has a start time.';
  return 'The sim is about to run. This opens again after it.';
}

/** A card can be answered until the sim at its deadline_seq starts, and that sim settles it. Sims past the next one
 * run about a day apart, so their dates are estimates. */
export function cardDue(deal, me, now = nowFor(me)) {
  const state = simState(me, { seq: deal?.deadline_seq ?? null }, now);
  const next = me?.next_sim?.seq;
  const left = deal?.deadline_seq != null && next != null ? Math.max(0, deal.deadline_seq - next) : 0;
  const base = { state, left, open: state === 'open', expired: state === 'expired' || state === 'settling', iso: null, tonight: false };
  if (state === 'expired' || state === 'settling') return { ...base, text: 'Being settled' };
  if (state === 'paused') return { ...base, text: closedText(me, state) };
  const iso = simAt(me, left);
  const at = new Date(Number(now));
  const text = !left ? 'Due ' + whenText(iso, at) : 'Due in ' + (left + 1) + ' sims' + (iso ? ', about ' + whenText(iso, at) : '');
  return { ...base, iso, tonight: left === 0, text };
}

/** Picks, transfers, sponsors and the draft go through the same sim lock as everything else. */
export const pickState = (me, now = nowFor(me)) => simState(me, { kind: 'offseason' }, now);
export const moveState = pickState;

/** The line a locked button shows, or '' while it is open. */
export const lockLine = (state, me) => closedText(me, state);

/** What the database says when its sim lock (cv2_lock_sim) refuses a pick, or '' when it would take it. The demo
 * backends call this so they cannot say yes where the real thing says no. */
export function dbRefusal(me, now = Date.now()) {
  const next = me?.next_sim;
  if (me?.sim_running || next?.status === 'running') return 'A sim is running. Try again once it finishes.';
  if (!next || (next.status && next.status !== 'scheduled')) return 'No sim is scheduled right now. Try again once the next one is set.';
  const at = Date.parse(next.scheduled_at || '');
  return Number.isFinite(at) && at <= Number(now) ? 'The sim is about to run. Try again once it finishes.' : '';
}

/** Why a skill tree reset is closed, or ''. The reset window is read on the server's clock. With a sim set or running it
 * waits its turn like any pick; with none set the database lets it through. */
export function respecShut(me, now = nowFor(me)) {
  const until = Date.parse(me?.player?.respec_until || '');
  if (!(until > Number(now))) return 'The reset window has closed.';
  if (!me.next_sim && !me.sim_running) return '';
  return closedText(me, simState(me, {}, now));
}
