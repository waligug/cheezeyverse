import { html, mount, raw } from './dom.js';

const ICONS = {
  home: '<path d="M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
  leagues: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3v18M5.5 5.5c4 3 9 3 13 0M5.5 18.5c4-3 9-3 13 0"/>',
  players: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c0-4 3-6 6.5-6s6.500 2 6.500 6"/><path d="M16 4.500a3.500 3.500 0 0 1 0 7M18 14.500c2 .8 3.500 2.600 3.500 5.500"/>',
  records: '<path d="M7 4h10v5a5 5 0 0 1-10 0zM7 6H3.500c0 3 1.500 4.500 3.500 4.500M17 6h3.500c0 3-1.500 4.500-3.500 4.500M12 14v4M8 21h8"/>',
  draft: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h5"/>',
  join: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  me: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.500 3.500-7 8-7s8 2.500 8 7"/>',
};

const LINKS = [
  ['index.html', 'Home', 'home'],
  ['leagues.html', 'Leagues', 'leagues'],
  ['players.html', 'Players', 'players'],
  ['records.html', 'Records', 'records'],
  ['draft.html', 'Draft', 'draft'],
  ['join.html', 'Join', 'join'],
  ['me.html', 'My Player', 'me', 'Me'],
];

export function initShell(active) {
  const links = LINKS.map(([href, label, icon, short]) => html`
    <a href="${href}" ${href === active ? raw('aria-current="page"') : ''}>
      <svg viewBox="0 0 24 24" aria-hidden="true">${raw(ICONS[icon])}</svg>${short ? html`<span class="long">${label}</span><span class="short">${short}</span>` : html`<span>${label}</span>`}
    </a>`);
  const header = document.createElement('header');
  header.className = 'site-head';
  mount(header, html`
    <a class="brand" href="index.html"><img src="img/logo.svg" alt="" width="36" height="36">Cheezeyverse</a>
    <nav class="nav" aria-label="Main">${links}</nav>
    <div class="auth-slot" id="auth-slot"></div>`);
  document.body.prepend(header);
  import('./auth.js').then((m) => m.renderAuth(header.querySelector('#auth-slot'))).catch(() => {});
  const foot = document.createElement('footer');
  foot.className = 'site-foot';
  foot.textContent = 'Cheezeyverse. Made for friends. Every player is made up.';
  document.body.append(foot);
}
