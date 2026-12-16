import { initAuth } from '../lib/auth.js';
import { loadMe } from '../lib/players.js';
import { loadUniverse } from '../lib/data.js';
import { loadContentFile, loadGameFile } from '../join/data.js';
import { indexTree } from './rules.js';
import { createDemo } from './demo.js';
import { timed } from './due.js';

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
