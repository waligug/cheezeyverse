const KEY = 'cv_session';
let configPromise;
let refreshing = null;

export function getConfig() {
  if (!configPromise) {
    configPromise = (window.CV_CONFIG ? Promise.resolve() : import('../../config.js?v=8a7ed76819').catch(() => null)).then(() => {
      const c = window.CV_CONFIG || {};
      const url = (c.supabaseUrl || '').trim().replace(/\/$/, '');
      const anonKey = (c.supabaseAnonKey || '').trim();
      return url && anonKey ? { url, anonKey } : null;
    });
  }
  return configPromise;
}

function readStored() {
  try {
    return JSON.parse(localStorage.getItem(KEY)) || null;
  } catch {
    return null;
  }
}

function store(session) {
  try {
    if (session) localStorage.setItem(KEY, JSON.stringify(session));
    else localStorage.removeItem(KEY);
  } catch { /* storage blocked */ }
  window.dispatchEvent(new CustomEvent('cv-auth', { detail: session }));
}

function withExpiry(data) {
  const expiresAt = data.expires_at ? Number(data.expires_at) : Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600);
  return { access_token: data.access_token, refresh_token: data.refresh_token, expires_at: expiresAt, user: data.user || null };
}

async function readError(res) {
  const text = await res.text();
  try {
    const body = JSON.parse(text);
    return body.message || body.error_description || body.msg || body.hint || body.error || text;
  } catch {
    return text || 'The server said ' + res.status;
  }
}

async function authFetch(cfg, path, { method = 'GET', body, token } = {}) {
  const res = await fetch(cfg.url + path, {
    method,
    headers: { apikey: cfg.anonKey, Authorization: 'Bearer ' + (token || cfg.anonKey), 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await readError(res));
  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

export async function signIn() {
  const cfg = await getConfig();
  if (!cfg) return;
  const back = location.href.split('#')[0];
  location.href = cfg.url + '/auth/v1/authorize?provider=discord&redirect_to=' + encodeURIComponent(back);
}

export async function handleRedirect() {
  const cfg = await getConfig();
  if (!cfg || !location.hash) return null;
  const params = new URLSearchParams(location.hash.slice(1));
  const clean = () => history.replaceState(null, '', location.pathname + location.search);
  if (params.get('error')) {
    clean();
    throw new Error(params.get('error_description') || 'Discord sign-in did not work.');
  }
  if (!params.get('access_token')) return null;
  clean();
  const session = withExpiry(Object.fromEntries(params));
  session.user = await authFetch(cfg, '/auth/v1/user', { token: session.access_token }).catch(() => null);
  store(session);
  return session;
}

async function refresh(cfg, session) {
  if (!refreshing) {
    refreshing = authFetch(cfg, '/auth/v1/token?grant_type=refresh_token', { method: 'POST', body: { refresh_token: session.refresh_token } })
      .then((data) => {
        const next = withExpiry(data);
        next.user = data.user || session.user;
        store(next);
        return next;
      })
      .catch(() => {
        store(null);
        return null;
      })
      .finally(() => { refreshing = null; });
  }
  return refreshing;
}

export async function getSession() {
  const cfg = await getConfig();
  if (!cfg) return null;
  const session = readStored();
  if (!session?.access_token) return null;
  if (session.expires_at && session.expires_at - 60 < Date.now() / 1000) return refresh(cfg, session);
  return session;
}

export async function signOut() {
  const cfg = await getConfig();
  const session = readStored();
  store(null);
  if (cfg && session?.access_token) {
    await authFetch(cfg, '/auth/v1/logout', { method: 'POST', token: session.access_token }).catch(() => null);
  }
}

export async function rpc(name, args = {}) {
  const cfg = await getConfig();
  if (!cfg) throw new Error('The site is not connected yet.');
  const session = await getSession();
  return authFetch(cfg, '/rest/v1/rpc/' + name, { method: 'POST', body: args, token: session?.access_token });
}

export async function select(table, query = '') {
  const cfg = await getConfig();
  if (!cfg) throw new Error('The site is not connected yet.');
  const session = await getSession();
  return authFetch(cfg, '/rest/v1/' + table + (query ? '?' + query : ''), { token: session?.access_token });
}
