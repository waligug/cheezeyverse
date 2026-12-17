import { rememberPlayer } from '../lib/players.js?v=509cec4c2a';
import { getConfig, rpc, signIn } from '../lib/supabase.js?v=996be4daca';
import { initAuth } from '../lib/auth.js?v=829a35a507';

function askToSignIn() {
  return new Promise((resolve) => {
    const box = document.createElement('div');
    box.setAttribute('role', 'dialog');
    box.setAttribute('aria-modal', 'true');
    box.setAttribute('aria-labelledby', 'signin-title');
    box.style.cssText = 'position:fixed;inset:0;z-index:80;display:grid;place-items:center;padding:16px;background:rgba(18,50,74,.35)';
    box.innerHTML = `<div class="panel" style="max-width:360px;margin:0;text-align:center">
      <h2 id="signin-title">One more step</h2>
      <p>Sign in with Discord so he's yours. Your player stays right here while you do.</p>
      <div style="display:grid;gap:8px">
        <button type="button" class="btn cheddar" data-go>Sign in with Discord</button>
        <button type="button" class="btn small ghost" data-no>Not now</button>
      </div></div>`;
    document.body.append(box);
    box.querySelector('[data-go]').focus();
    box.querySelector('[data-go]').addEventListener('click', () => { resolve(true); signIn(); });
    box.querySelector('[data-no]').addEventListener('click', () => { box.remove(); resolve(false); });
  });
}

const RESUME = 'cv_join_resume';

export async function saveMode() {
  const cfg = await getConfig();
  if (!cfg) return 'demo';
  const { session } = await initAuth();
  return session ? 'ready' : 'signin';
}

export function startSignIn() {
  try { sessionStorage.setItem(RESUME, '1'); } catch { /* storage blocked */ }
  return signIn();
}

export function takeResume() {
  try {
    const on = sessionStorage.getItem(RESUME) === '1';
    sessionStorage.removeItem(RESUME);
    return on;
  } catch { return false; }
}

export async function submitPlayer(draft) {
  const cfg = await getConfig();
  if (!cfg) {
    localStorage.setItem('cv_demo_player', JSON.stringify({ ...draft, saved_at: new Date().toISOString() }));
    localStorage.removeItem('cv_demo_state');
    return { mode: 'demo' };
  }
  const { session } = await initAuth();
  if (!session) {
    const going = await askToSignIn();
    if (going) await new Promise(() => {});
    throw new Error('Sign in with Discord first');
  }
  await rpc('cv2_ensure_profile');
  const data = await rpc('cv2_create_player', { payload: draft });
  if (data?.id) rememberPlayer(data.id);
  return { mode: 'remote', data };
}
