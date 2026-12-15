import { rememberPlayer } from '../lib/players.js?v=29006ffbd2';
import { getConfig, rpc, signIn } from '../lib/supabase.js?v=ecf5a7fe9a';
import { initAuth } from '../lib/auth.js?v=2bb8ba327c';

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
