import { html, mount, errorMessage, loadingMessage } from '../lib/dom.js?v=fe694eb2db';
import { initShell } from '../lib/shell.js?v=09d1ba01fd';
import { getJson, loadUniverse } from '../lib/data.js?v=852d1f1cae';
import { initAuth } from '../lib/auth.js?v=a1eaae4bca';
import { rpc, signIn } from '../lib/supabase.js?v=ecf5a7fe9a';
import { loadContentFile, loadGameFile } from '../join/data.js?v=662bc2f0fb';
import { colbyPix } from '../join/colby.js?v=a7a9e50ed3';
import { toCanvas } from '../join/pixel.js?v=676662ff72';
import { indexTree } from './rules.js?v=3fe336d4b4';
import { createDemo } from './demo.js?v=067b79b15f';
import { confirmSheet, toast } from './ui.js?v=95d373b988';
import { headerSection, stripSection, wireHeader } from './header-ui.js?v=c39b8bb620';
import { freshDraft, weekSection, wireWeek } from './week-ui.js?v=236806e435';
import { cardsSection, declareSection, respecSection } from './cards-ui.js?v=526821a564';
import { collegeSection, wireOffers } from './offers-ui.js?v=09d3a10f73';
import { contractSection } from './contracts-ui.js?v=c217b85e5c';
import { loadSpot, spotSection } from './spot-ui.js?v=cbecbdecc2';
import { treeSection, wireTree } from './tree-ui.js?v=d9400f9734';
import { ratingsSection } from './ratings-ui.js?v=f8ad0e92dc';

initShell('me.html');
const app = document.getElementById('app');
const ctx = { timers: [], treeScroll: {} };

async function loadData(demo) {
  const game = ['tree', 'training', 'sliders', 'archetypes', 'creator'];
  const content = demo ? ['colby', 'choice_cards', 'challenges'] : ['colby'];
  const [g, c, uni, pitches] = await Promise.all([
    Promise.all(game.map(loadGameFile)),
    Promise.all(content.map(loadContentFile)),
    loadUniverse({ orEmpty: true }),
    loadContentFile('college_pitches').catch(() => ({})),
  ]);
  const data = Object.fromEntries(game.map((k, i) => [k, g[i]]));
  data.colby = c[0];
  data.college_pitches = pitches || {};
  if (demo) Object.assign(data, { cards: c[1], challenges: c[2], universe: uni.universe });
  return { data, universe: uni.universe, teams: uni.teams };
}

async function findPublic(me, demo) {
  const index = await getJson('players/index.json').catch(() => null);
  if (!index) return null;
  const p = me.player;
  const want = (p.first_name + ' ' + p.last_name).toLowerCase();
  const hit = p.public_id ? { id: p.public_id }
    : index.players.find((x) => x.name.toLowerCase() === want) || (demo ? index.players.find((x) => x.friend && x.level === p.level) : null);
  return hit ? getJson('players/' + hit.id + '.json').catch(() => null) : null;
}

function signInCard() {
  mount(app, html`<section class="panel signin-card"><canvas id="colby-big" aria-hidden="true"></canvas>
    <h1>Your player lives here</h1><p>Sign in with Discord to see him, spend points and set your week.</p>
    <button type="button" class="btn go" id="go-signin">Sign in with Discord</button></section>`);
  toCanvas(colbyPix({ mouth: 'open' }), app.querySelector('#colby-big'));
  app.querySelector('#go-signin').addEventListener('click', signIn);
}

function render() {
  ctx.timers.forEach(clearInterval);
  ctx.timers = [];
  mount(app, html`
    ${ctx.mode === 'demo' ? html`<p class="demo-note">Demo mode. Everything you do here is saved in this browser only.</p>` : ''}
    ${stripSection(ctx)}
    ${respecSection(ctx)}
    ${declareSection(ctx)}
    ${headerSection(ctx)}
    ${cardsSection(ctx)}
    ${weekSection(ctx)}
    ${collegeSection(ctx)}
    ${contractSection(ctx)}
    ${treeSection(ctx)}
    <div class="grid two me-bottom">${ratingsSection(ctx)}${spotSection(ctx)}</div>`);
  wireHeader(app, ctx);
  wireWeek(app, ctx, { redraw: redrawWeek, save: saveWeek });
  wireTree(app, ctx, { buy });
  wireOffers(app);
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

async function refresh() {
  ctx.me = await ctx.backend.me();
  if (!ctx.draft || !ctx.draft.dirty) ctx.draft = freshDraft(ctx.me);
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

const buy = (node) => act('cv2_buy_node', { node_id: node.id }, node.name + ' is yours.');

async function saveWeek() {
  const d = ctx.draft;
  const btn = app.querySelector('#save-week');
  btn.disabled = true;
  btn.textContent = 'Saving...';
  d.dirty = false;
  const ok = await act('cv2_set_week', { focus: d.focus, challenge_id: d.challenge, sliders: d.sliders });
  if (ok) {
    ctx.weekSaved = true;
    ctx.draft = freshDraft(ctx.me);
    redrawWeek();
  } else {
    d.dirty = true;
    redrawWeek();
  }
}

app.addEventListener('click', async (e) => {
  const opt = e.target.closest('[data-option]');
  if (opt) {
    const card = opt.closest('[data-deal]');
    card.querySelectorAll('button').forEach((b) => { b.disabled = true; });
    opt.classList.add('chosen');
    return act('cv2_answer_card', { deal_id: Number(card.dataset.deal), option_id: opt.dataset.option });
  }
  const offer = e.target.closest('[data-offer]');
  if (offer) {
    const yes = await confirmSheet({ title: 'Commit to ' + offer.dataset.team + '?', text: 'The other offers go away for good. This is where you play next year.', yes: 'Yes, commit', no: 'Not yet' });
    if (yes) act('cv2_pick_college', { offer_id: Number(offer.dataset.offer) }, 'Committed. Big day.');
    return;
  }
  const deal = e.target.closest('[data-contract]');
  if (deal) {
    const yes = await confirmSheet({ title: 'Sign with ' + deal.dataset.team + '?', text: 'You can still switch until free agency runs.', yes: 'Sign it', no: 'Not yet' });
    if (yes) act('cv2_pick_contract', { offer_id: Number(deal.dataset.contract) }, 'Deal picked. Pen is ready.');
    return;
  }
  const declare = e.target.closest('[data-declare]');
  if (declare) {
    const going = declare.dataset.declare === 'yes';
    const yes = await confirmSheet(going
      ? { title: 'Enter the draft early?', text: 'You skip the rest of your college years and go in the draft. Where you land depends on how you played.', yes: 'Enter the draft' }
      : { title: 'Stay in college?', text: 'You pull out of the draft and play another year.', yes: 'Stay in college' });
    if (yes) act('cv2_declare_early', { declare_flag: going }, going ? 'You are in the draft.' : 'You are staying put.');
    return;
  }
  if (e.target.closest('[data-respec]')) {
    const yes = await confirmSheet({ title: 'Reset your skill tree?', text: 'Your path, specialty and signature skills go back and you get those points, minus the reset cost. Your core skills stay. Your path, specialty and signature open up again.', yes: 'Reset it' });
    if (yes) act('cv2_respec', {}, 'Tree reset. Fresh start.');
  }
});

async function boot() {
  loadingMessage(app, 'Getting your player...');
  try {
    const auth = await initAuth();
    if (auth.error) toast(auth.error.message);
    if (auth.mode === 'live' && !auth.session) return signInCard();
    const demo = auth.mode === 'demo';
    const loaded = await loadData(demo);
    Object.assign(ctx, loaded, { mode: auth.mode, index: indexTree(loaded.data.tree) });
    ctx.backend = demo ? createDemo(loaded.data) : { mode: 'live', me: () => rpc('cv2_me'), call: (name, args) => rpc(name, args) };
    ctx.me = await ctx.backend.me();
    if (!ctx.me?.player) {
      mount(app, html`<section class="panel signin-card"><h1>No player yet</h1><p>Make your guy and sit down with Colby. Takes about five minutes.</p><a class="btn go" href="join.html">Make my player</a></section>`);
      return;
    }
    const prep = ctx.me.player.level === 'prep' && (ctx.me.college_offers || []).length;
    const [pub, spot, college] = await Promise.all([
      findPublic(ctx.me, demo),
      loadSpot(ctx).catch(() => null),
      prep ? getJson('leagues/college/standings.json').catch(() => null) : null,
    ]);
    Object.assign(ctx, { publicPlayer: pub, spot, collegeStandings: college });
    ctx.draft = freshDraft(ctx.me);
    ctx.treeLevel = ctx.me.player.level;
    render();
  } catch (err) {
    console.error(err);
    errorMessage(app, 'Could not load your player. Try again in a minute.');
  }
}

boot();
