import { renderAvatar, randomAvatar, COLORS } from './avatar.js';
import { positionOf, clampHeight, formatHeight } from './build.js';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const NAME_OK = /^[A-Za-z][A-Za-z .'-]*$/;

function swatchColor(group, id) {
  if (group === 'skin') return COLORS.skin[id];
  if (group === 'hair_color') return COLORS.hair_color[id];
  return COLORS.gear[id];
}

function chips(group, items, kind) {
  return items.map((it) => `
    <button type="button" class="chip ${kind}" data-group="${group}" data-value="${esc(it.id)}" aria-pressed="false" title="${esc(it.label)}">
      ${kind === 'swatch' ? `<span class="dot" style="--c:${swatchColor(group, it.id)}"></span>` : '<canvas class="thumb"></canvas>'}
      <span class="chip-label">${esc(it.label)}</span>
    </button>`).join('');
}

function field(title, body, extra = '') {
  return `<div class="field ${extra}"><h3>${title}</h3>${body}</div>`;
}

export function creatorMarkup(creator) {
  const P = creator.parts;
  return `
    <div class="panel ctl-panel">
      <h2>Who is he?</h2>
      <div class="name-row">
        <label class="input"><span>First name</span><input id="first-name" maxlength="${creator.name_max}" autocomplete="off" spellcheck="false" placeholder="Chip"></label>
        <label class="input"><span>Last name</span><input id="last-name" maxlength="${creator.name_max}" autocomplete="off" spellcheck="false" placeholder="Wedgeworth"></label>
      </div>
      <div class="jersey-row">
        <span class="lbl">Jersey number</span>
        <div class="stepper">
          <button type="button" class="round" data-jersey="-1" aria-label="Lower number">-</button>
          <input id="jersey" type="number" inputmode="numeric" min="${creator.jersey.min}" max="${creator.jersey.max}" aria-label="Jersey number">
          <button type="button" class="round" data-jersey="1" aria-label="Higher number">+</button>
        </div>
      </div>
      <p class="err" id="name-err" hidden></p>
    </div>
    <div class="panel ctl-panel">
      <h2>Position and size</h2>
      <div class="seg pos-seg" role="group" aria-label="Position">
        ${creator.positions.map((p) => `<button type="button" data-group="position" data-value="${p.id}" aria-pressed="false"><b>${p.id}</b><small>${esc(p.name)}</small></button>`).join('')}
      </div>
      <div class="height-row">
        <div class="height-top"><span class="lbl">Height</span><b id="height-label" class="num"></b></div>
        <input id="height" type="range" step="1" aria-label="Height in inches">
        <div class="height-ends muted"><span id="height-min"></span><span id="height-max"></span></div>
        <p class="hint muted">Taller: more boards and blocks. Shorter: quicker, better handles.</p>
      </div>
      <div class="builds" role="group" aria-label="Build">
        ${creator.builds.map((b) => `<button type="button" class="build" data-group="build" data-value="${b.id}" aria-pressed="false"><b>${esc(b.name)}</b><small>${esc(b.blurb)}</small></button>`).join('')}
      </div>
    </div>
    <div class="panel ctl-panel">
      <h2>Look</h2>
      ${field('Skin', `<div class="chips">${chips('skin', P.skin, 'swatch')}</div>`)}
      ${field('Face', `<div class="chips thumbs">${chips('face', P.face, 'pic')}</div>`)}
      ${field('Hair', `<div class="chips thumbs">${chips('hair', P.hair, 'pic')}</div>`)}
      ${field('Hair color', `<div class="chips">${chips('hair_color', P.hair_color, 'swatch')}</div>`)}
      ${field('Facial hair', `<div class="chips thumbs">${chips('facial_hair', P.facial_hair, 'pic')}</div>`)}
    </div>
    <div class="panel ctl-panel">
      <h2>Gear</h2>
      ${field('Headwear', `<div class="chips thumbs">${chips('headwear', P.headwear, 'pic')}</div>`)}
      ${field('Jersey', `<div class="chips">${chips('jersey_color', P.jersey_color, 'swatch')}</div>`)}
      ${field('Arm sleeve', `<div class="seg small-seg">${P.sleeve.map((s) => `<button type="button" data-group="sleeve" data-value="${s.id}" aria-pressed="false">${esc(s.label)}</button>`).join('')}</div>
        <div class="chips sleeve-colors">${chips('sleeve_color', P.sleeve_color, 'swatch')}</div>`)}
      ${field('Shoes', `<div class="chips">${chips('shoes', P.shoes, 'swatch')}</div>`)}
    </div>`;
}

export function mountCreator(root, data, state, { onChange, onDone }) {
  const { creator } = data;
  const $ = (sel) => root.querySelector(sel);
  $('#creator-controls').innerHTML = creatorMarkup(creator);
  const preview = $('#preview');
  const first = $('#first-name');
  const last = $('#last-name');
  const jersey = $('#jersey');
  const height = $('#height');
  const err = $('#name-err');
  first.value = state.profile.first_name;
  last.value = state.profile.last_name;

  function syncHeightRange() {
    const pos = positionOf(creator, state.profile.position);
    height.min = pos.min;
    height.max = pos.max;
    state.profile.height_in = clampHeight(creator, pos.id, state.profile.height_in);
    height.value = state.profile.height_in;
    $('#height-min').textContent = formatHeight(pos.min);
    $('#height-max').textContent = formatHeight(pos.max);
  }

  function paint() {
    const a = state.avatar;
    a.height_in = state.profile.height_in;
    a.build = state.profile.build;
    renderAvatar(preview, a, 0, { crop: 'full', label: 'Your player' });
    jersey.value = a.number;
    $('#height-label').textContent = formatHeight(state.profile.height_in);
    root.querySelectorAll('[data-group]').forEach((btn) => {
      const g = btn.dataset.group;
      const cur = g === 'position' || g === 'build' ? state.profile[g] : a[g];
      btn.setAttribute('aria-pressed', String(cur === btn.dataset.value));
      const thumb = btn.querySelector('canvas.thumb');
      if (thumb) renderAvatar(thumb, { ...a, [g]: btn.dataset.value }, 0, { crop: 'head' });
    });
    root.querySelector('.sleeve-colors').classList.toggle('off', a.sleeve === 'none');
    const pos = positionOf(creator, state.profile.position);
    const name = `${state.profile.first_name} ${state.profile.last_name}`.trim();
    $('#tag-name').textContent = name || 'New kid';
    $('#tag-line').textContent = `#${a.number} · ${pos.id} · ${formatHeight(state.profile.height_in)} · ${creator.builds.find((b) => b.id === state.profile.build)?.name || ''}`;
    onChange();
  }

  root.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-group]');
    if (btn && root.contains(btn)) {
      const g = btn.dataset.group;
      if (g === 'position') {
        const prev = positionOf(creator, state.profile.position);
        state.profile.position = btn.dataset.value;
        const next = positionOf(creator, btn.dataset.value);
        const t = (state.profile.height_in - prev.min) / (prev.max - prev.min);
        state.profile.height_in = Math.round(next.min + t * (next.max - next.min));
        syncHeightRange();
      } else if (g === 'build') state.profile.build = btn.dataset.value;
      else state.avatar[g] = btn.dataset.value;
      return paint();
    }
    const step = e.target.closest('[data-jersey]');
    if (step) {
      state.avatar.number = (state.avatar.number + Number(step.dataset.jersey) + 100) % 100;
      paint();
    }
  });

  jersey.addEventListener('change', () => {
    const n = parseInt(jersey.value, 10);
    state.avatar.number = Number.isFinite(n) ? Math.max(0, Math.min(99, n)) : state.avatar.number;
    paint();
  });
  height.addEventListener('input', () => { state.profile.height_in = Number(height.value); paint(); });
  [first, last].forEach((input) => input.addEventListener('input', () => {
    state.profile.first_name = first.value;
    state.profile.last_name = last.value;
    err.hidden = true;
    paint();
  }));

  $('#randomize').addEventListener('click', () => {
    const r = randomAvatar(Date.now());
    const pos = creator.positions[Math.floor(Math.random() * creator.positions.length)];
    Object.assign(state.avatar, r);
    state.profile.position = pos.id;
    state.profile.build = r.build;
    state.profile.height_in = pos.min + Math.floor(Math.random() * (pos.max - pos.min + 1));
    syncHeightRange();
    paint();
    preview.classList.remove('pop');
    void preview.offsetWidth;
    preview.classList.add('pop');
  });

  $('#to-interview').addEventListener('click', () => {
    const f = first.value.trim();
    const l = last.value.trim();
    let msg = '';
    if (!f || !l) msg = 'He needs a first and last name. Colby will ask.';
    else if (!NAME_OK.test(f) || !NAME_OK.test(l)) msg = 'Letters only, please. Spaces, dashes and apostrophes are fine.';
    if (msg) {
      err.textContent = msg;
      err.hidden = false;
      (f ? last : first).focus();
      return;
    }
    state.profile.first_name = f;
    state.profile.last_name = l;
    onDone();
  });

  syncHeightRange();
  paint();
  return { paint };
}

