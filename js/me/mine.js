import { initAuth } from '../lib/auth.js?v=829a35a507';
import { loadMe } from '../lib/players.js?v=02201e2d97';
import { loadUniverse } from '../lib/data.js?v=4887853df1';
import { loadContentFile, loadGameFile } from '../join/data.js?v=e98c5fcd4e';
import { indexTree } from './rules.js?v=a92b5e133b';
import { createDemo } from './demo.js?v=92ebd82134';
import { timed } from './due.js?v=6b138427d7';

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
    const demo = createDemo({ tree, cards, challenges, universe: uni.universe });
    const me = await timed(() => demo.me());
    return { me, index: indexTree(tree), mode: 'demo', call: (name, args) => demo.call(name, args) };
  }
  if (!auth.session) return null;
  const [me, tree] = await Promise.all([timed(loadMe), loadGameFile('tree')]);
  return me?.player ? { me, index: indexTree(tree), mode: 'live' } : null;
}
