import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

// Review 3, finding 9: college, contract, transfer and week buttons lock by the same rule the database applies.
globalThis.document ??= { createElement: () => ({ getContext: () => ({ createImageData: (w, h) => ({ data: new Uint8Array(w * h * 4) }), putImageData() {} }), style: {}, toDataURL: () => 'data:,' }) };
const { collegeSection } = await import('./offers-ui.js');
const { contractSection } = await import('./contracts-ui.js');
const { minutesSection } = await import('./moves-ui.js');
const { weekSection, freshDraft } = await import('./week-ui.js');
const { mount } = await import('../lib/dom.js');

const game = (name) => JSON.parse(readFileSync(new URL('../../../game/' + name + '.json', import.meta.url), 'utf8'));
const data = { training: game('training'), sliders: game('sliders') };
const soon = new Date(Date.now() + 3 * 3600e3).toISOString();
const gone = new Date(Date.now() - 60e3).toISOString();
const sim = (kind, at) => (at === false ? null : { id: 12, seq: 40, season: 2030, kind, status: 'scheduled', scheduled_at: at });
const draw = (fn, ctx) => { const box = {}; mount(box, fn(ctx)); return box.innerHTML; };
const live = (html, attr) => (html.match(new RegExp('<(button|select)[^>]*' + attr + '[^>]*>', 'g')) || []).filter((t) => !/ disabled/.test(t)).length;
const off = (html, attr) => (html.match(new RegExp('<(button|select)[^>]*' + attr + '[^>]*>', 'g')) || []).filter((t) => / disabled/.test(t)).length;

// College picks: the database refuses once the offseason sim is due, and while nothing is scheduled.
{
  const ctx = (kind, at) => ({ teams: {}, data: {}, me: { player: { level: 'prep', first_name: 'Bo', last_name: 'Lee', ratings: {} }, next_sim: sim(kind, at),
    college_offers: [{ id: 1, team: 'AAA', status: 'offered' }, { id: 2, team: 'BBB', status: 'offered' }] } });
  assert.equal(live(draw(collegeSection, ctx('offseason', soon)), 'data-offer='), 2, 'open: both Commit buttons work');
  const past = draw(collegeSection, ctx('offseason', gone));
  assert.equal(off(past, 'data-offer='), 2, 'past the offseason cutoff: locked');
  assert.match(past, /locked/i);
  assert.equal(off(draw(collegeSection, ctx('regular', gone)), 'data-offer='), 2, 'review 4: an in-season sim past its start time closes college picks too (cv2_lock_sim)');
  const none = draw(collegeSection, ctx('regular', false));
  assert.equal(off(none, 'data-offer='), 2, 'no scheduled sim: paused');
  assert.match(none, /next sim is set/);
}

// Contract picks: same rule. The offer selection itself belongs to activeContracts and is not tested here.
{
  const ctx = (at) => ({ teams: {}, me: { player: { level: 'pro', team: 'AAA' }, next_sim: sim('offseason', at),
    contract_offers: [{ id: 1, team: 'AAA', status: 'offered', season: 2030, salary: 2, years: 2 }, { id: 2, team: 'BBB', status: 'picked', season: 2030, salary: 3, years: 1 }] } });
  assert.equal(live(draw(contractSection, ctx(soon)), 'data-contract='), 1, 'open: the unpicked offer can be signed');
  const past = draw(contractSection, ctx(gone));
  assert.equal(off(past, 'data-contract='), 1, 'past the cutoff: locked');
  assert.match(past, /locked/i);
}

// Transfers: pick, rank, ask and pull all refuse at any sim's start time and while a sim runs.
{
  const move = (kind, status, extra = {}) => ({ enabled: true, eligible: true, watch: { buried: 3, need: 3 },
    request: { id: 1, kind, status, season: 2030, pick: null }, offers: [{ id: 5, team: 'AAA', status: 'offered' }, { id: 6, team: 'BBB', status: 'offered' }], ...extra });
  const ctx = (m, kind, at) => ({ teams: {}, me: { player: { level: 'prep', status: 'active' }, next_sim: sim(kind, at), move: m } });
  const open = draw(minutesSection, ctx(move('transfer', 'offered'), 'offseason', soon));
  assert.equal(live(open, 'data-move-pick='), 2);
  assert.equal(live(open, 'data-move-withdraw'), 1);
  const past = draw(minutesSection, ctx(move('transfer', 'offered'), 'offseason', gone));
  assert.equal(off(past, 'data-move-pick='), 2, 'past the cutoff: no picks');
  assert.equal(off(past, 'data-move-withdraw'), 1, 'and no pulling the request');
  const trade = draw(minutesSection, ctx(move('trade', 'offered'), 'regular', gone));
  assert.equal(off(trade, 'data-move-rank='), 2, 'in-season cutoff also closes trade rankings');
  const ask = draw(minutesSection, ctx({ enabled: true, eligible: true, watch: { buried: 3, need: 3 } }, 'regular', false));
  assert.equal(off(ask, 'data-move-ask'), 1, 'no scheduled sim: the ask waits');
  assert.match(ask, /next sim is set/);
  assert.equal(live(draw(minutesSection, ctx({ enabled: true, eligible: true, watch: { buried: 3, need: 3 } }, 'regular', soon)), 'data-move-ask'), 1);
}

// The week: no challenge cards when the next sim is the offseason. It has no games to count.
{
  const ctx = (kind) => {
    const me = { player: { level: 'prep', sliders: {}, slider_ranges: {} }, next_sim: sim(kind, soon), week: null,
      challenge_offers: [{ challenge_id: 'c1', tier: 'easy', text: 'Score 10' }] };
    return { me, data, draft: freshDraft(me), publicPlayer: null };
  };
  assert.ok(draw(weekSection, ctx('regular')).includes('data-challenge='), 'in season the challenges show');
  const html = draw(weekSection, ctx('offseason'));
  assert.ok(!html.includes('data-challenge='), 'offseason: no challenge cards');
  assert.ok(!html.includes('Weekly challenge'), 'and no challenge heading');
  assert.ok(html.includes('save-week'), 'the week itself can still be saved');
}
console.log('locks ok');

// Review 4, finding 6: the reviewer's decision matrix, row by row. O: the control is live and the database takes it.
// X: the control is absent or off and the database refuses it. Every lock reads the same states as the database:
// any running sim, no scheduled sim and a passed start time all refuse; a blank start time does not.
{
  const { cardsSection, declareSection, respecSection } = await import('./cards-ui.js');
  const { manageHtml } = await import('../fans/manage.js');
  const { todoGroups } = await import('./todo.js');
  const { syncClock } = await import('./due.js');
  const MODES = ['open', 'running', 'none', 'past', 'notime', 'overlap'];
  const meFor = (kind, mode, extra = {}) => ({
    now: new Date().toISOString(),
    sim_running: mode === 'running' || mode === 'overlap',
    next_sim: ['running', 'none'].includes(mode) ? null
      : { id: 20, seq: 41, season: 2040, kind, status: 'scheduled', scheduled_at: mode === 'past' ? gone : mode === 'notime' ? null : soon },
    last_sim: { id: 19, seq: 40, season: 2040, kind: 'regular', status: 'done' },
    player: { level: 'college', status: 'active', first_name: 'Bo', last_name: 'Lee', ratings: {}, sliders: {}, slider_ranges: {}, team: 'AAA' },
    week: null, challenge_offers: [{ challenge_id: 'c1', tier: 'easy', text: 'Score 10' }],
    open_cards: [{ id: 1, deadline_seq: 41, answer: null, title: 'T', body: 'B', options: [{ id: 'a', label: 'A' }] },
      { id: 2, deadline_seq: 43, answer: null, title: 'T', body: 'B', options: [{ id: 'a', label: 'A' }] }],
    ...extra,
  });
  const on = (html, attr) => (html.match(new RegExp('<(button|select)[^>]*' + attr + '[^>]*>', 'g')) || []).some((t) => !/ disabled/.test(t));
  const move = (kind, status, more = {}) => ({ enabled: true, eligible: !status, watch: { buried: 3, need: 3 },
    request: status ? { id: 1, kind, status, season: 2040, pick: null } : null, offers: [{ id: 5, team: 'BBB', status: 'offered' }], ...more });
  const sponsorPage = (me, more = {}) => ({ player: { level: 'college', fans: 50, fan_split: {} }, ...sponsorBase(me), ...more });
  const sponsorBase = (me) => ({ owner: true, enabled: true, slots: 2, next_seq: me.next_sim?.seq ?? null, next_sim: me.next_sim, sim_running: me.sim_running, now: me.now,
    deals: [{ id: 1, status: 'active', sims: 4, sims_left: 2, pay: 1, exposure: 1, tier: 1, name: 'Zap' }], offers: [{ id: 2, status: 'offered', sims: 3, pay: 1, exposure: 1, tier: 1, name: 'Fizz' }] });
  const ROWS = {
    week: (k, m) => on(draw(weekSection, { me: meFor(k, m), data, draft: freshDraft(meFor(k, m)), publicPlayer: null }), 'id="save-week"'),
    challenge: (k, m) => on(draw(weekSection, { me: meFor(k, m), data, draft: freshDraft(meFor(k, m)), publicPlayer: null }), 'data-challenge='),
    cardNext: (k, m) => on(draw(cardsSection, { me: meFor(k, m, { open_cards: [meFor(k, m).open_cards[0]] }), publicPlayer: null, teams: {} }), 'data-option='),
    cardLater: (k, m) => on(draw(cardsSection, { me: meFor(k, m, { open_cards: [meFor(k, m).open_cards[1]] }), publicPlayer: null, teams: {} }), 'data-option='),
    college: (k, m) => on(draw(collegeSection, { teams: {}, data: {}, me: meFor(k, m, { player: { ...meFor(k, m).player, level: 'prep' }, college_offers: [{ id: 1, team: 'AAA', status: 'offered', season: 2040 }] }) }), 'data-offer='),
    contract: (k, m) => on(draw(contractSection, { teams: {}, me: meFor(k, m, { player: { ...meFor(k, m).player, level: 'pro' }, contract_offers: [{ id: 1, team: 'AAA', status: 'offered', season: 2040, salary: 2, years: 2 }] }) }), 'data-contract='),
    declare: (k, m) => on(draw(declareSection, { me: meFor(k, m, { declare_open: k === 'offseason', can_declare: true }) }), 'data-declare='),
    summer: (k, m) => todoGroups(meFor(k, m, { week: {}, challenge_offers: [], open_cards: [], player: { ...meFor(k, m).player, summer_run: null } }), null, null).due.some((t) => t.label === 'Play your summer'),
    ask: (k, m) => on(draw(minutesSection, { teams: {}, me: meFor(k, m, { move: move('portal', null) }) }), 'data-move-ask'),
    withdraw: (k, m) => on(draw(minutesSection, { teams: {}, me: meFor(k, m, { move: move('portal', 'open') }) }), 'data-move-withdraw'),
    pickMove: (k, m) => on(draw(minutesSection, { teams: {}, me: meFor(k, m, { move: move('portal', 'offered') }) }), 'data-move-pick='),
    rank: (k, m) => on(draw(minutesSection, { teams: {}, me: meFor(k, m, { move: move('trade', 'offered') }) }), 'data-move-rank='),
    sign: (k, m) => on(draw(manageHtml, sponsorPage(meFor(k, m))), 'data-pick='),
    drop: (k, m) => on(draw(manageHtml, sponsorPage(meFor(k, m))), 'data-drop='),
    // Review 5, finding 10: an offer dealt before a promotion, and a full roster with an offer still showing.
    signOldLevel: (k, m) => on(draw(manageHtml, sponsorPage(meFor(k, m), { offers: [{ id: 3, level: 'prep', status: 'offered', sims: 3, pay: 1, exposure: 1, tier: 1, name: 'Test' }] })), 'data-pick='),
    signFull: (k, m) => on(draw(manageHtml, sponsorPage(meFor(k, m), { slots: 1 })), 'data-pick='),
    // The reset entry during his own window: the database waits on a set or running sim, and lets it through with none.
    respec: (k, m) => on(draw(respecSection, { data: { tree: { respec_cost: {} } }, me: meFor(k, m, { player: { ...meFor(k, m).player, respec_until: soon } }) }), 'data-respec'),
  };
  //            open running none past notime overlap
  const WANT = {
    regular: { week: 'OXXXOX', challenge: 'OXXXOX', cardNext: 'OXXXOX', cardLater: 'OXXXOX', college: 'OXXXOX', contract: 'OXXXOX',
      declare: 'XXXXXX', summer: 'XXXXXX', ask: 'OXXXOX', withdraw: 'OXXXOX', pickMove: 'OXXXOX', rank: 'OXXXOX', sign: 'OXXXOX', drop: 'OXXXOX',
      signOldLevel: 'XXXXXX', signFull: 'XXXXXX', respec: 'OXOXOX' },
    offseason: { week: 'OXXXOX', challenge: 'XXXXXX', cardNext: 'OXXXOX', cardLater: 'OXXXOX', college: 'OXXXOX', contract: 'OXXXOX',
      declare: 'OXXXOX', summer: 'OXXXXX', ask: 'XXXXXX', withdraw: 'OXXXOX', pickMove: 'OXXXOX', rank: 'OXXXOX', sign: 'OXXXOX', drop: 'OXXXOX',
      signOldLevel: 'XXXXXX', signFull: 'XXXXXX', respec: 'OXOXOX' },
  };
  const bad = [];
  for (const kind of ['regular', 'offseason']) {
    for (const [task, want] of Object.entries(WANT[kind])) {
      const got = MODES.map((m) => (ROWS[task](kind, m) ? 'O' : 'X')).join('');
      if (got !== want) bad.push(`${kind} ${task}: want ${want} got ${got}`);
    }
  }
  assert.deepEqual(bad, [], 'page and database disagree:\n' + bad.join('\n'));

  // Due before the next sim only while the database takes the action.
  for (const kind of ['regular', 'offseason']) {
    for (const m of ['running', 'none', 'past', 'overlap']) {
      assert.deepEqual(todoGroups(meFor(kind, m), null, null).due.map((t) => t.label), [], `${kind} ${m}: nothing is due`);
    }
  }

  // The server clock wins over a slow device clock.
  const slow = meFor('regular', 'open', { now: new Date(Date.now() + 4 * 3600e3).toISOString() });
  syncClock(slow);
  assert.ok(!on(draw(cardsSection, { me: slow, publicPlayer: null, teams: {} }), 'data-option='), 'server time is past the cutoff: locked even though the phone says otherwise');
  const fast = meFor('regular', 'past', { now: new Date(Date.now() - 4 * 3600e3).toISOString() });
  syncClock(fast);
  assert.ok(on(draw(cardsSection, { me: fast, publicPlayer: null, teams: {} }), 'data-option='), 'server time is before the cutoff: open even though the phone runs ahead');

  // Say only what is known.
  const none = meFor('regular', 'none');
  const weekNone = draw(weekSection, { me: none, data, draft: freshDraft(none), publicPlayer: null });
  assert.ok(!/sim runs/.test(weekNone), 'no schedule is not a running sim');
  assert.match(weekNone, /Closed for now/);
  // ux5: the lock is said once, beside the grey Save, in a neutral line rather than success green.
  assert.equal((weekNone.match(/Closed for now/g) || []).length, 1, 'one lock line');
  assert.match(weekNone, /<button[^>]*id="save-week"[^>]*disabled[^>]*>Save my week</);
  assert.match(weekNone, /<p class="muted" id="week-msg"/);
  assert.doesNotMatch(weekNone, /class="save-msg"/);
  const cardNone = draw(cardsSection, { me: none, publicPlayer: null, teams: {} });
  assert.ok(!/safe pick/.test(cardNone.replace(/No answer by then takes the safe pick/, '')), 'no guess that the safe pick is coming');
  assert.match(cardNone, /when the next sim is set/);
  assert.match(draw(weekSection, { me: meFor('regular', 'running'), data, draft: freshDraft(none), publicPlayer: null }), /Closed while the sim runs/);

  // Declaration: can_declare false locks Enter the draft with a reason. Undo stays possible.
  const fresh = (declared) => draw(declareSection, { me: meFor('offseason', 'open', { declare_open: true, can_declare: false, player: { ...none.player, declare_early: declared } }) });
  assert.ok(!on(fresh(false), 'data-declare="yes"'));
  assert.match(fresh(false), /second college season/);
  assert.ok(on(fresh(true), 'data-declare="no"'), 'a player who already declared can still stay');
  assert.ok(!todoGroups(meFor('offseason', 'open', { declare_open: true, can_declare: false, week: {}, open_cards: [] }), null, null).later.some((t) => /draft/i.test(t.label)));

  // Old offered moves from an earlier season are not current.
  const old = meFor('regular', 'open', { move: move('portal', 'offered', {}) });
  old.move.request.season = 2039;
  assert.ok(!on(draw(minutesSection, { teams: {}, me: old }), 'data-move-pick='), 'a 2039 offer cannot be picked in 2040');
  console.log('locks ok review-4 matrix');
}
