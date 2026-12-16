import { html } from '../lib/dom.js?v=f1078e2427';
import { kitFor, mountAvatar } from '../lib/avatar-slot.js?v=ab74a8b180';
import { teamCell } from '../lib/format.js?v=017155518b';

// Friends in one game, one compact row each. The box page and the Stats schedule both draw it.
export function friendsInGame(game) {
  return ['away', 'home'].flatMap((side) => (game.box?.[side] || []).filter((r) => r.friend).map((r) => ({ ...r, side })));
}

export function friendRows(game, crew, teams) {
  const homeWon = game.home_score > game.away_score;
  const won = (side) => (side === 'home') === homeWon;
  return html`<div class="player-grid plr-list">${crew.map((r) => {
    const other = r.side === 'home' ? 'away' : 'home';
    const res = (won(r.side) ? 'W ' : 'L ') + game[r.side + '_score'] + '-' + game[other + '_score'];
    return html`<a class="plr is-friend" href="player.html?id=${encodeURIComponent(r.player_id)}" style="${teams[game[r.side]]?.color ? '--team:' + teams[game[r.side]].color : ''}">
      <span class="plr-av" data-box-av="${r.player_id}" data-initial="${r.name.split(/\s+/).map((w) => w[0]).slice(0, 2).join('')}"></span>
      <span class="plr-main"><span class="plr-top"><b class="plr-name">${r.name}</b></span>
        <span class="plr-game"><i class="plr-res ${won(r.side) ? 'w' : 'l'}">${res}</i><span class="plr-rest">${r.side === 'home' ? 'vs' : 'at'} ${teams[game[other]]?.abbrev || game[other]} · ${r.min} min</span></span>
        <span class="plr-line"><b class="num">${r.pts}</b> PTS <b class="num">${r.reb}</b> REB <b class="num">${r.ast}</b> AST</span></span></a>`;
  })}</div>`;
}

export function scoreCard(game, teams) {
  const homeWon = game.home_score > game.away_score;
  return html`<div class="score-card">
    <div><div class="team">${teamCell(teams, game.away)}</div><div class="pts ${homeWon ? '' : 'winner'}">${game.away_score}</div></div>
    <div class="muted">at</div>
    <div><div class="team">${teamCell(teams, game.home)}</div><div class="pts ${homeWon ? 'winner' : ''}">${game.home_score}</div></div>
  </div>`;
}

export function paintFaces(root, people, teams) {
  root.querySelectorAll('[data-box-av]').forEach((slot) => {
    const p = people.get(slot.dataset.boxAv);
    if (p) mountAvatar(slot, p.avatar, { size: 56, name: p.name, seed: p.id, extra: kitFor(p, teams) });
  });
}
