import { getJson } from '../lib/data.js?v=4887853df1';
import { getConfig, getSession, rpc } from '../lib/supabase.js?v=996be4daca';
import { dbRefusal, timed } from '../me/due.js?v=6b138427d7';

const demo = { pages: new Map() };

export async function live() {
  return Boolean(await getConfig());
}

async function signedIn() {
  try { return Boolean((await getSession())?.access_token); } catch { return false; }
}

export async function loadPage(publicId) {
  if (await live()) return timed(() => rpc('cv2_fans_page', { public_id: publicId }));
  if (!demo.pages.has(publicId)) {
    demo.pages.set(publicId, getJson('fans/' + encodeURIComponent(publicId) + '.json').then((d) => structuredClone(d)).catch(() => null));
  }
  return demo.pages.get(publicId);
}

export async function loadBoard(level = 'all') {
  if (await live()) return rpc('cv2_fan_leaderboard', level === 'all' ? {} : { lvl: level });
  const data = await getJson('fans/leaderboard.json').catch(() => ({ players: [] }));
  return data.players || [];
}

export async function loadMine() {
  if (!(await live()) || !(await signedIn())) return [];
  const list = await rpc('cv2_my_players').catch(() => []);
  return Array.isArray(list) ? list : [];
}

// The demo refuses what the database refuses: no sim set, a sim running, or past the start time.
async function demoPage(publicId) {
  const p = await demo.pages.get(publicId);
  const why = dbRefusal({ next_sim: p?.next_sim ?? (p?.next_seq != null ? { seq: p.next_seq, status: 'scheduled' } : null), sim_running: p?.sim_running });
  if (why) throw new Error(why);
  return p;
}

export async function pickDeal(page, offerId) {
  if (await live()) return rpc('cv2_pick_deal', { offer_id: offerId, for_player: page.id });
  const p = await demoPage(page.player.public_id);
  const offer = p.offers.find((o) => o.id === offerId);
  if (!offer) throw new Error('That offer is gone.');
  offer.status = 'active';
  p.sponsors = [...(p.sponsors || []), { brand_id: offer.brand_id, name: offer.name, tier: offer.tier }];
  p.deals.unshift(offer);
  p.offers = p.offers.filter((o) => o.id !== offerId && (p.deals.filter((d) => d.status === 'active').length < p.slots));
  return { ok: true, deal_id: offerId };
}

export async function dropDeal(page, dealId) {
  if (await live()) return rpc('cv2_drop_deal', { deal_id: dealId, for_player: page.id });
  const p = await demoPage(page.player.public_id);
  const deal = p.deals.find((d) => d.id === dealId);
  if (!deal || deal.status !== 'active') throw new Error('That deal is not active.');
  deal.status = 'dropped';
  p.sponsors = (p.sponsors || []).filter((s) => s.brand_id !== deal.brand_id);
  deal.drop_fans = p.drop_cost || 0;
  const cost = p.drop_cost || 0;
  p.player.fans = Math.max(0, p.player.fans - cost);
  let left = cost;
  for (const k of ['national', 'local', 'home']) {
    const take = Math.min(left, p.player.fan_split[k] || 0);
    p.player.fan_split[k] -= take;
    left -= take;
  }
  return { ok: true, fans_lost: cost };
}
