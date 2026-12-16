import { esc } from './dom.js?v=f1078e2427';
import { LEVELS } from './format.js?v=017155518b';
import { loadUniverse } from './data.js?v=4887853df1';
import { chosenPlayerId, loadMyPlayers, overall, playerHref, rememberPlayer } from './players.js?v=02201e2d97';

const STYLE = `
.pp-back { position: fixed; inset: 0; z-index: 95; display: grid; place-items: center; padding: 16px; background: rgba(10,40,70,.34); opacity: 0; transition: opacity .18s; }
.pp-back.open { opacity: 1; }
.pp-box { position: relative; width: min(560px, 100%); padding: 18px 16px 16px; border-radius: var(--r-lg, 14px); background: var(--pane), var(--glass-solid); border: 1px solid var(--pane-edge); box-shadow: 0 0 0 1px rgba(255,255,255,.9) inset, 0 18px 40px -12px rgba(0,30,60,.45); transform: translateY(10px) scale(.98); transition: transform .18s var(--ease, ease); }
.pp-back.open .pp-box { transform: none; }
.pp-box::before { content: ""; position: absolute; inset: 0 0 auto; height: 46px; border-radius: inherit; background: linear-gradient(180deg, rgba(255,255,255,.75), rgba(255,255,255,0)); pointer-events: none; }
.pp-box h2 { position: relative; margin: 0 44px 12px 2px; font-family: var(--display); font-size: 1.3rem; color: var(--head); }
.pp-x { position: absolute; top: 10px; right: 10px; width: 40px; height: 32px; border-radius: 6px; border: 1px solid var(--pane-edge); background: var(--chrome-solid); color: var(--ink-2); font-size: 1.3rem; line-height: 1; cursor: pointer; }
.pp-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.pp-card { position: relative; display: flex; flex-direction: column; align-items: center; gap: 4px; min-height: 196px; padding: 12px 8px 10px; border-radius: var(--r-md, 10px); border: 1px solid var(--pane-edge); background: linear-gradient(180deg, #fff, var(--lv-hi, var(--sky-1))); color: var(--ink); text-align: center; text-decoration: none; box-shadow: var(--pane-shadow); transition: transform .15s var(--ease, ease), box-shadow .15s; }
.pp-card:hover, .pp-card:focus-visible { transform: translateY(-2px); text-decoration: none; color: var(--ink); box-shadow: 0 0 0 2px var(--sel-edge), var(--pane-shadow); }
.pp-card.is-current { box-shadow: 0 0 0 2px var(--cheddar), var(--pane-shadow); }
.pp-card.lv-prep { --lv-hi: var(--prep-hi); } .pp-card.lv-college { --lv-hi: var(--college-hi); } .pp-card.lv-pro { --lv-hi: var(--pro-hi); }
.pp-face { width: 64px; height: 64px; display: grid; place-items: center; }
.pp-face canvas { width: 64px; height: 64px; image-rendering: pixelated; }
.pp-name { font-family: var(--display); font-weight: 800; font-size: 1.02rem; line-height: 1.15; color: var(--head); overflow-wrap: anywhere; }
.pp-meta { font-size: .8rem; color: var(--ink-3); }
.pp-stats { display: flex; gap: 6px; margin-top: auto; padding-top: 6px; }
.pp-stats span { display: flex; flex-direction: column; min-width: 44px; padding: 3px 4px; border-radius: 6px; background: rgba(255,255,255,.7); border: 1px solid rgba(156,198,230,.6); }
.pp-stats b { font-family: var(--display); font-size: .98rem; color: var(--head); line-height: 1.1; }
.pp-stats small { font-size: .66rem; color: var(--ink-3); text-transform: uppercase; letter-spacing: .03em; }
.pp-todo { position: absolute; top: 8px; right: 8px; min-width: 22px; height: 22px; padding: 0 6px; border-radius: 11px; background: var(--cheddar); color: var(--ink); font-weight: 800; font-size: .78rem; line-height: 22px; }
.pp-here { position: absolute; top: 8px; left: 8px; font-size: .68rem; font-weight: 800; color: var(--cheddar-5); text-transform: uppercase; }
.pp-new { justify-content: center; border-style: dashed; background: rgba(255,255,255,.55); color: var(--sky-5); font-weight: 800; }
.pp-new .pp-plus { font-size: 2rem; line-height: 1; }
@media (max-width: 380px) { .pp-stats span { min-width: 38px; } }
@media (prefers-reduced-motion: reduce) { .pp-back, .pp-box, .pp-card { transition: none; } }
`;

function addStyle() {
  if (document.getElementById('cv-pp-style')) return;
  const style = document.createElement('style');
  style.id = 'cv-pp-style';
  style.textContent = STYLE;
  document.head.append(style);
}

function teamLine(p, teams) {
  if (p.status === 'pending') return 'Waiting on a roster spot';
  const t = teams[p.team];
  return t ? t.city + ' ' + t.nickname : p.team || 'No team yet';
}

function cardHtml(p, teams, current) {
  const ovr = overall(p.ratings);
  const todo = Number(p.open_cards) || 0;
  return `<a class="pp-card lv-${esc(p.level)}${p.id === current ? ' is-current' : ''}" href="${playerHref(p.id)}" data-pick="${esc(p.id)}">
    ${p.id === current ? '<span class="pp-here">Now</span>' : ''}
    ${todo ? `<span class="pp-todo" title="${todo} card${todo === 1 ? '' : 's'} waiting">${todo}</span>` : ''}
    <span class="pp-face" data-face="${esc(p.id)}"></span>
    <span class="pp-name">${esc(p.first_name)} ${esc(p.last_name)}</span>
    <span class="pp-meta">#${esc(p.jersey)} · ${esc(p.position)} · ${esc(LEVELS[p.level] || p.level)}</span>
    <span class="pp-meta">${esc(teamLine(p, teams))}</span>
    <span class="pp-stats">
      <span><b>${ovr ?? '--'}</b><small>OVR</small></span>
      <span><b>${esc(p.points ?? 0)}</b><small>Points</small></span>
      <span><b>${esc(p.fans ?? 0)}</b><small>Fans</small></span>
    </span>
  </a>`;
}

async function drawFaces(box, players) {
  const mod = await import('../join/avatar.js?v=7c815eeba1').catch(() => null);
  if (!mod) return;
  for (const p of players) {
    const slot = box.querySelector(`[data-face="${CSS.escape(p.id)}"]`);
    if (slot) mod.renderAvatar(slot, { ...p.avatar, number: p.jersey, height_in: p.height_in, build: p.build }, 64, { crop: 'bust', label: p.first_name });
  }
}

export async function openPlayerPicker() {
  addStyle();
  const [{ players, cap }, uni] = await Promise.all([loadMyPlayers(true), loadUniverse({ orEmpty: true }).catch(() => ({ teams: {} }))]);
  if (players.length <= 1) {
    if (players[0]) rememberPlayer(players[0].id);
    location.href = players[0] ? playerHref(players[0].id) : 'join.html';
    return;
  }
  const current = chosenPlayerId();
  const back = document.createElement('div');
  back.className = 'pp-back';
  back.innerHTML = `<div class="pp-box" role="dialog" aria-modal="true" aria-labelledby="pp-title">
    <button type="button" class="pp-x" aria-label="Close">&times;</button>
    <h2 id="pp-title">Who are we checking on?</h2>
    <div class="pp-grid">${players.map((p) => cardHtml(p, uni.teams || {}, current)).join('')}
      ${players.length < cap ? '<a class="pp-card pp-new" href="join.html"><span class="pp-plus">+</span><span>Make another player</span></a>' : ''}
    </div></div>`;
  const opener = document.activeElement;
  const close = () => {
    back.classList.remove('open');
    document.removeEventListener('keydown', onKey);
    setTimeout(() => back.remove(), 200);
    opener?.focus?.({ preventScroll: true });
  };
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  back.addEventListener('click', (e) => {
    if (e.target === back || e.target.closest('.pp-x')) return close();
    const pick = e.target.closest('[data-pick]');
    if (pick) rememberPlayer(pick.dataset.pick);
  });
  document.addEventListener('keydown', onKey);
  document.body.append(back);
  requestAnimationFrame(() => back.classList.add('open'));
  (back.querySelector('.pp-card.is-current') || back.querySelector('.pp-card')).focus({ preventScroll: true });
  drawFaces(back, players);
}
