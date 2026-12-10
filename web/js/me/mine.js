import { initAuth } from '../lib/auth.js';
import { rpc } from '../lib/supabase.js';
import { loadUniverse } from '../lib/data.js';
import { loadContentFile, loadGameFile } from '../join/data.js';
import { indexTree } from './rules.js';
import { createDemo } from './demo.js';

export async function loadMine() {
  const auth = await initAuth();
  if (auth.mode === 'demo') {
    if (!localStorage.getItem('cv_demo_player')) return null;
    const fresh = !localStorage.getItem('cv_demo_state');
    const [tree, cards, challenges, uni] = await Promise.all([
      loadGameFile('tree'),
      fresh ? loadContentFile('choice_cards') : null,
      fresh ? loadContentFile('challenges') : null,
      loadUniverse({ orEmpty: true }),
    ]);
    const me = await createDemo({ tree, cards, challenges, universe: uni.universe }).me();
    return { me, index: indexTree(tree), mode: 'demo' };
  }
  if (!auth.session) return null;
  const [me, tree] = await Promise.all([rpc('cv2_me'), loadGameFile('tree')]);
  return me?.player ? { me, index: indexTree(tree), mode: 'live' } : null;
}
