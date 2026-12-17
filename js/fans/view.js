import { html, raw } from '../lib/dom.js?v=f1078e2427';
import { LEVELS, pixelLevel, teamLink } from '../lib/format.js?v=017155518b';
import { KINDS, SOURCES, bestMoments, careerSources, fanCount, leaderboard, momentGame, momentText, nextMilestone, normalSplit, seasonGain, signedCount, stateOf } from './model.js?v=da44c21b66';
import { mapSvg, placeName, shadeMap } from './usmap.js?v=ef3e17a188';
import { STATES } from '../join/states.js?v=51869c5df1';

const STATE_NAMES = Object.fromEntries(STATES);
const where = (code) => STATE_NAMES[code] || placeName(code);

const KIND_NOTE = {
  home: 'Hometown folks. They never leave.',
  local: 'Team town fans. They follow the jersey.',
  national: 'Everybody else. Big games bring them in.',
};
export const SOURCE_LABEL = Object.fromEntries(SOURCES);

export const fullName = (p) => [p.first_name, p.last_name].filter(Boolean).join(' ');

export function emptyLogHtml(fans) {
  if ((Number(fans) || 0) > 0) {
    return html`<section class="panel fan-empty"><h2>No fan history yet</h2><p>Fan history starts with the next sim.</p></section>`;
  }
  return html`<section class="panel fan-empty"><h2>No fans tracked yet</h2><p>Fans come from games played, wins and big nights. Go win a game or two.</p></section>`;
}

export function heroHtml(page, teams, others) {
  const p = page.player;
  const ms = nextMilestone(p.fans);
  const season = page.log.length ? page.log[page.log.length - 1].season : null;
  const gain = season ? seasonGain(page.log, season) : 0;
  const split = normalSplit(p.fan_split, p.fans);
  return html`<section class="panel fan-hero lv-${p.level}" aria-labelledby="fan-name">
    <div class="fh-id">
      <div class="fh-avatar" id="fan-avatar" data-seed="${p.public_id}"></div>
      <div>
        <div class="fh-badges">${pixelLevel(p.level)}</div>
        <h1 id="fan-name">${fullName(p)}</h1>
        <p class="fh-team">${p.team ? teamLink(teams, p.team) : 'No team yet'} <a class="fh-card" href="player.html?id=${encodeURIComponent(p.public_id)}">Player card</a></p>
        ${others.length > 1 ? html`<nav class="fh-switch" aria-label="Your players">${others.map((o) => html`<a href="fans.html?player=${encodeURIComponent(o.public_id)}" ${o.public_id === p.public_id ? raw('aria-current="page"') : ''}>${o.first_name}</a>`)}</nav>` : ''}
      </div>
    </div>
    <div class="fh-count">
      <b class="fh-num">${fanCount(p.fans)}</b><span class="fh-unit">fans</span>
      ${season ? html`<span class="fh-gain ${gain < 0 ? 'down' : 'up'}">${signedCount(gain)} in ${season}</span>` : ''}
      ${ms ? html`<div class="fh-next"><div class="meter" role="progressbar" aria-label="Progress to ${fanCount(ms.next)} fans" aria-valuenow="${ms.pct}" aria-valuemin="0" aria-valuemax="100"><span class="meter-fill" style="--w:${ms.pct}%"></span></div>
        <small>${fanCount(ms.next - p.fans)} more to ${fanCount(ms.next)}</small></div>` : html`<small>A million fans. Nothing left to prove.</small>`}
      <ul class="fh-split" aria-label="Fan types">${KINDS.map(([k, label]) => html`<li class="k-${k}"><i></i>${label} <b>${fanCount(split[k])}</b></li>`)}</ul>
      ${page.sponsors?.length ? html`<p class="fh-sponsor">Sponsored by ${page.sponsors.map((s) => s.name).join(' and ')}</p>` : ''}
    </div>
  </section>`;
}

export function kindsHtml(page, teams) {
  const p = page.player;
  const split = normalSplit(p.fan_split, p.fans);
  const total = Math.max(1, split.home + split.local + split.national);
  const home = stateOf(p.hometown);
  const teamIds = [];
  for (const row of [...page.log].reverse()) if (row.team && !teamIds.includes(row.team)) teamIds.push(row.team);
  if (p.team && !teamIds.includes(p.team)) teamIds.unshift(p.team);
  const states = teamIds.map((t) => teams[t]?.state).filter(Boolean);
  const shade = shadeMap({ home, teams: [...new Set(states)], split });
  const caption = [
    home ? `Home: ${where(home)}` : null,
    states[0] ? `Team: ${where(states[0])}` : null,
  ].filter(Boolean).join('. ');
  return html`<section class="panel" aria-labelledby="h-kinds">
    <div class="panel-title"><h2 id="h-kinds">Fan types</h2><span class="muted">${shade.reach}% national reach</span></div>
    <div class="fk-grid">
      <ul class="fk-bars">${KINDS.map(([k, label]) => {
        const pct = Math.round((split[k] / total) * 100);
        return html`<li class="k-${k}"><div class="fk-row"><b>${label}</b><span>${fanCount(split[k])} <small>${pct}%</small></span></div>
          <div class="fk-track"><span style="width:${pct}%"></span></div><p>${KIND_NOTE[k]}</p></li>`;
      })}</ul>
      <figure class="fk-map">${raw(mapSvg(shade, { label: 'Map of where the fans are. ' + (caption || 'No home state yet.') }))}
        <figcaption><span class="um-key home">Hometown</span><span class="um-key team">Team</span><span class="um-key reach">National reach</span>
        ${shade.away.length ? html`<span class="um-away">Off the map: ${shade.away.map((a) => `${a.name} (${a.role})`).join(', ')}</span>` : ''}</figcaption>
      </figure>
    </div>
  </section>`;
}

export function careerHtml(log) {
  const parts = careerSources(log);
  const max = Math.max(1, ...parts.map((s) => Math.abs(s.value)));
  if (!parts.length) return '';
  return html`<h3 class="fc-title">Career so far</h3><ul class="fc-list">${parts.map((s) => html`
    <li><span class="fc-name"><i class="sw src-${s.key}"></i>${s.label}</span><span class="fc-track"><span class="src-${s.key} ${s.value < 0 ? 'neg' : ''}" style="width:${Math.round((Math.abs(s.value) / max) * 100)}%"></span></span><b>${signedCount(s.value)}</b></li>`)}</ul>`;
}

export function simDetail(row) {
  if (!row) return '';
  const r = row.row;
  const parts = SOURCES.filter(([k]) => r.sources?.[k]).map(([k, label]) => html`<li><i class="sw src-${k}"></i>${label} <b>${signedCount(r.sources[k])}</b></li>`);
  return html`<p class="fs-head"><b>${row.label}</b> ${LEVELS[r.level] || ''} <span class="dotsep"></span> ${fanCount(r.total)} fans after</p>
    <ul class="fs-parts">${parts.length ? parts : html`<li>A quiet sim. Nobody noticed.</li>`}</ul>
    ${(r.moments || []).length ? html`<ul class="fs-moments">${r.moments.map((m) => html`<li>${momentText(m)}</li>`)}</ul>` : ''}`;
}

export function legendHtml(keys) {
  return html`<ul class="fs-legend" aria-label="Legend">${keys.map((k) => html`<li><i class="sw src-${k}"></i>${SOURCE_LABEL[k]}</li>`)}</ul>`;
}

const made = (g, m, a, label) => (g[a] ? `${g[m] ?? 0}-${g[a]} ${label}` : '');

function statLine(g) {
  const bits = [g.min != null ? `${g.min} min` : '', `${g.pts} pts`, `${g.reb} reb`, `${g.ast} ast`,
    g.stl ? `${g.stl} stl` : '', g.blk ? `${g.blk} blk` : '', made(g, 'fgm', 'fga', 'FG'), made(g, 'tpm', 'tpa', '3P'), made(g, 'ftm', 'fta', 'FT')];
  return bits.filter(Boolean).join(' · ');
}

// A game moment opens its box score only when that box is published; otherwise it opens the line from the game log.
export function momentLines(m, gameLog, teams, { boxes, pid } = {}) {
  return html`<ul class="fm-lines">${m.moments.map((moment) => {
    const hit = momentGame(moment, m, gameLog, teams);
    const text = momentText(moment);
    const g = hit?.game;
    const pre = hit?.pre && m.kind !== 'preseason' ? 'Preseason' : '';
    const boxed = g?.g && boxes?.has(g.g);
    const logged = g?.pts != null;
    if (!boxed && !logged) {
      const why = hit?.pre ? 'Preseason. No box kept.' : pre;
      return html`<li>${text}${why ? html` <small class="fm-pre">${why}</small>` : ''}</li>`;
    }
    const scored = g.tm != null && g.op != null;
    const won = g.tm > g.op;
    const bits = [pre, g.day != null ? 'Day ' + g.day : ''].filter(Boolean).join(' · ');
    const said = [text, pre, g.day != null ? 'day ' + g.day : '', scored ? `${won ? 'won' : 'lost'} ${g.tm} to ${g.op}` : ''].filter(Boolean).join(', ');
    const score = scored ? html`<span class="${won ? 'fm-w' : 'fm-l'}">${won ? 'W' : 'L'} ${g.tm}-${g.op}</span> · ` : '';
    if (boxed) {
      return html`<li><a class="fm-game" href="leagues.html?league=${g.league}&game=${encodeURIComponent(g.g)}" aria-label="${said}. Box score">${text}
        <small aria-hidden="true">${bits}${bits ? ' · ' : ''}${score}Box ›</small></a></li>`;
    }
    const logHref = pid ? `player.html?id=${encodeURIComponent(pid)}${g.g ? '&game=' + encodeURIComponent(g.g) : ''}#gl-list` : '';
    return html`<li><details class="fm-game fm-more"><summary aria-label="${said}. Show the game line">${text}
        <small aria-hidden="true">${bits}${bits ? ' · ' : ''}${score}Line</small></summary>
      <p class="fm-line">${statLine(g)}${logHref ? html` <a href="${logHref}">Game log ›</a>` : ''}</p></details></li>`;
  })}</ul>`;
}

export function momentsHtml(log, gameLog, teams = {}, opts = {}) {
  const list = bestMoments(log, 6);
  if (!list.length) return '';
  return html`<section class="panel" aria-labelledby="h-moments"><div class="panel-title"><h2 id="h-moments">Big moments</h2><span class="muted">The biggest crowd builders</span></div>
    <ul class="fm-list">${list.map((m) => html`<li class="lv-${m.level}"><span class="fm-when">${m.when}</span>${momentLines(m, gameLog, teams, opts)}<b>${signedCount(m.gain)}</b></li>`)}</ul></section>`;
}

export function boardHtml(rows, level, current, teams) {
  const list = leaderboard(rows, level).slice(0, 25);
  const tabs = [['all', 'All'], ['prep', 'Prep'], ['college', 'College'], ['pro', 'Pro']];
  return html`<section class="panel" aria-labelledby="h-board">
    <div class="panel-title"><h2 id="h-board">Most fans</h2>
      <div class="seg" role="radiogroup" aria-label="Level">${tabs.map(([k, label]) => html`<button type="button" role="radio" data-level="${k}" aria-checked="${k === level}">${label}</button>`)}</div></div>
    ${list.length ? html`<ol class="fb-list">${list.map((r) => html`<li class="lv-${r.level} ${r.public_id === current ? 'me' : ''}">
      <span class="fb-rank">${r.rank}</span>
      <a href="fans.html?player=${encodeURIComponent(r.public_id)}" class="fb-name">${fullName(r)}</a>
      <span class="fb-team">${LEVELS[r.level] || ''}${r.team ? ' ' + (teams[r.team]?.abbrev || r.team) : ''}</span>
      <b class="fb-fans">${fanCount(r.fans)}</b>
      <span class="fb-gain ${r.last_gain < 0 ? 'down' : ''}">${r.last_gain ? signedCount(r.last_gain) : ''}</span></li>`)}</ol>`
    : html`<p class="muted">Nobody at this level has fans yet. Be the first.</p>`}
  </section>`;
}
