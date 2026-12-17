import { html, mount, errorMessage, loadingMessage } from '../lib/dom.js?v=f1078e2427';
import { initShell } from '../lib/shell.js?v=b6cd1e1f26';
import { getJson, loadUniverse } from '../lib/data.js?v=4887853df1';
import { initAuth } from '../lib/auth.js?v=829a35a507';
import { select, signIn } from '../lib/supabase.js?v=996be4daca';
import { callForPlayer, loadMe, loadPacingFlags, rememberPlayer } from '../lib/players.js?v=509cec4c2a';
import { loadContentFile, loadGameFile } from '../join/data.js?v=e98c5fcd4e';
import { colbyPix } from '../join/colby.js?v=4f8b1ee6ad';
import { toCanvas } from '../join/pixel.js?v=0d6f0f46e0';
import { indexTree, sideRules } from './rules.js?v=a92b5e133b';
import { createDemo } from './demo.js?v=07ee52546c';
import { confirmSheet, jumpTo, liftAbove, toast } from './ui.js?v=08f9c71f49';
import { headerSection, stripSection, wireHeader } from './header-ui.js?v=784512eb39';
import { freshDraft, weekSection, wireWeek } from './week-ui.js?v=1d21abc649';
import { cardsSection, declareSection, declareWhy, outcomesSection, respecSection } from './cards-ui.js?v=9bb31fd84f';
import { collegeSection, wireOffers } from './offers-ui.js?v=cad86f8ea3';
import { contractSection } from './contracts-ui.js?v=b4795760a3';
import { costLine, minutesSection, rankedOffers } from './moves-ui.js?v=0780ac2911';
import { loadSpot, spotSection } from './spot-ui.js?v=9d71bf1a53';
import { focusNode, treeSection, wireTree } from './tree-ui.js?v=8b85ddfdb8';
import { coachSection } from './coach-ui.js?v=811da5ae20';
import { atLock, lockLine, moveState, nowFor, pickState, respecShut, simName, simState, timed } from './due.js?v=6b138427d7';
import { atTime } from '../lib/countdown.js?v=de97c88ce4';
import { ratingLabel } from '../lib/format.js?v=017155518b';
import { previousRatings, ratingsSection } from './ratings-ui.js?v=b02f0795d3';
import { traitsBlock } from './traits-ui.js?v=4616fc89c7';
import { demoSummerLink, summerGame, summerJournal, wireSummer } from './summer-ui.js?v=4f1befc047';
import { buildRecap, hasNews, readSeen, shouldShow } from './recap.js?v=da524e0c17';
import { summerOpen } from './summer.js?v=693356dbed';
import { openRecap } from './recap-ui.js?v=c7560a9d32';

initShell('me.html');
const app = document.getElementById('app');
const ctx = { timers: [], treeScroll: {} };

async function loadData(demo) {
  const game = ['tree', 'training', 'sliders', 'archetypes', 'creator'];
  const content = demo ? ['colby', 'choice_cards', 'challenges'] : ['colby'];
  const [g, c, uni, pitches, summer] = await Promise.all([
    Promise.all(game.map(loadGameFile)),
    Promise.all(content.map(loadContentFile)),
    loadUniverse({ orEmpty: true }),
    loadContentFile('college_pitches').catch(() => ({})),
    loadContentFile('summer').catch((err) => { console.warn(err); return null; }),
  ]);
  const data = Object.fromEntries(game.map((k, i) => [k, g[i]]));
  data.colby = c[0];
  data.college_pitches = pitches || {};
  if (demo) Object.assign(data, { cards: c[1], challenges: c[2], universe: uni.universe });
  return { data, universe: uni.universe, teams: uni.teams, summer };
}

function demoTwin(players, p) {
  const same = players.filter((x) => x.friend && x.level === p.level);
  return same.find((x) => x.pos === p.position) || same[0] || null;
}

async function findPublic(me, demo) {
  const index = await getJson('players/index.json').catch(() => null);
  if (!index) return null;
  const p = me.player;
  const want = (p.first_name + ' ' + p.last_name).toLowerCase();
  const hit = p.public_id ? { id: p.public_id }
    : index.players.find((x) => x.name.toLowerCase() === want) || (demo ? demoTwin(index.players, p) : null);
  return hit ? getJson('players/' + hit.id + '.json').catch(() => null) : null;
}

function signInCard() {
  mount(app, html`<section class="panel signin-card"><canvas id="colby-big" aria-hidden="true"></canvas>
    <h1>Your player lives here</h1><p>Sign in with Discord to see him, spend points and set your week.</p>
    <button type="button" class="btn go" id="go-signin">Sign in with Discord</button></section>`);
  toCanvas(colbyPix({ mouth: 'open' }), app.querySelector('#colby-big'));
  app.querySelector('#go-signin').addEventListener('click', signIn);
}

function summerMissing() {
  if (ctx.summer || !summerOpen(ctx.me)) return '';
  return html`<section class="panel" id="summer" role="alert" aria-labelledby="h-summer-missing"><h2 id="h-summer-missing">Your Summer did not load</h2>
    <p>The game is still open until the offseason sim. It just did not show up this time.</p>
    <button type="button" class="btn small" data-summer-retry>Try again</button></section>`;
}

function render() {
  ctx.timers.forEach(clearInterval);
  ctx.timers = [];
  // Redraw at the page's cutoff, on the database's clock, and when the reset window ends.
  for (const cut of [atLock(ctx.me, render), atTime(ctx.me.player?.respec_until, render, { now: () => nowFor(ctx.me) })]) if (cut) ctx.timers.push(cut);
  mount(app, html`
    ${ctx.mode === 'demo' ? html`<p class="demo-note">Demo mode. Everything you do here is saved in this browser only. ${demoSummerLink(ctx)}</p>` : ''}
    ${ctx.flagsFailed ? html`<p class="pacing-err" role="alert">Reload to check your choices.</p>` : ''}
    ${stripSection(ctx)}
    ${respecSection(ctx)}
    ${declareSection(ctx)}
    ${headerSection(ctx)}
    ${summerGame(ctx)}${summerMissing()}
    ${outcomesSection(ctx)}
    ${cardsSection(ctx)}
    ${weekSection(ctx)}
    ${collegeSection(ctx)}
    ${contractSection(ctx)}
    ${minutesSection(ctx)}
    ${summerJournal(ctx)}
    ${treeSection(ctx)}
    ${traitsBlock(ctx.publicPlayer?.traits, {
      loadoutOn: ctx.flags?.trait_loadout_v1 === true && ctx.me.player.status === 'active',
      ownerTraits: ctx.me.player.owner_progress?.traits,
      pinnedTrait: ctx.me.player.pinned_trait,
      locked: simState(ctx.me) !== 'open',
      busy: Boolean(ctx.pinBusy),
      flagsFailed: Boolean(ctx.flagsFailed),
    })}
    ${coachSection(ctx.publicPlayer?.coach, ctx.publicPlayer?.depth, {
      progressView: ctx.flags?.progress_view_v1 === true,
      ownerTrust: ctx.me.player.owner_progress?.trust,
      stalePublic: ctx.recapFresh === false,
      publicTeam: ctx.publicPlayer?.team || null,
    })}
    <div class="grid two me-bottom">${ratingsSection(ctx)}${spotSection(ctx)}</div>`);
  wireHeaderTimed();
  wireWeek(app, ctx, { redraw: redrawWeek, save: saveWeek });
  wireTree(app, ctx, { buy, pickSide });
  wireOffers(app);
  wireSummer(app, ctx, summerApi);
}

function redrawWeek(from) {
  const key = from && ['focus', 'challenge', 'slider'].filter((k) => from.dataset[k] != null)
    .map((k) => `[data-${k}="${from.dataset[k]}"]`).join('');
  const holder = document.createElement('div');
  mount(holder, weekSection(ctx));
  app.querySelector('#week').replaceWith(holder.firstElementChild);
  wireWeek(app, ctx, { redraw: redrawWeek, save: saveWeek });
  if (key) app.querySelector('#week ' + key)?.focus({ preventScroll: true });
}

async function loadMove() {
  const live = ctx.me?.player?.status === 'active';
  ctx.me.move = live ? await ctx.backend.call('cv2_my_move', {}).catch((err) => { console.warn(err); return { failed: true }; }) : null;
}

// An unsaved week belongs to one player and one sim. When either changes it starts fresh.
function syncDraft() {
  const key = ctx.me.player.id + ':' + (ctx.me.next_sim?.id ?? '');
  if (ctx.draft?.dirty && ctx.draftKey === key) return;
  if (ctx.draft?.dirty) toast('The sim moved on before you saved, so your week starts fresh.');
  ctx.draft = freshDraft(ctx.me);
  ctx.draftKey = key;
}

async function loadFlags() {
  const res = ctx.mode === 'demo' && ctx.backend.flags
    ? await ctx.backend.flags()
    : await loadPacingFlags();
  ctx.flags = res.flags;
  ctx.flagsFailed = res.failed;
}

async function refresh() {
  await Promise.all([
    ctx.backend.me().then((m) => { ctx.me = m; }),
    loadFlags(),
  ]);
  await loadMove();
  syncDraft();
  render();
}

async function act(name, args, good) {
  try {
    await ctx.backend.call(name, args);
    if (good) toast(good, 'good');
    await refresh();
    return true;
  } catch (err) {
    toast(err.message || 'That did not work. Try again in a sec.');
    return false;
  }
}

/** A pick behind a confirm sheet. The open sheet greys out Yes once check() says closed, the tap checks again right
 * before the call, and a refusal reloads the page and says what stood. */
async function confirmPick(sheet, check, name, args, good, stood) {
  if (!(await confirmSheet({ ...sheet, check }))) return false;
  const why = check();
  if (why) {
    render();
    toast(why + ' ' + stood());
    return false;
  }
  try {
    await ctx.backend.call(name, args);
  } catch (err) {
    await refresh().catch(() => render());
    toast((err.message || 'That did not work.') + ' ' + stood());
    return false;
  }
  if (good) toast(good, 'good');
  await refresh().catch((err) => toast(err.message || 'That did not work. Try again in a sec.'));
  return true;
}

const pickShut = () => lockLine(pickState(ctx.me), ctx.me);
const moveShut = () => lockLine(moveState(ctx.me), ctx.me);
const teamName = (code) => (ctx.teams?.[code] ? ctx.teams[code].city + ' ' + ctx.teams[code].nickname : code);
const pickedTeam = (list) => (list || []).find((o) => o.status === 'picked')?.team;
const stoodCollege = () => (pickedTeam(ctx.me.college_offers) ? 'Your pick is still ' + teamName(pickedTeam(ctx.me.college_offers)) + '.' : 'No school is picked.');
const stoodContract = () => (pickedTeam(ctx.me.contract_offers) ? 'Your deal is still with ' + teamName(pickedTeam(ctx.me.contract_offers)) + '.' : 'No deal is picked.');
const stoodDraft = () => (ctx.me.player.declare_early ? 'You are still in the draft.' : 'You are still in college.');
const stoodMove = () => {
  const req = ctx.me.move?.request;
  if (!req || !['open', 'offered'].includes(req.status)) return 'No request is filed.';
  const pick = pickedTeam(ctx.me.move?.offers);
  return 'Your request still stands' + (pick ? ', with ' + teamName(pick) + ' picked.' : '.');
};

/** Dated from the moment the purchase was accepted: a sim already running does not pick it up. */
function receipt(node, me, out = {}, at = nowFor(me)) {
  const r = me.player.ratings || {};
  const moves = Object.entries(node.effects?.ratings || {}).filter(([k, v]) => v && r[k] != null)
    .map(([k, v]) => `${ratingLabel(k)} ${r[k]} to ${r[k] + v}`);
  const sim = me.next_sim;
  const running = !sim || (sim.status && sim.status !== 'scheduled') || Date.parse(sim.scheduled_at || '') <= at;
  const paid = Number.isFinite(out.cost_paid) ? ' for ' + out.cost_paid + ' skill points' : '';
  return node.name + ' is yours' + paid + '.' + (moves.length ? ' ' + moves.join(', ') + (running ? ' after the sim that is running now.' : ' when ' + simName(me) + ' runs.') : '');
}

async function buy(node) {
  const me = ctx.me;
  try {
    const out = await ctx.backend.call('cv2_buy_node', { node_id: node.id });
    ctx.lastBuy = receipt(node, me, out || {});
  } catch (err) {
    toast(err.message || 'That did not work. Try again in a sec.');
    return false;
  }
  await refresh().catch((err) => toast(err.message || 'That did not work. Try again in a sec.'));
  return true;
}

async function pickSide(pathId) {
  const path = ctx.index.paths.get(pathId);
  const rules = sideRules(ctx.index);
  const yes = await confirmSheet({
    title: 'Make ' + (path?.name || pathId) + ' your side path?',
    text: 'You can learn its plain skills for ' + rules.price_mult + 'x the price. Specialties and signature moves stay with full ' + (path?.name || pathId) + ' players. Opening it costs ' + rules.open_cost + ' points, and you only get one.',
    yes: 'Open it for ' + rules.open_cost,
  });
  if (yes) act('cv2_pick_side_path', { path_id: pathId }, (path?.name || pathId) + ' is your side path.');
}

const summerApi = {
  step: (step, choice, extra = {}) => ctx.backend.call('cv2_summer_step', { step, choice, expected_sim: ctx.me.next_sim?.id ?? null,
    expected_season: ctx.me.next_sim?.season ?? null, content_version: ctx.summer?.version ?? null, for_player: ctx.me.player.id, ...extra }),
  reload: async () => { ctx.me = await ctx.backend.me(); },
  changed: () => redrawStatus(),
};

/** After a summer pick: the strip (due count, clock) and the header (to-do list, next deadline) read the new run. */
function redrawStatus() {
  ctx.headTimers?.forEach(clearInterval);
  for (const [sel, part] of [['.me-strip', stripSection], ['.me-head', headerSection]]) {
    const old = app.querySelector(sel);
    if (!old) continue;
    const holder = document.createElement('div');
    mount(holder, part(ctx));
    if (holder.firstElementChild) old.replaceWith(holder.firstElementChild);
  }
  wireHeaderTimed();
}

function wireHeaderTimed() {
  const n = ctx.timers.length;
  wireHeader(app, ctx);
  ctx.headTimers = ctx.timers.slice(n);
}

async function saveWeek() {
  const d = ctx.draft;
  const btn = app.querySelector('#save-week');
  btn.disabled = true;
  btn.textContent = 'Saving...';
  d.dirty = false;
  const sim = draftSim();
  const ok = await act('cv2_set_week', { focus: d.focus, challenge_id: d.challenge, sliders: d.sliders, expected_sim: sim });
  if (ok) {
    ctx.weekSaved = true;
    ctx.draft = freshDraft(ctx.me);
    redrawWeek();
    // The receipt can land under the dock on a phone: bring all of it above.
    requestAnimationFrame(() => liftAbove(app.querySelector('#week-msg')));
    return;
  }
  d.dirty = true;
  const next = await ctx.backend.me().catch(() => null);
  const nextSim = next?.next_sim?.id ?? null;
  if (!next?.player) return redrawWeek();
  if (nextSim === null || nextSim === sim) {
    // Same sim or none: keep his picks, but take the fresh lock state (running, moved start time, gone).
    next.move ??= ctx.me.move;
    ctx.me = next;
    return render();
  }
  // The sim he was planning for already ran. Keep his picks for the next one; he saves again on purpose.
  ctx.me = next;
  await loadMove();
  if (d.challenge && !(ctx.me.challenge_offers || []).some((o) => o.challenge_id === d.challenge)) d.challenge = null;
  ctx.draftKey = ctx.me.player.id + ':' + nextSim;
  render();
  toast('That sim already ran. Your picks are still here. Save again to use them for the next one.');
}

// The sim the unsaved week was made for (syncDraft keys a draft by player and sim).
function draftSim() {
  return Number(String(ctx.draftKey || '').split(':')[1]) || (ctx.me.next_sim?.id ?? null);
}

// A link into a folded section opens the fold first, so the jump lands on something he can see.
app.addEventListener('click', (e) => {
  const a = e.target.closest('a[href^="#"]');
  const to = a && a.getAttribute('href').length > 1 ? document.getElementById(a.getAttribute('href').slice(1)) : null;
  for (let d = to?.closest('details:not([open])'); d; d = d.parentElement?.closest('details:not([open])')) d.open = true;
}, true);

app.addEventListener('click', async (e) => {
  const opt = e.target.closest('[data-option]');
  if (opt) {
    const card = opt.closest('[data-deal]');
    card.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    opt.classList.add('chosen');
    const ok = await act('cv2_answer_card', { deal_id: Number(card.dataset.deal), option_id: opt.dataset.option });
    // Refused: the page was out of date. Reload so the buttons come back or lock to match.
    if (!ok) await refresh().catch(() => render());
    return ok;
  }
  const offer = e.target.closest('[data-offer]');
  if (offer) {
    return confirmPick({ title: 'Commit to ' + offer.dataset.team + '?', text: 'The other offers go away for good. This is where you play next year.', yes: 'Yes, commit', no: 'Not yet' },
      pickShut, 'cv2_pick_college', { offer_id: Number(offer.dataset.offer) }, 'Committed. Big day.', stoodCollege);
  }
  if (e.target.closest('[data-move-ask]')) {
    const ask = e.target.closest('[data-move-ask]').textContent.trim();
    return confirmPick({ title: ask + '?', text: costLine(ctx.me.move) + ' You get a roster spot somewhere new, not minutes. Those you earn. Nothing moves until the offseason, and you only get one ask a season.', yes: ask, no: 'Not yet' },
      moveShut, 'cv2_request_move', {}, 'Request filed. Now we wait.', stoodMove);
  }
  if (e.target.closest('[data-move-withdraw]')) {
    return confirmPick({ title: 'Pull your request?', text: 'You stay where you are. The fans and mood you spent do not come back, and this season\'s ask is used up.', yes: 'Pull it', no: 'Keep it' },
      moveShut, 'cv2_withdraw_move', {}, 'Request pulled. You stay put.', stoodMove);
  }
  const move = e.target.closest('[data-move-pick]');
  if (move) {
    return confirmPick({ title: 'Pick ' + move.dataset.team + '?', text: 'You move there in the offseason if a seat is still open. You can switch until then. A roster spot, not a starting job.', yes: 'Pick them', no: 'Not yet' },
      moveShut, 'cv2_pick_transfer', { offer_id: Number(move.dataset.movePick) }, 'Picked. Pack a bag.', stoodMove);
  }
  const deal = e.target.closest('[data-contract]');
  if (deal) {
    return confirmPick({ title: 'Sign with ' + deal.dataset.team + '?', text: 'You can still switch until free agency runs.', yes: 'Sign it', no: 'Not yet' },
      pickShut, 'cv2_pick_contract', { offer_id: Number(deal.dataset.contract) }, 'Deal picked. Pen is ready.', stoodContract);
  }
  const declare = e.target.closest('[data-declare]');
  if (declare) {
    const going = declare.dataset.declare === 'yes';
    return confirmPick(going
      ? { title: 'Enter the draft early?', text: 'You skip the rest of your college years and go in the draft. Where you land depends on how you played.', yes: 'Enter the draft' }
      : { title: 'Stay in college?', text: 'You pull out of the draft and play another year.', yes: 'Stay in college' },
    () => declareWhy(ctx.me, going), 'cv2_declare_early', { declare_flag: going }, going ? 'You are in the draft.' : 'You are staying put.', stoodDraft);
  }
  if (e.target.closest('[data-recap-open]')) return openRecap(ctx);
  if (e.target.closest('[data-move-retry]')) return loadMove().then(render);
  if (e.target.closest('[data-summer-retry]')) {
    return loadContentFile('summer').then((s) => { ctx.summer = s; render(); }, () => toast('Still no luck. Try again in a minute.'));
  }
  const boost = e.target.closest('[data-boost]');
  if (boost) return focusNode(app, ctx, boost.dataset.boost);
  if (e.target.closest('[data-switch]')) {
    import('../lib/player-picker.js?v=d3669d698f').then((m) => m.openPlayerPicker());
    return;
  }
  if (e.target.closest('[data-respec]')) {
    const shut = () => respecShut(ctx.me);
    return confirmPick({ title: 'Reset your skill tree?', text: 'Your path, specialty and signature skills go back and you get those points, minus the reset cost. Your core skills stay. Your path, specialty and signature open up again.', yes: 'Reset it' },
      shut, 'cv2_respec', {}, 'Tree reset. Fresh start.', () => 'Your tree is as it was.');
  }
  const pinBtn = e.target.closest('[data-pin-trait]');
  if (pinBtn) {
    if (ctx.pinBusy || ctx.flagsFailed || simState(ctx.me) !== 'open') return;
    const traitId = pinBtn.dataset.pinTrait || null;
    ctx.pinBusy = true;
    render();
    try {
      await ctx.backend.call('cv2_pin_trait', { trait_id: traitId, expected_sim: ctx.me.next_sim?.id ?? null });
      toast(traitId ? 'Trait pinned for next sim.' : 'Back to automatic picks.', 'good');
    } catch (err) {
      toast(err.message || 'Could not update your pinned trait.');
    } finally {
      ctx.pinBusy = false;
      await refresh().catch(() => render());
    }
    return;
  }
});

app.addEventListener('change', (e) => {
  if (!e.target.matches('[data-move-rank]')) return;
  if (moveShut()) { toast(moveShut() + ' ' + stoodMove()); render(); return; }
  act('cv2_rank_trade', { offer_ids: rankedOffers(app) }, 'Rankings saved.');
});

function loadFanRows(demo) {
  if (demo) return ctx.backend.fanLog?.() || null;
  const id = encodeURIComponent(ctx.me.player.id);
  return select('cv2_fan_log', `player_id=eq.${id}&select=sim_id,total,sources,moments&order=sim_id.desc&limit=2`).catch(() => null);
}

function prepRecap(pub, fanRows, schedule, demo) {
  const a = Date.parse(ctx.universe?.next_sim_at || '');
  const b = Date.parse(ctx.me.next_sim?.scheduled_at || '');
  ctx.recapFresh = demo || !ctx.me.next_sim || Math.abs(a - b) < 120e3;
  ctx.recap = buildRecap({ me: ctx.me, publicPlayer: ctx.recapFresh ? pub : null, schedule, fanRows, prevRatings: previousRatings(ctx.me) });
  ctx.recapReady = hasNews(ctx.recap);
}

async function boot() {
  loadingMessage(app, 'Getting your player...');
  try {
    const auth = await initAuth();
    if (auth.error) toast(auth.error.message);
    if (auth.mode === 'live' && !auth.session) return signInCard();
    const demo = auth.mode === 'demo';
    const loaded = await loadData(demo);
    Object.assign(ctx, loaded, { mode: auth.mode, index: indexTree(loaded.data.tree) });
    ctx.backend = demo ? createDemo(loaded.data) : { mode: 'live', me: loadMe, call: (name, args) => callForPlayer(name, args, ctx.me?.player?.id) };
    const rawMe = ctx.backend.me.bind(ctx.backend);
    ctx.backend.me = () => timed(rawMe);
    ctx.me = await ctx.backend.me();
    await loadFlags();
    if (ctx.me?.player) await loadMove();
    if (!ctx.me?.player) {
      mount(app, html`<section class="panel signin-card"><h1>No player yet</h1><p>Make your guy and sit down with Colby. Takes about five minutes.</p><a class="btn go" href="join.html">Make my player</a></section>`);
      return;
    }
    if (['pending', 'active'].includes(ctx.me.player.status)) rememberPlayer(ctx.me.player.id);
    const prep = ctx.me.player.level === 'prep' && (ctx.me.college_offers || []).length;
    const level = ctx.me.player.level;
    const pubLoad = findPublic(ctx.me, demo);
    const twin = demo ? await pubLoad : null;
    if (twin && ctx.backend.adopt) {
      ctx.backend.adopt(twin);
      ctx.me = await ctx.backend.me();
      await loadMove();
    }
    const [pub, spot, college, fanRows, schedule] = await Promise.all([
      pubLoad,
      loadSpot(ctx).catch(() => null),
      prep ? getJson('leagues/college/standings.json').catch(() => null) : null,
      loadFanRows(demo),
      level ? getJson('leagues/' + level + '/schedule.json').catch(() => null) : null,
    ]);
    Object.assign(ctx, { publicPlayer: pub, spot, collegeStandings: college, schedule });
    syncDraft();
    ctx.treeLevel = ctx.me.player.level;
    prepRecap(pub, fanRows, schedule, demo);
    render();
    // A link from Home or the to-do list (me.html#week and the like) lands on its section once it exists.
    if (location.hash.length > 1) requestAnimationFrame(() => jumpTo(document.getElementById(decodeURIComponent(location.hash.slice(1)))));
    const seen = readSeen(ctx.me.player.id);
    if (ctx.recapReady && !location.hash && shouldShow(seen, ctx.recap.simId, ctx.recapFresh)) openRecap(ctx);
  } catch (err) {
    console.error(err);
    errorMessage(app, 'Could not load your player. Try again in a minute.');
  }
}

// A new sim landed while this page sat in a background tab or the back/forward cache. Reload the data in place and
// keep an unsaved week.
async function republish() {
  if (!ctx.me?.player || !ctx.backend) return;
  try {
    const demo = ctx.mode === 'demo';
    const uni = await loadUniverse({ orEmpty: true });
    Object.assign(ctx, { universe: uni.universe, teams: uni.teams });
    await Promise.all([
      ctx.backend.me().then((m) => { ctx.me = m; }),
      loadFlags(),
    ]);
    if (!ctx.me?.player) return location.reload();
    await loadMove();
    const level = ctx.me.player.level;
    const prep = level === 'prep' && (ctx.me.college_offers || []).length;
    const [pub, spot, college, fanRows, schedule] = await Promise.all([
      findPublic(ctx.me, demo),
      loadSpot(ctx).catch(() => null),
      prep ? getJson('leagues/college/standings.json').catch(() => null) : null,
      loadFanRows(demo),
      level ? getJson('leagues/' + level + '/schedule.json').catch(() => null) : null,
    ]);
    Object.assign(ctx, { publicPlayer: pub, spot, collegeStandings: college, schedule });
    syncDraft();
    prepRecap(pub, fanRows, schedule, demo);
    render();
    toast('A new sim just landed. Your page is up to date.', 'good');
  } catch (err) {
    console.warn(err);
    toast('A new sim landed. Reload the page to see it.');
  }
}

window.addEventListener('cv:published', (e) => { e.preventDefault(); republish(); });

boot();
