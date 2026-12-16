import { getConfig, getSession, handleRedirect, rpc, signIn, signOut } from './supabase.js?v=996be4daca';
import { esc } from './dom.js?v=f1078e2427';

const DISCORD = '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M20.3 4.4A19.8 19.8 0 0 0 15.4 2.9l-.6 1.3a18.3 18.3 0 0 0-5.5 0l-.6-1.3a19.7 19.7 0 0 0-4.9 1.5C.6 9-.3 13.6.1 18.1a19.9 19.9 0 0 0 6 3l1.3-2a13 13 0 0 1-1.9-.9l.4-.3c3.9 1.8 8.2 1.8 12.1 0l.4.3-1.9.9 1.3 2a19.8 19.8 0 0 0 6-3c.5-5.2-.8-9.7-3.6-13.7zM8 15.3c-1.2 0-2.2-1.1-2.2-2.4S6.8 10.5 8 10.5s2.2 1.1 2.2 2.4-1 2.4-2.2 2.4zm8 0c-1.2 0-2.2-1.1-2.2-2.4s1-2.4 2.2-2.4 2.2 1.1 2.2 2.4-1 2.4-2.2 2.4z"/></svg>';

const STYLE = `
.auth-slot { position: relative; flex: none; display: flex; align-items: center; }
.auth-slot .btn { min-height: 38px; padding: 4px 12px; font-size: .88rem; white-space: nowrap; }
.auth-slot .btn svg { width: 18px; height: 18px; position: relative; }
.auth-slot .who-pill { max-width: 46vw; overflow: hidden; text-overflow: ellipsis; }
.auth-slot img { width: 22px; height: 22px; border-radius: 50%; border: 1px solid var(--white); position: relative; }
.auth-slot .who-pill { padding: 4px 8px; }
.auth-name { margin: 2px 4px 8px; font-weight: 800; white-space: nowrap; color: var(--ink); }
.auth-menu { position: absolute; right: 0; top: calc(100% + 6px); z-index: 50; padding: 6px; border-radius: var(--r-md); background: var(--glass); border: 1px solid var(--glass-edge); box-shadow: var(--glass-shadow); }
@media (max-width: 819px) { .site-head .brand { font-size: 1.1rem; } .auth-slot .btn .long { display: none; } }
`;

let boot = null;

export function displayName(session) {
  const meta = session?.user?.user_metadata || {};
  return meta.custom_claims?.global_name || meta.global_name || meta.full_name || meta.name || meta.user_name || 'Signed in';
}

export function initAuth() {
  if (!boot) {
    boot = (async () => {
      const cfg = await getConfig();
      if (!cfg) return { mode: 'demo', session: null, error: null };
      let error = null;
      let session = null;
      try {
        session = await handleRedirect();
        if (session) await rpc('cv2_ensure_profile').catch(() => null);
      } catch (err) {
        error = err;
      }
      session = session || (await getSession());
      return { mode: 'live', session, error };
    })();
  }
  return boot;
}

export async function renderAuth(slot) {
  if (!document.getElementById('cv-auth-style')) {
    const style = document.createElement('style');
    style.id = 'cv-auth-style';
    style.textContent = STYLE;
    document.head.append(style);
  }
  slot.classList.add('auth-slot');
  const { mode, session } = await initAuth();
  if (mode === 'demo') return;
  document.documentElement.dataset.auth = session ? 'in' : 'out';
  if (!session) {
    slot.innerHTML = `<button type="button" class="btn small" data-signin>${DISCORD}<span>Sign in</span></button>`;
    slot.querySelector('[data-signin]').addEventListener('click', signIn);
    return;
  }
  const pic = session.user?.user_metadata?.avatar_url;
  const name = esc(displayName(session));
  slot.innerHTML = `<button type="button" class="btn small ghost who-pill" aria-expanded="false" title="${name}" aria-label="Account: ${name}">${pic ? `<img src="${esc(pic)}" alt="">` : DISCORD}</button>
    <div class="auth-menu" hidden><p class="auth-name">${name}</p><button type="button" class="btn small" data-signout>Sign out</button></div>`;
  rpc('cv2_my_player_ids').then((ids) => {
    if (!Array.isArray(ids) || !ids.length) return;
    document.documentElement.dataset.player = 'yes';
    if (ids.length > 1) document.documentElement.dataset.players = 'many';
  }).catch(() => null);
  const pill = slot.querySelector('.who-pill');
  const menu = slot.querySelector('.auth-menu');
  pill.addEventListener('click', () => {
    menu.hidden = !menu.hidden;
    pill.setAttribute('aria-expanded', String(!menu.hidden));
  });
  slot.querySelector('[data-signout]').addEventListener('click', async () => {
    await signOut();
    location.reload();
  });
}
