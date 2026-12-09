function sessionToken() {
  const raw = localStorage.getItem('cv_session');
  if (!raw) return null;
  try {
    const s = JSON.parse(raw);
    return s.access_token || s.session?.access_token || s.currentSession?.access_token || null;
  } catch {
    return raw;
  }
}

async function readError(res) {
  const text = await res.text();
  try {
    const body = JSON.parse(text);
    return body.message || body.hint || body.error || text;
  } catch {
    return text || `Server said ${res.status}`;
  }
}

export async function submitPlayer(payload) {
  const cfg = window.CV_SUPABASE;
  if (cfg?.url && cfg?.anonKey) {
    const res = await fetch(`${cfg.url.replace(/\/$/, '')}/rest/v1/rpc/cv_create_player`, {
      method: 'POST',
      headers: {
        apikey: cfg.anonKey,
        Authorization: `Bearer ${sessionToken() || cfg.anonKey}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ payload }),
    });
    if (!res.ok) throw new Error(await readError(res));
    const data = await res.json().catch(() => null);
    return { mode: 'remote', data };
  }
  localStorage.setItem('cv_demo_player', JSON.stringify({ ...payload, saved_at: new Date().toISOString() }));
  return { mode: 'demo' };
}
