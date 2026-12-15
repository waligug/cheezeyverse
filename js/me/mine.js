import { initAuth } from '../lib/auth.js?v=2bb8ba327c';
import { loadMe } from '../lib/players.js?v=29006ffbd2';
import { loadUniverse } from '../lib/data.js?v=852d1f1cae';
import { loadContentFile, loadGameFile } from '../join/data.js?v=e98c5fcd4e';
import { indexTree } from './rules.js?v=a92b5e133b';
import { createDemo } from './demo.js?v=24563bac4b';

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
  const [me, tree] = await Promise.all([loadMe(), loadGameFile('tree')]);
  return me?.player ? { me, index: indexTree(tree), mode: 'live' } : null;
}
