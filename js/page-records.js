import { getJson, loadUniverse, param, setParams } from './lib/data.js?v=852d1f1cae';
import { html, mount, runPage, whenNear } from './lib/dom.js?v=fe694eb2db';
import { initShell } from './lib/shell.js?v=09d1ba01fd';
import { renderTabs } from './lib/tabs.js?v=4242da7da3';
import { honor, levelBadge, oneDecimal, teamHref } from './lib/format.js?v=33de6c4aba';
import { mountSprite } from './lib/avatar-slot.js?v=8857675254';

const app = document.getElementById('app');
initShell('records.html');

let avatars = {};
let teams = {};

function nameCell(r) {
  if (!r.player_id) return html`<span class="lb-name plain">${r.name}</span>`;
  return html`<a class="lb-name" href="player.html?id=${encodeURIComponent(r.player_id)}">${r.name}<span class="go" aria-hidden="true">&rsaquo;</span></a>`;
}

function paintAvatars(root) {
  root.querySelectorAll('[data-av]').forEach((node) => {
    whenNear(node, () => { if (node.isConnected) mountSprite(node, avatars[node.dataset.av] || null, { size: 64, crop: node.dataset.crop || 'bust', seed: node.dataset.seed || node.dataset.av, name: node.dataset.name || '' }); });
  });
}

function allTime(view, records) {
  mount(view, html`<div class="lb-grid">${records.all_time.map((cat, ci) => {
    const top = cat.rows[0]?.value || 1;
    return html`<section class="panel lb" style="--i:${ci}" aria-labelledby="lb-${cat.key}">
      <div class="panel-title"><h2 id="lb-${cat.key}">${cat.label}</h2>${cat.rows.length ? html`<span class="muted">Top ${cat.rows.length}</span>` : ''}</div>
      ${cat.rows.length ? '' : html`<p class="muted">Nobody on the board yet. First full season fills this in.</p>`}
      <ol class="lb-list">${cat.rows.map((r, i) => html`<li class="${i < 3 ? 'medal m' + (i + 1) : ''}">
        <span class="lb-rank">${i + 1}</span>
        ${i < 3 ? html`<span class="lb-av" data-av="${r.player_id || ''}" data-seed="${r.name}" data-name="${r.name}"></span>` : ''}
        <span class="lb-who">${nameCell(r)}<span class="lb-span">${r.span}</span></span>
        <b class="lb-val">${r.value.toLocaleString()}</b>
        <span class="lb-bar" style="--w:${((r.value / top) * 100).toFixed(1)}%" aria-hidden="true"></span>
      </li>`)}</ol>${cat.rows.length > 5 ? html`<button type="button" class="lb-more" aria-expanded="false">Show top ${cat.rows.length}</button>` : ''}</section>`;
  })}</div>`);
  paintAvatars(view);
  view.onclick = (e) => {
    const btn = e.target.closest('.lb-more');
    if (!btn) return;
    const open = btn.closest('.lb').classList.toggle('all');
    btn.setAttribute('aria-expanded', open);
    btn.textContent = open ? 'Show top 5' : 'Show top ' + btn.closest('.lb').querySelectorAll('li').length;
  };
}

function seasonRecords(view, records) {
  mount(view, html`<div class="rec-grid">${records.season_records.map((r, i) => html`
    <article class="rec lv-${r.league}" style="--i:${i}">
      <span class="rec-label">${r.label}</span>
      <b class="rec-val">${typeof r.value === 'number' && !Number.isInteger(r.value) ? oneDecimal(r.value) : r.value}</b>
      <span class="rec-who">${nameCell(r)}</span>
      <span class="rec-meta"><span class="num">${r.season}</span> ${levelBadge(r.league)}</span>
    </article>`)}</div>`);
}

function teamDots(list) {
  return (list || []).map((id) => {
    const t = teams[id];
    return t ? html`<a class="pl-team" href="${teamHref(id, t.league)}" style="--c:${t.color}" title="${t.city} ${t.nickname}">${t.abbrev}</a>`
      : html`<span class="pl-team" style="--c:var(--ink-3)">${id}</span>`;
  });
}

function plaque(m, i) {
  const c = m.career || {};
  const line = [['PTS', c.pts], ['REB', c.reb], ['AST', c.ast]].filter(([, v]) => v != null);
  const teamNames = (m.teams || []).map((id) => (teams[id] ? html`<a class="tlink" href="${teamHref(id, teams[id].league)}" tabindex="-1">${teams[id].city} ${teams[id].nickname}</a>` : id));
  return html`<article class="plaque" style="--i:${i}">
    <div class="plaque-inner">
      <div class="face front">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <div class="pl-stage"><span class="pl-av" data-av="${m.player_id || 'hof:' + m.name}" data-seed="${m.name}" data-name="${m.name}"></span></div>
        <h3>${m.name}</h3>
        <p class="pl-meta">${[m.pos, m.years].filter(Boolean).join(' · ')}</p>
        ${m.teams?.length ? html`<div class="pl-teams">${teamDots(m.teams)}</div>` : ''}
        ${line.length ? html`<dl class="pl-line">${line.map(([k, v]) => html`<div><dt>${k}</dt><dd>${oneDecimal(v)}</dd></div>`)}</dl>` : ''}
        ${m.honors?.length ? html`<ul class="pl-honors">${m.honors.slice(0, 3).map((h) => html`<li>${honor(h)}</li>`)}</ul>` : ''}
        <button type="button" class="flip" aria-expanded="false">Read the story</button>
      </div>
      <div class="face back" aria-hidden="true">
        <span class="pl-class">CLASS OF ${m.class}</span>
        <p class="pl-quote">${m.blurb}</p>
        ${c.gp ? html`<p class="pl-sum">${m.name} played ${c.gp} games${m.years ? ' from ' + m.years.replace('-', ' to ') : ''}${c.pts != null ? html`, averaging ${oneDecimal(c.pts)} points, ${oneDecimal(c.reb)} rebounds and ${oneDecimal(c.ast)} assists` : ''}.</p>` : ''}
        ${teamNames.length ? html`<ol class="pl-path">${teamNames.map((n, k) => html`<li class="lv-${['prep', 'college', 'pro'][k] || 'pro'}">${n}</li>`)}</ol>` : ''}
        <div class="pl-actions">
          ${m.player_id ? html`<a class="btn small" href="player.html?id=${encodeURIComponent(m.player_id)}" tabindex="-1">Player page</a>` : ''}
          <button type="button" class="flip back-btn" tabindex="-1">Back</button>
        </div>
      </div>
    </div>
  </article>`;
}

function hallOfFame(view, records) {
  const list = [...records.hall_of_fame].sort((a, b) => b.class - a.class);
  if (!list.length) {
    mount(view, html`<div class="panel empty">No one has been inducted yet. The first class is coming.</div>`);
    return;
  }
  mount(view, html`<div class="hof-head"><p><b>${list.length}</b> legends enshrined. Tap a plaque to read their story, then tap anywhere to flip it back.</p></div>
    <div class="hof-grid">${list.map(plaque)}</div>`);
  for (const m of list) if (m.avatar) avatars[m.player_id || 'hof:' + m.name] ||= m.avatar;
  paintAvatars(view);
  view.onclick = (e) => {
    const card = e.target.closest('.plaque');
    if (!card || e.target.closest('a')) return;
    const wasOpen = card.classList.contains('flipped');
    closePlaques(card);
    setFlip(card, !wasOpen);
  };
}

function setFlip(card, open, focus = true) {
  card.classList.toggle('flipped', open);
  card.querySelector('.front .flip').setAttribute('aria-expanded', open);
  card.querySelector('.back').setAttribute('aria-hidden', !open);
  card.querySelector('.front').toggleAttribute('inert', open);
  card.querySelectorAll('.back a, .back button').forEach((el) => { el.tabIndex = open ? 0 : -1; });
  if (focus) (open ? card.querySelector('.back-btn') : card.querySelector('.front .flip')).focus({ preventScroll: true });
}

function closePlaques(except, focus = false) {
  document.querySelectorAll('.plaque.flipped').forEach((card) => { if (card !== except) setFlip(card, false, focus); });
}

document.addEventListener('pointerdown', (e) => {
  if (!e.target.closest('.plaque') && !e.target.closest('.tabs, [role="tablist"]')) closePlaques();
});
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') closePlaques(null, true);
});

runPage(app, async () => {
  const [records, universe, index] = await Promise.all([getJson('records.json'), loadUniverse(), getJson('players/index.json').catch(() => ({ players: [] }))]);
  teams = universe.teams;
  avatars = Object.fromEntries((index.players || []).filter((p) => p.avatar).map((p) => [p.id, p.avatar]));
  mount(app, html`<div class="page-head"><h1>Records</h1><p>The best marks across all three leagues. Tap a name to open their card.</p></div>
    <div id="tabs"></div><div id="view" role="tabpanel"></div>`);
  const view = document.getElementById('view');
  const views = { alltime: allTime, season: seasonRecords, hof: hallOfFame };
  const start = views[param('tab')] ? param('tab') : 'alltime';
  renderTabs(document.getElementById('tabs'), [
    { id: 'alltime', label: 'Leaders' }, { id: 'season', label: 'Season bests' }, { id: 'hof', label: 'Hall of Fame' },
  ], start, (id) => {
    setParams({ tab: id === 'alltime' ? '' : id });
    view.onclick = null;
    views[id](view, records);
  }, { label: 'Records', panelId: 'view' });
}, { empty: 'Nobody has set any records yet, which means the first one could be yours.' });
