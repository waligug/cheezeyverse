import { buyError, indexTree, isSideNode, sidePrice, sideOpen, sideRules, sliderRange } from './rules.js?v=a92b5e133b';
import { nextSevenPm } from './clock.js?v=2d46c64bf4';
import { dbRefusal } from './due.js?v=6b138427d7';
import { logRows } from './recap.js?v=da524e0c17';
import { RULES } from './summer.js?v=693356dbed';

const PLAYER_KEY = 'cv_demo_player';
const STATE_KEY = 'cv_demo_state';
const STYLES = ['threes', 'attack_rim', 'post_up', 'pass_first', 'crash_boards', 'gamble_defense', 'physical'];
const LOCKED = new Set(['cv2_set_week', 'cv2_answer_card', 'cv2_pick_college', 'cv2_pick_contract', 'cv2_declare_early', 'cv2_request_move',
  'cv2_withdraw_move', 'cv2_pick_transfer', 'cv2_rank_trade', 'cv2_respec', 'cv2_pin_trait']);
const FALLBACK = {
  first_name: 'Demo', last_name: 'Rookie', jersey: 23, position: 'SG', height_in: 75, weight: 185, build: 'athletic',
  avatar: { skin: 's3', face: 1, hair: 3, hair_color: 'black', facial_hair: 'none', headwear: 'none', sleeve: 'none', shoes: 1, number: 23, jersey_color: 'blue' },
  archetype: 'sniper', sliders: { threes: 1 },
  ratings: { InsideScoring: 41, JumpShot: 52, FtShot: 55, '3pShot': 56, Handling: 44, Passing: 40, Quickness: 47, PostDefense: 32,
    PerimeterDefense: 43, Stealing: 38, Blocking: 28, OReb: 30, DReb: 36, Jumping: 45, Strength: 37, Stamina: 50, '3pUsage': 46, Fouling: 30 },
};

const isPathNode = (node) => node.path !== 'core' || node.kind !== 'node';

function rangesFrom(ids, index) {
  const ranges = Object.fromEntries(STYLES.map((s) => [s, { lo: -1, hi: 1 }]));
  for (const id of ids) {
    for (const [style, step] of Object.entries(index.byId.get(id)?.effects?.slider_range || {})) {
      if (ranges[style]) ranges[style][step > 0 ? 'hi' : 'lo'] = step > 0 ? 2 : -2;
    }
  }
  return ranges;
}

const read = (key) => { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } };
const pick = (list, seed) => list[Math.abs(seed) % list.length];
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const summerDemo = () => typeof location !== 'undefined' && new URLSearchParams(location.search).get('summer') === '1';

// The same rule the engine deals by: nothing he cannot finish in the games his team has this sim.
const DEMO_GAMES = 2;
const GAME_MAX = { pts: 40, reb: 20, ast: 15, stl: 6, blk: 6, tpm: 8, tpa: 15, ftm: 14, fta: 18, fgm: 16, fga: 28, oreb: 8, dreb: 15, wins: 1, dd: 1, td: 1, min: 32 };
const STAND_IN = { easy: 4, medium: 8, hard: 14 };

export function playable(check = {}, games = DEMO_GAMES) {
  const need = check.games ?? 1;
  if (need !== 'total' && need > games) return false;
  if (!['>=', '>'].includes(check.op) || GAME_MAX[check.stat] == null) return true;
  return check.value <= GAME_MAX[check.stat] * (need === 'total' ? games : 1);
}

export function dealOffers(challenges, position, seed, games = DEMO_GAMES) {
  return ['easy', 'medium', 'hard'].map((tier, i) => {
    const pool = challenges.filter((c) => c.tier === tier && (!c.positions || c.positions.includes(position)) && playable(c.stat_check, games));
    const n = STAND_IN[tier] * games;
    const c = pool.length ? pick(pool, seed + i * 7)
      : { id: `ch_total_${tier}_${n}`, text: `Score ${n} points across the sim, any way you can.`, stat_check: { stat: 'pts', op: '>=', value: n, games: 'total', window: 'sim' } };
    return { sim_id: 41, challenge_id: c.id, tier, text: c.text, stat_check: { ...c.stat_check, avg: { pts: 6.4, reb: 3.1, ast: 1.2 }[c.stat_check?.stat] ?? 1.4, games_next: games } };
  });
}

function freshState(payload, data, seed) {
  const prep = data.cards.cards.filter((c) => c.level.includes('prep') && !c.path);
  const card = pick(prep, seed);
  const tiers = dealOffers(data.challenges, payload.position, seed);
  const college = data.universe.leagues.find((l) => l.key === 'college')?.teams || [];
  const ratings = { ...payload.ratings };
  const prev = { ...ratings };
  for (const k of ['3pShot', 'JumpShot', 'Stamina']) if (prev[k]) prev[k] -= 1;
  return {
    points: 120, level: 'prep', declare_early: false, nodes: [], path: null, specialty: null, signature: null, college_pick: null, respec_until: null,
    sliders: Object.fromEntries(STYLES.map((s) => [s, Number(payload.sliders?.[s] || 0)])),
    slider_ranges: Object.fromEntries(STYLES.map((s) => [s, { lo: -1, hi: 1 }])),
    ratings, prev, week: null, last_focus: 'shooting', offers: tiers,
    deals: [{ id: 1, card_id: card.id, title: card.title, body: card.body, options: card.options, deadline_seq: 41, answer: null, resolved: false }],
    college: college.slice(0, 3).map((t, i) => ({ id: i + 1, team: t.id, pitch: data.college_pitches?.[t.id]?.[0] || '', status: 'offered' })),
    ledger: [{ id: 1, delta: 10, reason: 'sim', balance_after: 120 }],
  };
}

const FILLABLE = new Set(['name', 'coach', 'team', 'rival', 'city', 'opp', 'minutes', 'points', 'rebounds', 'assists', 'line', 'mpg', 'usual_minutes', 'rank', 'sim_minutes', 'games']);
const MOMENTS = { starter: ['starter', 'big_game', 'after_win', 'double_double', 'player_of_game', 'boards', 'dimes'], bench: ['bench', 'deep_bench', 'rotation', 'minutes_down', 'after_loss'] };
const slots = (card) => [...JSON.stringify([card.title, card.body, card.options]).matchAll(/\{(\w+)\}/g)].map((m) => m[1]);

function dealFor(cards, role, seed) {
  const fit = cards.filter((c) => c.level.includes('prep') && !c.path && MOMENTS[role].includes(c.when?.moment) && slots(c).every((k) => FILLABLE.has(k)));
  return fit.length ? pick(fit, seed) : null;
}

function demoCoach(starter) {
  return { name: 'Coach Duffy', trust: starter ? 72 : 41, label: starter ? 'Trusted' : 'On thin ice', lean: starter ? 1 : -1,
    ask: { kind: 'game', text: starter ? 'Grab at least 5 rebounds across your next 2 games' : 'Keep it to 1 turnover or fewer in your next 2 games', hit: 5, miss: -3, points: 3 },
    last: { rows: [{ reason: 'form', amount: starter ? 3 : -2, text: starter ? 'You played better than the others getting your minutes.' : 'You played worse than the others getting your minutes.' },
      { reason: 'practice', amount: 1, text: 'You set a training focus.' }] } };
}

const LAST_PAY = [
  { id: 900, sim_id: 40, delta: 10, reason: 'sim_pay' },
  { id: 901, sim_id: 40, delta: 6, reason: 'challenge' },
  { id: 902, sim_id: 40, delta: 2, reason: 'double_double' },
];
const LAST_FANS = [{ sim_id: 40, total: 45, sources: { games: 11, wins: 4, highlights: 3 }, moments: ['Hit a corner three right before the half and the student section lost it.'] }];

export function createDemo(data) {
  const payload = read(PLAYER_KEY) || FALLBACK;
  const index = indexTree(data.tree);
  const seed = [...(payload.first_name + payload.last_name)].reduce((a, c) => a * 31 + c.charCodeAt(0), 7) | 0;
  let state = read(STATE_KEY) || freshState(payload, data, seed);
  const save = () => { try { localStorage.setItem(STATE_KEY, JSON.stringify(state)); } catch { /* storage blocked */ } };
  if (summerDemo() && new URLSearchParams(location.search).get('again') === '1') {
    delete state.summer_run;
    save();
    history.replaceState(null, '', location.pathname + '?summer=1');
  }
  // Offers saved before the games rule are dealt again, and a saved pick that is gone is cleared.
  if (state.offers?.some((o) => !playable(o.stat_check))) {
    state.offers = dealOffers(data.challenges, payload.position, seed);
    if (state.week && !state.offers.some((o) => o.challenge_id === state.week.challenge_id)) state.week.challenge_id = null;
    save();
  }
  // The sim keeps its time until it has run (half an hour after the start), so a refresh after 7 PM still sees it running.
  const nextAt = () => {
    const at = Date.parse(state.sim_at || '');
    if (!(at > Date.now() - 30 * 60e3)) {
      state.sim_at = nextSevenPm();
      save();
    }
    return state.sim_at;
  };
  let twin = null;
  const twinWatch = () => {
    const d = twin?.depth;
    if (!d) return null;
    const buried = d.minutes_rank > 8 && d.mpg < 14 ? 3 : 0;
    return { buried, need: 3, rank: d.minutes_rank, mpg: d.mpg };
  };
  const season = () => twin?.game_log?.season ?? 2026;
  const prepTeam = data.universe.leagues.find((l) => l.key === 'prep')?.teams[0]?.id || null;
  if (!state.move) {
    state.fans = state.fans ?? 45;
    state.move = { eligible: true, request: null, offers: [], watch: { buried: 3, need: 3, rank: 11, mpg: 4.6, last: [6.1, 3.2, 4.4] } };
  }
  const canAsk = () => (twinWatch() ? twinWatch().buried >= 3 : state.move.eligible);
  const moveView = () => ({ enabled: true, cost: { fans: 30, mood: 3 }, eligible: canAsk() && !state.move.request,
    watch: twinWatch() || state.move.watch, request: state.move.request, offers: state.move.offers });
  const openMove = () => {
    const req = state.move.request;
    if (!req || !['open', 'offered'].includes(req.status)) throw new Error('You have no open request.');
    return req;
  };

  const player = () => ({
    id: 'demo', profile_id: 'demo', first_name: payload.first_name, last_name: payload.last_name, jersey: payload.jersey,
    position: payload.position, height_in: payload.height_in, weight: payload.weight, build: payload.build, avatar: payload.avatar,
    archetype: payload.archetype, level: state.level, status: 'active', team: twin?.team || prepTeam, ratings: state.ratings, ratings_prev: state.prev,
    sliders: state.sliders, slider_ranges: state.slider_ranges, path: state.path, specialty: state.specialty, signature: state.signature,
    college_pick: state.college_pick, points: state.points, fans: state.fans || 0, mood: state.mood ?? 62, start_boost: { overall: 5, reason: 'Freshman catch-up: starts at the average for his age.' }, side_path: state.side_path || null, respec_until: state.respec_until, last_focus: state.last_focus, declare_early: state.declare_early,
    summer_run: state.summer_run || null,
    pinned_trait: state.pinned_trait ?? null,
    owner_progress: state.owner_progress || null,
    ...(summerDemo() ? { summer_band: state.level === 'pro' ? 'pro' : state.level, summer_age: { prep: 16, college: 20, pro: 25 }[state.level] } : {}),
  });

  const me = () => ({
    profile: { display_name: 'Demo', is_admin: false },
    player: player(),
    next_sim: { id: 41, seq: 40, status: 'scheduled', scheduled_at: nextAt(), season: season(), ...(summerDemo() ? { kind: 'offseason' } : {}) },
    declare_open: state.level === 'college',
    can_declare: state.level === 'college',
    sim_running: false,
    now: new Date().toISOString(),
    nodes: [...state.nodes],
    week: state.week,
    challenge_offers: summerDemo() ? [] : state.offers,
    open_cards: state.deals.filter((d) => !d.resolved),
    college_offers: state.college.filter((c) => c.status === 'offered' || c.status === 'picked'),
    ledger: [...state.ledger, ...LAST_PAY],
    players: [player()],
    max_players: 1,
    recent_cards: state.deals.filter((d) => d.resolved && d.result),
    last_sim: { id: 40, seq: 39, season: season(), number: 6, kind: 'regular', status: 'done', started_at: new Date(Date.now() - 20 * 3600e3).toISOString(), summary: { days: { prep: 7, college: 7, pro: 7 } } },
  });

  const ledger = (delta, reason) => {
    state.points += delta;
    state.ledger.unshift({ id: state.ledger.length + 1, delta, reason, balance_after: state.points });
  };

  const rpcs = {
    cv2_summer_step({ step, choice, expected_sim: simId, expected_season: wantSeason, content_version: version, summer_age: age, summer_build: build }) {
      const sim = me().next_sim;
      if (simId == null || wantSeason == null) throw new Error('Reload the page and try again.');
      if (sim.kind !== 'offseason' || simId !== sim.id) throw new Error('Your summer opens when the offseason sim is next.');
      if (wantSeason !== sim.season) throw new Error('Reload the page and try again.');
      if (!sim.scheduled_at) throw new Error('The offseason sim has no start time yet. Try again soon.');
      if (Date.parse(sim.scheduled_at) <= Date.now()) throw new Error('The sim is about to run. Your summer is locked in.');
      if (state.summer_run?.season !== sim.season) state.summer_run = { season: sim.season, picks: [] };
      const made = state.summer_run.picks.length;
      const [, rules, math, replay] = typeof build === 'string' ? build.split('.') : [];
      if (Number(rules) !== RULES || !math || !replay) throw new Error('Your summer got an update. Reload the page and try again.');
      if (made === 0 && Number.isInteger(step) && step === 0) {
        if (!Number.isInteger(version) || version < 1) throw new Error('Reload the page and try again.');
        const focus = state.week?.training_focus || state.last_focus || null;
        Object.assign(state.summer_run, { sim_id: sim.id, level: state.level, ratings: { ...state.ratings }, version, rules: RULES, math, replay,
          age: Number.isInteger(age) && age >= 10 && age <= 60 ? age : null, focus,
          focus_ratings: (data.training?.focuses || []).find((f) => f.id === focus)?.ratings || null });
      }
      if (!Number.isInteger(step) || step < made) throw new Error('That choice is already made.');
      if (made >= 10) throw new Error('Your summer is already played.');
      if (step > made) throw new Error('Make the choices in order.');
      if (typeof choice !== 'string' || choice.length < 1 || choice.length > 24) throw new Error('Pick one of the choices.');
      state.summer_run.picks.push({ c: choice, r: Math.floor(Math.random() * 1000000) });
      return structuredClone(state.summer_run);
    },
    cv2_buy_node({ node_id: id }) {
      const node = index.byId.get(id);
      const err = buyError(node, player(), new Set(state.nodes), index);
      if (err) throw new Error(err);
      const side = isSideNode(node, player());
      const price = side ? sidePrice(node, index) : node.cost;
      state.nodes.push(id);
      ledger(-price, 'node');
      if (!side && node.path && node.path !== 'core' && node.kind !== 'signature') state.path = node.path;
      if (node.specialty) state.specialty = node.specialty;
      if (node.kind === 'signature') state.signature = node.id;
      state.slider_ranges = rangesFrom(state.nodes, index);
      return { node_id: id, points: state.points, cost_paid: price, side };
    },
    cv2_set_week({ focus, challenge_id: challenge, sliders }) {
      for (const [style, v] of Object.entries(sliders || {})) {
        const { lo, hi } = sliderRange(player(), style);
        if (v < lo || v > hi) throw new Error('That ' + style + ' setting is locked. Unlock it in the skill tree.');
      }
      state.sliders = { ...state.sliders, ...(sliders || {}) };
      state.week = { sim_id: 41, training_focus: focus, challenge_id: challenge, sliders: state.sliders };
      if (focus) state.last_focus = focus;
      return state.week;
    },
    cv2_answer_card({ deal_id: id, option_id: option }) {
      const deal = state.deals.find((d) => d.id === id);
      if (!deal) throw new Error('That card is not yours.');
      if (deal.answer) throw new Error('You already answered that card.');
      if (!deal.options.some((o) => o.id === option)) throw new Error('That is not one of the options on this card.');
      deal.answer = option;
      return { deal_id: id, answer: option };
    },
    cv2_pick_college({ offer_id: id }) {
      const offer = state.college.find((o) => o.id === id);
      if (!offer || offer.status !== 'offered') throw new Error('That offer is no longer open.');
      state.college.forEach((o) => { o.status = o === offer ? 'picked' : 'declined'; });
      state.college_pick = offer.team;
      return { offer_id: id, team: offer.team };
    },
    cv2_declare_early({ declare_flag: flag }) {
      if (state.level !== 'college') throw new Error('Only college players can enter the draft early.');
      state.declare_early = Boolean(flag);
      return { declare_early: state.declare_early };
    },
    cv2_pick_side_path({ path_id: id }) {
      const rules = sideRules(index);
      if (!state.path) throw new Error('Pick your main path first.');
      if (state.side_path) throw new Error('You already have a side path.');
      if (!sideOpen(player(), index)) throw new Error('Side paths open in ' + rules.opens_at + '.');
      if (id === state.path) throw new Error('That is already your main path.');
      if (state.points < rules.open_cost) throw new Error('A side path costs ' + rules.open_cost + ' points and you have ' + state.points + '.');
      ledger(-rules.open_cost, 'side_path');
      state.side_path = id;
      return { side_path: id, points: state.points, cost: rules.open_cost };
    },
    cv2_my_move() {
      return moveView();
    },
    cv2_request_move() {
      if (state.move.request) throw new Error('You already asked this season. One ask per season.');
      if (!canAsk()) throw new Error('You can ask once you are outside the top 8 in minutes and under 14 a game for 3 straight healthy sims.');
      const fans = Math.min(state.fans || 0, 30);
      const mood = Math.min(state.mood ?? 62, 3);
      state.fans = (state.fans || 0) - fans;
      state.mood = (state.mood ?? 62) - mood;
      const kind = { prep: 'transfer', college: 'portal', pro: 'trade' }[state.level] || 'transfer';
      const pool = (data.universe.leagues.find((l) => l.key === state.level)?.teams || []).filter((t) => t.id !== prepTeam);
      const pals = [['Marcus Cheezey-Jones'], [], ['Bo Gouda', 'Dale Brie']];
      state.move.request = { id: 1, season: season(), level: state.level, kind, status: 'offered', pick: null, prefs: [], cost: { fans, mood } };
      state.move.offers = pool.slice(0, 3).map((t, i) => ({ id: i + 1, team: t.id, kind, status: 'offered', rank: null,
        details: { now: twinWatch()?.rank || 11, would_be: [4, 6, 3][i], friends: pals[i], score: 9 - i } }));
      return state.move.request;
    },
    cv2_withdraw_move() {
      openMove().status = 'withdrawn';
      state.move.offers.forEach((o) => { o.status = 'declined'; });
      return { status: 'withdrawn', refund: 0 };
    },
    cv2_pick_transfer({ offer_id: id }) {
      const req = openMove();
      const offer = state.move.offers.find((o) => o.id === id);
      if (!offer || req.status !== 'offered') throw new Error('That offer is no longer open.');
      if (req.kind === 'trade') throw new Error('Pro teams make the call. Rank them instead.');
      state.move.offers.forEach((o) => { o.status = o === offer ? 'picked' : 'offered'; });
      req.pick = offer.team;
      return { offer_id: id, team: offer.team };
    },
    cv2_rank_trade({ offer_ids: ids = [] }) {
      const req = openMove();
      if (req.kind !== 'trade') throw new Error('You have no trade request with teams to rank.');
      state.move.offers.forEach((o) => { o.rank = ids.includes(o.id) ? ids.indexOf(o.id) + 1 : null; });
      req.prefs = ids.map((id) => state.move.offers.find((o) => o.id === id)?.team);
      return { prefs: req.prefs };
    },
    cv2_pin_trait({ trait_id: tid = null }) {
      const earned = state.owner_progress?.traits?.earned || [];
      if (tid !== null && !earned.includes(tid)) throw new Error('Earn Bronze before pinning this trait.');
      state.pinned_trait = tid;
      return { pinned_trait: tid, sim_id: 41 };
    },
    cv2_respec() {
      if (!state.respec_until || new Date(state.respec_until) < new Date()) throw new Error('Respec is only open for a short time after you move up a level.');
      const cost = data.tree.respec_cost?.[state.level] || 0;
      const dropped = state.nodes.filter((id) => isPathNode(index.byId.get(id)));
      const refund = dropped.reduce((sum, id) => sum + (index.byId.get(id)?.cost || 0), 0);
      if (state.points + refund < cost) throw new Error('A respec costs ' + cost + ' points. You would have ' + (state.points + refund) + ' after the refund.');
      ledger(refund, 'respec_refund');
      ledger(-cost, 'respec_cost');
      state.nodes = state.nodes.filter((id) => !dropped.includes(id));
      Object.assign(state, { path: null, specialty: null, signature: null, side_path: null, respec_until: null });
      state.slider_ranges = rangesFrom(state.nodes, index);
      for (const s of STYLES) state.sliders[s] = Math.max(state.slider_ranges[s].lo, Math.min(state.slider_ranges[s].hi, state.sliders[s]));
      return { points: state.points, cost, refunded: refund };
    },
  };

  const demoFlags = () => {
    const out = { progress_view_v1: false, trait_loadout_v1: false };
    try {
      const saved = JSON.parse(localStorage.getItem('cv_demo_flags') || '{}');
      for (const k of Object.keys(out)) if (saved[k] === true) out[k] = true;
    } catch {}
    if (typeof location !== 'undefined') {
      const q = new URLSearchParams(location.search);
      if (q.get('progress') === '1') out.progress_view_v1 = true;
      if (q.get('traits') === '1') out.trait_loadout_v1 = true;
    }
    return { flags: out, failed: false };
  };

  return {
    mode: 'demo',
    flags: async () => demoFlags(),
    fanLog: () => LAST_FANS,
    adopt(pub) {
      twin = pub;
      const starter = (pub.depth?.minutes_rank ?? 99) <= 5;
      if (!pub.coach) pub.coach = demoCoach(starter);
      const rows = logRows(pub.game_log).filter((r) => r.ph === 'r' || r.ph === 'p');
      const end = Math.max(0, ...rows.map((r) => Number(r.day) || 0));
      const recent = rows.filter((r) => Number(r.day) > end - 7);
      for (const o of state.offers) {
        const vals = recent.map((r) => Number(r[o.stat_check?.stat])).filter(Number.isFinite);
        o.stat_check = { ...o.stat_check, avg: vals.length ? Math.round((vals.reduce((a, b) => a + b, 0) / vals.length) * 10) / 10 : undefined, avg_games: vals.length || undefined, avg_peers: false };
      }
      const deal = state.deals.find((d) => !d.resolved && !d.answer);
      const now = deal && data.cards.cards.find((c) => c.id === deal.card_id);
      const role = starter ? 'starter' : 'bench';
      if (deal && (!now || !MOMENTS[role].includes(now.when?.moment) || !slots(now).every((k) => FILLABLE.has(k)))) {
        const card = dealFor(data.cards.cards, role, seed);
        if (card) Object.assign(deal, { card_id: card.id, title: card.title, body: card.body, options: card.options });
        save();
      }
    },
    async me() {
      return me();
    },
    async call(name, args = {}) {
      await wait(220);
      // The same sim lock as the database: past the start time, while a sim runs, or with none set, the answer is no.
      if (LOCKED.has(name)) {
        const now = await (this?.me ? this.me() : me());
        // A reset with no sim set or running does not wait on any sim, in the database either.
        const why = name === 'cv2_respec' && !now.next_sim && !now.sim_running ? '' : dbRefusal(now);
        if (why) throw new Error(why);
      }
      const before = JSON.stringify(state);
      try {
        const out = rpcs[name](args);
        save();
        return out;
      } catch (err) {
        state = JSON.parse(before);
        throw err;
      }
    },
    reset() {
      try { localStorage.removeItem(STATE_KEY); } catch { /* storage blocked */ }
    },
  };
}
