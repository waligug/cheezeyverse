import { renderAvatar } from './avatar.js?v=7c815eeba1';
import { renderIcon } from './icons.js?v=f2ce1b4fe2';
import { START_SLIDER_RANGE, formatHeight, positionOf } from './build.js?v=301f44015d';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

function ratingRows(creator, ratings) {
  const groups = [...new Set(creator.ratings.map((r) => r.group))];
  return groups.map((g) => `
    <div class="rgroup">
      <h4>${esc(g)}</h4>
      ${creator.ratings.filter((r) => r.group === g).map((r) => {
        const v = ratings[r.id];
        const pct = Math.round(((v - 15) / 50) * 100);
        const tier = v >= 50 ? 'hi gold' : v >= 44 ? 'mid silver' : v >= 38 ? 'mid bronze' : 'lo';
        return `<div class="rrow"><span>${esc(r.label)}</span><span class="bar ${tier}"><i style="width:${pct}%"></i></span><b class="num">${v}</b></div>`;
      }).join('')}
    </div>`).join('');
}

function sliderRows(creator, sliders) {
  return creator.sliders.map((s) => {
    const v = Math.max(-START_SLIDER_RANGE, Math.min(START_SLIDER_RANGE, sliders[s.id] || 0));
    const pips = [-START_SLIDER_RANGE, 0, START_SLIDER_RANGE].map((n) => `<i class="${n === v ? 'on' : ''} ${n === 0 ? 'mid' : ''}"></i>`).join('');
    return `<div class="srow">
      <span class="sname">${esc(s.label)}</span>
      <span class="pips" role="img" aria-label="${esc(s.label)}: ${v > 0 ? '+' : ''}${v} of ${START_SLIDER_RANGE}">${pips}</span>
      <span class="sends muted"><small>${esc(s.low)}</small><small>${esc(s.high)}</small></span>
    </div>`;
  }).join('');
}

const SAVE = { demo: 'Save him (demo)', signin: 'Save with Discord', ready: 'Sign him up' };

export function renderReveal(qa, data, state, built, { onSubmit, onRedo, onEdit, onSignIn, mode: modeP, resume }) {
  const { creator } = data;
  const pos = positionOf(creator, state.profile.position);
  const build = creator.builds.find((b) => b.id === state.profile.build);
  qa.innerHTML = `
    <article class="clipboard" aria-labelledby="arch-name">
      <div class="clip" aria-hidden="true"></div>
      <div class="win-head"><span>Scouting report</span><span>by Colby, head scout</span></div>
      <div class="paper">
        <header class="report-head">
          <span class="stamp">Scouting report</span>
          <span class="muted by">by Colby, head scout</span>
        </header>
        <div class="who">
          <canvas id="reveal-bust"></canvas>
          <div>
            <h2 class="who-name">${esc(state.profile.first_name)} ${esc(state.profile.last_name)}</h2>
            <p class="muted">#${state.avatar.number} · ${pos.name} · ${esc(build?.name || '')}</p>
            <p class="muted">${formatHeight(built.size.height_in)} now, growing toward ${formatHeight(built.size.dream_in)} · ${built.size.weight} lb</p>
          </div>
        </div>
        <div class="arch">
          <span class="seal" aria-hidden="true">Colby<br>approved</span>
          <span class="orb big"><canvas id="arch-icon"></canvas></span>
          <p class="arch-kicker">He's a</p>
          <h3 id="arch-name" class="arch-name" aria-label="${esc(built.title)}">${esc(built.archetype.name)}</h3>
          ${built.secondary ? `<p class="arch-side"><span>with a side of</span> ${esc(built.secondary.name)}</p>` : ''}
          <p class="arch-blurb">${esc(built.archetype.blurb)}${built.secondary ? ` ${esc(built.secondary.blurb)}` : ''}</p>
        </div>
        <p class="note"><b>Colby's note:</b> ${esc(built.note)}</p>
        <div class="actions">
          <button type="button" class="btn cheddar big sign" disabled>Save him</button>
          <div class="actions-row">
            <button type="button" class="btn small ghost redo">Redo interview</button>
            <button type="button" class="btn small ghost edit">Change my look</button>
          </div>
          <p class="save-note" role="status" hidden></p>
        </div>
        <h3 class="sub">Starting ratings</h3>
        <p class="tier-key"><span><i class="g"></i>50+ gold</span><span><i class="s"></i>44+ silver</span><span><i class="b"></i>38+ bronze</span></p>
        <div class="ratings">${ratingRows(creator, built.ratings)}</div>
        <h3 class="sub">How he plays</h3>
        <div class="sliders">${sliderRows(creator, built.sliders)}</div>
        <p class="fine muted">Ratings grow with games, training and your choices. Nobody starts great. That's the fun.</p>
      </div>
    </article>`;
  renderAvatar(qa.querySelector('#reveal-bust'), state.avatar, 0, { crop: 'bust' });
  renderIcon(qa.querySelector('#arch-icon'), built.archetype.icon);
  const card = qa.querySelector('.clipboard');
  setTimeout(() => card.classList.add('flipped'), matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 450);
  const note = qa.querySelector('.save-note');
  const sign = qa.querySelector('.sign');
  let mode = 'ready';
  Promise.resolve(modeP).catch(() => 'ready').then((m) => {
    mode = m || 'ready';
    sign.textContent = SAVE[mode];
    sign.disabled = false;
    if (mode === 'signin') {
      note.className = 'save-note';
      note.textContent = 'Discord keeps him yours. He waits right here while you sign in, then saves.';
      note.hidden = false;
    }
    if (resume && mode === 'ready') sign.click();
  });

  sign.addEventListener('click', async () => {
    sign.disabled = true;
    note.hidden = true;
    if (mode === 'signin') {
      sign.textContent = 'Opening Discord...';
      note.className = 'save-note';
      note.textContent = 'Off to Discord. He saves the moment you come back.';
      note.hidden = false;
      return onSignIn();
    }
    sign.textContent = 'Saving...';
    try {
      const res = await onSubmit();
      note.className = 'save-note good';
      note.textContent = res.mode === 'demo'
        ? 'Saved locally (demo). Only this browser knows about him for now. Taking you to your page...'
        : 'Signed! Taking you to your page...';
      note.hidden = false;
      sign.textContent = 'Signed';
      setTimeout(() => { location.href = 'me.html'; }, res.mode === 'demo' ? 2200 : 900);
    } catch (err) {
      note.className = 'save-note bad';
      note.textContent = `That didn't go through: ${err.message || err}. Try again in a sec.`;
      note.hidden = false;
      sign.disabled = false;
      sign.textContent = SAVE[mode];
    }
  });
  qa.querySelector('.redo').addEventListener('click', onRedo);
  qa.querySelector('.edit').addEventListener('click', onEdit);
}
