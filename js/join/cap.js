import { esc } from '../lib/dom.js?v=fe694eb2db';
import { initAuth } from '../lib/auth.js?v=2bb8ba327c';
import { loadMyPlayers } from '../lib/players.js?v=29006ffbd2';

const STYLE = `
.join-cap { margin: 0 0 14px; padding: 12px 14px; border-radius: var(--r-md, 10px); border: 1px solid var(--pane-edge); background: var(--pane); box-shadow: var(--pane-shadow); color: var(--ink); }
.join-cap.full { border-color: var(--cheddar); background: linear-gradient(180deg, #fff, var(--cheddar-1)); }
.join-cap b { color: var(--head); }
.join-cap a { font-weight: 800; }
`;

function note(root, cls, inner) {
  if (!document.getElementById('cv-cap-style')) {
    const style = document.createElement('style');
    style.id = 'cv-cap-style';
    style.textContent = STYLE;
    document.head.append(style);
  }
  const box = document.createElement('p');
  box.className = 'join-cap ' + cls;
  box.setAttribute('role', 'status');
  box.innerHTML = inner;
  root.querySelector('.join-top')?.after(box);
}

export async function showPlayerCap(root) {
  const { mode, session } = await initAuth();
  if (mode !== 'live' || !session) return;
  const { players, cap } = await loadMyPlayers();
  if (!players.length) return;
  const names = players.map((p) => esc(p.first_name + ' ' + p.last_name)).join(' and ');
  if (players.length >= cap) {
    note(root, 'full', `<b>You already have ${players.length === 1 ? 'a player' : players.length + ' players'}.</b> That's the max for now. <a href="me.html">Go see ${names}</a>.`);
    return;
  }
  note(root, 'more', `<b>This one is player number ${players.length + 1}.</b> ${names} keeps playing too. You switch between them on My Player.`);
}
