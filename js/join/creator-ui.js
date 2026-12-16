import { renderAvatar, randomAvatar, COLORS, POSE_FRAMES } from './avatar.js?v=7c815eeba1';
import { positionOf, formatHeight, sizeOf, weightRange } from './build.js?v=301f44015d';
import { STATES } from './states.js?v=51869c5df1';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const NAME_OK = /^[A-Za-z][A-Za-z .'-]*$/;
const PALETTE = { skin: COLORS.skin, hair_color: COLORS.hair_color, eye_color: COLORS.eye_color, gear_color: COLORS.gear };
const PROFILE_KEYS = new Set(['position', 'build']);
const BARE = {
  hair: { headwear: 'none' }, hair_color: { headwear: 'none' }, eyes: { eyewear: 'none' }, brows: { eyewear: 'none' },
  eye_color: { eyewear: 'none' }, earrings: { headwear: 'none' }, face_shape: { eyewear: 'none' },
};
const reduceMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

function options(creator, f) {
  const extra = f.extra ? creator.parts[f.extra] || [] : [];
  return [...extra, ...(creator.parts[f.list] || [])];
}

function chip(f, it) {
  const attrs = `data-group="${f.key}" data-value="${esc(it.id)}" aria-pressed="false" title="${esc(it.label)}"`;
  if (f.kind === 'swatch') {
    const col = PALETTE[f.list]?.[it.id] || '#ffffff';
    const match = it.id === 'match' ? ' match' : '';
    return `<button type="button" class="chip swatch${match}" ${attrs}><span class="dot" style="--c:${col}"></span><span class="chip-label">${esc(it.label)}</span></button>`;
  }
  if (f.kind === 'thumb') {
    return `<button type="button" class="chip pic" ${attrs} data-crop="${f.crop || 'head'}"><canvas class="thumb"></canvas><span class="chip-label">${esc(it.label)}</span></button>`;
  }
  return `<button type="button" class="pill" ${attrs}>${esc(it.label)}</button>`;
}

function fieldHtml(creator, f) {
  const wrap = f.kind === 'swatch' ? 'chips' : f.kind === 'thumb' ? 'chips thumbs' : f.kind === 'seg' ? 'seg small-seg' : 'pills';
  const off = f.off ? ` data-off="${esc(JSON.stringify(f.off))}"` : '';
  const needs = f.off ? Object.keys(f.off)[0] : '';
  const what = needs ? creator.tabs.flatMap((t) => t.fields).find((x) => x.key === needs)?.label || needs : '';
  const gate = needs ? `<p class="gate">Pick ${esc(what.toLowerCase())} first. Then you can color it. <button type="button" class="btn small ghost gate-go" data-needs="${needs}">Pick ${esc(what.toLowerCase())}</button></p>` : '';
  return `<div class="field"${off}><h3>${esc(f.label)}</h3>${gate}<div class="${wrap}">${options(creator, f).map((it) => chip(f, it)).join('')}</div></div>`;
}

function basicsSections(creator) {
  const who = `
    <div class="name-row">
      <label class="input"><span>First name</span><input id="first-name" maxlength="${creator.name_max}" aria-describedby="name-err" autocomplete="off" spellcheck="false" placeholder="First name"></label>
      <label class="input"><span>Last name</span><input id="last-name" maxlength="${creator.name_max}" aria-describedby="name-err" autocomplete="off" spellcheck="false" placeholder="Last name"></label>
    </div>
    <p class="err" id="name-err" role="alert" hidden></p>
    <div class="from">
      <span class="lbl">From</span>
      <button type="button" class="from-btn" id="from-btn" aria-expanded="false" aria-controls="from-pop"><span id="from-flag" class="flag"></span><span id="from-name"></span><i aria-hidden="true">&#9662;</i></button>
      <div class="from-pop" id="from-pop" hidden>
        <input id="from-q" type="search" placeholder="Search countries" autocomplete="off" spellcheck="false" aria-label="Search countries">
        <div class="from-list" id="from-list" role="listbox" aria-label="Countries"></div>
      </div>
    </div>
    <label class="input home-state" id="home-wrap"><span>Hometown state <em>optional</em></span>
      <select id="home-state"><option value="">Skip, surprise me</option>${STATES.map(([c, n]) => `<option value="${c}">${esc(n)}</option>`).join('')}</select>
      <small>New players start on the closest team with an open seat.</small>
    </label>
    <div class="jersey-row">
      <span class="lbl">Jersey number</span>
      <div class="stepper">
        <button type="button" class="round" data-jersey="-1" aria-label="Lower number">-</button>
        <input id="jersey" type="number" inputmode="numeric" min="${creator.jersey.min}" max="${creator.jersey.max}" aria-label="Jersey number">
        <button type="button" class="round" data-jersey="1" aria-label="Higher number">+</button>
      </div>
    </div>`;
  const position = `
    <div class="pos-grid" role="group" aria-label="Position">
      ${creator.positions.map((p) => `<button type="button" class="pos-card" data-group="position" data-value="${p.id}" aria-pressed="false"><b>${p.id}</b><small>${esc(p.name)}</small><i>${formatHeight(p.dream)} dream</i></button>`).join('')}
    </div>`;
  const size = `
    <div class="height-row">
      <div class="height-top"><span class="lbl">Dream height</span><b id="height-label" class="num"></b></div>
      <input id="height" type="range" step="1" min="${creator.dream_height.min}" max="${creator.dream_height.max}" aria-label="Dream height in inches">
      <div class="height-ends muted"><span>${formatHeight(creator.dream_height.min)}</span><span>${formatHeight(creator.dream_height.max)}</span></div>
      <p class="hint muted" id="height-hint"></p>
    </div>
    <div class="height-row">
      <div class="height-top"><span class="lbl">Weight</span><b id="weight-label" class="num"></b></div>
      <input id="weight" type="range" step="1" aria-label="Weight in pounds">
      <div class="height-ends muted"><span id="weight-min"></span><span id="weight-max"></span></div>
      <p class="hint muted">Heavier means strength, post D and boards. Lighter means quicker with more gas.</p>
    </div>
    <div class="builds" role="group" aria-label="Build">
      ${creator.builds.map((b) => `<button type="button" class="build" data-group="build" data-value="${b.id}" aria-pressed="false"><b>${esc(b.name)}</b><small>${esc(b.blurb)}</small></button>`).join('')}
    </div>`;
  return [{ label: 'Name', html: who }, { label: 'Position', html: position }, { label: 'Size', html: size }];
}

function sectionsOf(creator, t) {
  const fields = t.fields.map((f) => ({ label: f.key === 'pose' ? 'Pose' : f.label, html: fieldHtml(creator, f) }));
  return t.id === 'basics' ? [...basicsSections(creator), ...fields] : fields;
}

export function creatorMarkup(creator) {
  return creator.tabs.map((t, i) => {
    const sects = sectionsOf(creator, t);
    return `
    <section class="panel ctl-panel" role="tabpanel" id="tab-${t.id}" aria-labelledby="tabbtn-${t.id}" ${i ? 'hidden' : ''}>
      <div class="ctl-head">
        <h2>${t.id === 'basics' ? 'Who is he?' : esc(t.label)}</h2>
        <button type="button" class="btn small ghost shuffle" data-shuffle="${t.id}">Shuffle</button>
      </div>
      <div class="subnav" role="group" aria-label="${esc(t.label)} sections">
        ${sects.map((x, j) => `<button type="button" class="sub" data-sect="${j}" aria-pressed="${!j}">${esc(x.label)}</button>`).join('')}
      </div>
      ${sects.map((x, j) => `<div class="sect" data-sect="${j}" ${j ? 'hidden' : ''}>${x.html}</div>`).join('')}
      <div class="sect-foot"><button type="button" class="btn small ghost sect-step" data-step="-1">&lsaquo; Back</button><button type="button" class="btn small sect-step" data-step="1"></button></div>
    </section>`;
  }).join('');
}

const HEAD_TABS = new Set(['face', 'hair', 'gear']);
const ICON_CROP = { basics: 'bust', face: 'face', hair: 'head', gear: 'head', pads: 'torso', kicks: 'feet' };
function tabsMarkup(creator) {
  return creator.tabs.map((t, i) => `<button type="button" role="tab" class="tab cat" id="tabbtn-${t.id}" data-tab="${t.id}" aria-controls="tab-${t.id}" aria-selected="${!i}" tabindex="${i ? -1 : 0}"><span class="cat-ico"><canvas data-crop="${ICON_CROP[t.id] || 'head'}"></canvas></span><span class="cat-name">${esc(t.label)}</span></button>`).join('');
}
export function mountCreator(root, data, state, { onChange, onDone }) {
  const { creator } = data;
  const $ = (sel) => root.querySelector(sel);
  $('#creator-controls').innerHTML = creatorMarkup(creator);
  $('#creator-tabs').innerHTML = tabsMarkup(creator);
  const preview = $('#preview');
  const first = $('#first-name');
  const last = $('#last-name');
  const jersey = $('#jersey');
  const height = $('#height');
  const weight = $('#weight');
  const err = $('#name-err');
  const undoBtn = $('#undo');
  const countries = data.countries || [];
  const fromPop = $('#from-pop');
  const fromQ = $('#from-q');
  const fromList = $('#from-list');
  const country = (code) => countries.find((c) => c.code === code) || { code, name: code, flag: '' };
  const fold = (t) => t.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  function listCountries() {
    const q = fold(fromQ.value.trim());
    const hits = countries.filter((c) => !q || fold(c.name).includes(q) || c.code.toLowerCase() === q);
    fromList.innerHTML = hits.slice(0, 60).map((c) => `<button type="button" role="option" class="from-opt" data-code="${c.code}" aria-selected="${c.code === state.profile.nationality}"><span class="flag">${c.flag}</span>${esc(c.name)}</button>`).join('') || '<p class="muted">No match</p>';
  }
  function openFrom(open) {
    fromPop.hidden = !open;
    $('#from-btn').setAttribute('aria-expanded', String(open));
    if (open) { fromQ.value = ''; listCountries(); fromQ.focus({ preventScroll: true }); }
  }
  const poses = creator.parts.pose.map((p) => p.id);
  const history = [];
  let activeTab = creator.tabs[0].id;
  const sectOf = {};
  const sectNames = (id) => [...$(`#tab-${id}`).querySelectorAll('.sub')].map((b) => b.textContent);
  let frame = 0;
  let blink = false;
  first.value = state.profile.first_name;
  last.value = state.profile.last_name;
  if (!poses.includes(state.avatar.pose)) state.avatar.pose = 'stand';

  const snapshot = () => JSON.stringify({ avatar: state.avatar, profile: state.profile });
  function remember() {
    history.push(snapshot());
    if (history.length > 60) history.shift();
    undoBtn.disabled = false;
  }

  function syncHeightRange() {
    const prof = state.profile;
    if (!prof.weight_set) prof.weight = 0;
    Object.assign(prof, sizeOf(creator, prof));
    const [lo, hi] = weightRange(creator, prof.height_in);
    weight.min = lo;
    weight.max = hi;
    height.value = prof.dream_in;
    weight.value = prof.weight;
    $('#weight-min').textContent = `${lo} lb`;
    $('#weight-max').textContent = `${hi} lb`;
  }

  const mini = $('#mini-preview');
  const docked = matchMedia('(max-width: 899px)');
  function drawPreview() {
    renderAvatar(preview, state.avatar, 0, { crop: 'full', label: 'Your player', pose: state.avatar.pose, frame, blink });
    if (!mini?.offsetParent) return;
    // Face, hair and headgear details are a few pixels wide, so the phone dock zooms to the head while you edit them.
    const head = docked.matches && HEAD_TABS.has(activeTab);
    mini.classList.toggle('is-head', head);
    renderAvatar(mini, state.avatar, 0, head ? { crop: 'head', label: 'Your player', pose: 'stand', blink } : { crop: 'full', label: 'Your player', pose: state.avatar.pose, frame, blink });
  }
  // Phones have no name card, so Undo (and Randomize on Basics) ride in the open panel's header.
  const tagBtns = $('.tag-btns');
  const randomBtn = $('#randomize');
  function placeTools() {
    if (!docked.matches || !lookOpen) return tagBtns.append(randomBtn, undoBtn);
    const head = $(`#tab-${activeTab} .ctl-head`);
    const shuf = head.querySelector('.shuffle');
    if (activeTab === 'basics') head.insertBefore(randomBtn, shuf);
    else tagBtns.append(randomBtn);
    head.insertBefore(undoBtn, head.querySelector('#randomize') || shuf);
  }
  // On a phone the name fields sit beside the big player; the six tools wait behind "Change my look".
  const nameRow = $('.name-row');
  const nameHome = nameRow.parentNode;
  let lookOpen = false;
  function placeNames() {
    if (docked.matches) $('#name-slot').append(nameRow, err);
    else nameHome.prepend(nameRow, err);
  }
  function setLook(open) {
    lookOpen = open;
    $('.creator').classList.toggle('look-open', open);
    $('#look-toggle').setAttribute('aria-expanded', String(open));
    document.documentElement.classList.toggle('look-editing', open && docked.matches);
    dispatchEvent(new Event('resize'));
    placeTools();
    if (!open) return;
    drawPreview();
    paintThumbs();
    queueIcons();
    pickName();
    requestAnimationFrame(() => keepInView($(`#tab-${activeTab}`)));
  }
  let picked = '';
  function pickName() {
    const sect = $(`#tab-${activeTab} .sect:not([hidden])`);
    const on = sect?.querySelector('[data-group][aria-pressed="true"]');
    const what = on?.closest('.field')?.querySelector('h3')?.textContent || sectNames(activeTab)[sectOf[activeTab] || 0] || '';
    const label = !on ? '' : on.dataset.group === 'position' ? on.querySelector('small')?.textContent : (on.title || on.querySelector('b')?.textContent || on.textContent);
    const text = label ? `${what}: ${label.trim()}` : '';
    if (text === picked) return;
    picked = text;
    $('#pick-name').innerHTML = label ? `<span>${esc(what)}</span> <b>${esc(label.trim())}</b>` : '';
  }
  docked.addEventListener?.('change', () => { placeNames(); setLook(lookOpen); drawPreview(); });

  let thumbJob = 0;
  function paintThumbs() {
    const a = state.avatar;
    const panel = $(`#tab-${activeTab}`);
    const sect = panel.querySelector('.sect:not([hidden])') || panel;
    const todo = [...sect.querySelectorAll('.chip.pic')].map((btn) => {
      const g = btn.dataset.group;
      const spec = { ...a, ...BARE[g], [g]: btn.dataset.value };
      return { btn, spec, key: JSON.stringify(spec) + btn.dataset.crop };
    }).filter((t) => t.btn.dataset.key !== t.key);
    const job = ++thumbJob;
    const run = () => {
      if (job !== thumbJob) return;
      const end = performance.now() + 6;
      while (todo.length && performance.now() < end) {
        const { btn, spec, key } = todo.shift();
        const c = renderAvatar(btn.querySelector('canvas'), spec, 0, { crop: btn.dataset.crop, pose: 'stand' });
        const k = Math.max(1, Math.round(58 / Math.max(c.width, c.height)));
        c.style.width = c.width * k + 'px';
        c.style.height = c.height * k + 'px';
        btn.dataset.key = key;
      }
      if (todo.length) requestAnimationFrame(run);
    };
    run();
    panel.querySelectorAll('.chip.match .dot').forEach((dot) => dot.style.setProperty('--c', COLORS.hair_color[a.hair_color] || '#1f1a17'));
  }

  let iconKey = '';
  function paintIcons() {
    const key = JSON.stringify(state.avatar);
    if (key === iconKey) return;
    iconKey = key;
    root.querySelectorAll('.cat-ico canvas').forEach((c) => {
      renderAvatar(c, state.avatar, 0, { crop: c.dataset.crop, pose: 'stand' });
      const k = (c.parentNode.clientWidth || 36) * 0.9 / Math.max(c.width, c.height);
      c.style.width = c.width * k + 'px';
      c.style.height = c.height * k + 'px';
    });
  }
  let iconFrame = 0;
  const queueIcons = () => { cancelAnimationFrame(iconFrame); iconFrame = requestAnimationFrame(paintIcons); };

  const liveSects = (id) => [...$(`#tab-${id}`).querySelectorAll('.sect')].filter((x) => !x.querySelector('.field.off')).map((x) => Number(x.dataset.sect));
  function syncGates() {
    root.querySelectorAll('.ctl-panel').forEach((panel) => {
      panel.querySelectorAll('.sect').forEach((x) => {
        const sub = panel.querySelector(`.sub[data-sect="${x.dataset.sect}"]`);
        if (!sub) return;
        const was = sub.hidden;
        sub.hidden = x.hidden && !!x.querySelector('.field.off');
        if (was && !sub.hidden && !panel.hidden) revealSub(sub);
      });
    });
  }
  // A section that just opened up (Facial hair color after Stubble) slides fully into view and glows once.
  function revealSub(b) {
    const nav = b.parentNode;
    const over = b.getBoundingClientRect().right - nav.getBoundingClientRect().right + 14;
    if (over > 0) nav.scrollBy({ left: over, behavior: reduceMotion() ? 'auto' : 'smooth' });
    b.classList.remove('is-new');
    void b.offsetWidth;
    b.classList.add('is-new');
  }
  function centerSub(b) {
    const nav = b.parentNode;
    const nr = nav.getBoundingClientRect();
    const br = b.getBoundingClientRect();
    nav.scrollTo({ left: nav.scrollLeft + br.left - nr.left - (nav.clientWidth - br.width) / 2, behavior: reduceMotion() ? 'auto' : 'smooth' });
  }
  function keepInView(panel) {
    const nav = panel.querySelector('.subnav');
    if (!nav) return;
    const pad = parseFloat(document.documentElement.style.scrollPaddingTop) || 0;
    const docked = matchMedia('(max-width: 899px)').matches;
    // On a phone the sub-tabs sit right under the sticky player bar, measured now: the bar only exists once the look is open.
    const bar = $('.creator-bar');
    const want = docked && bar.offsetHeight ? (parseFloat(getComputedStyle(bar).top) || 0) + bar.offsetHeight + 6 : pad;
    const top = nav.getBoundingClientRect().top;
    if (top < want || (docked && top > want + 4)) {
      window.scrollBy({ top: top - want, behavior: reduceMotion() ? 'auto' : 'smooth' });
    }
  }

  function stepLabel() {
    const names = sectNames(activeTab);
    const i = sectOf[activeTab] || 0;
    const ids = creator.tabs.map((t) => t.id);
    const ti = ids.indexOf(activeTab);
    const panel = $(`#tab-${activeTab}`);
    const next = panel.querySelector('.sect-step[data-step="1"]');
    const back = panel.querySelector('.sect-step[data-step="-1"]');
    back.hidden = i === 0 && ti === 0;
    const ahead = liveSects(activeTab).filter((j) => j > i);
    const last = !ahead.length && ti === ids.length - 1;
    const upcoming = ahead.length ? names[ahead[0]] : !last ? creator.tabs[ti + 1].label : '';
    next.innerHTML = `Edit ${esc(upcoming.toLowerCase())} &rsaquo;`;
    next.hidden = last;
  }

  function showSect(id, i, scroll = true) {
    sectOf[id] = i;
    const panel = $(`#tab-${id}`);
    panel.querySelectorAll('.sect').forEach((x) => { x.hidden = Number(x.dataset.sect) !== i; });
    syncGates();
    panel.querySelectorAll('.sub').forEach((b) => {
      const on = Number(b.dataset.sect) === i;
      b.setAttribute('aria-pressed', String(on));
      if (on) centerSub(b);
    });
    stepLabel();
    paintThumbs();
    pickName();
    if (scroll) keepInView(panel);
  }

  function moveSect(dir) {
    const ids = creator.tabs.map((t) => t.id);
    const i = sectOf[activeTab] || 0;
    const live = liveSects(activeTab);
    const j = dir > 0 ? live.find((k) => k > i) : [...live].reverse().find((k) => k < i);
    if (j !== undefined) return showSect(activeTab, j);
    const ti = ids.indexOf(activeTab) + dir;
    if (ti >= ids.length) return $('#to-interview').click();
    if (ti < 0) return;
    showTab(ids[ti]);
    const there = liveSects(ids[ti]);
    showSect(ids[ti], dir > 0 ? there[0] : there[there.length - 1]);
  }

  function paint() {
    const a = state.avatar;
    a.height_in = state.profile.height_in;
    a.build = state.profile.build;
    drawPreview();
    jersey.value = a.number;
    $('#height-label').textContent = formatHeight(state.profile.dream_in);
    $('#height-hint').textContent = `Starts at ${formatHeight(state.profile.height_in)} and grows through Prep. Taller means boards and blocks, shorter means quicker hands and feet.`;
    $('#weight-label').textContent = `${state.profile.weight} lb`;
    root.querySelectorAll('[data-group]').forEach((btn) => {
      const g = btn.dataset.group;
      const cur = PROFILE_KEYS.has(g) ? state.profile[g] : a[g];
      btn.setAttribute('aria-pressed', String(cur === btn.dataset.value));
    });
    root.querySelectorAll('.field[data-off]').forEach((el) => {
      const off = JSON.parse(el.dataset.off);
      el.classList.toggle('off', Object.entries(off).every(([k, v]) => a[k] === v));
    });
    syncGates();
    paintThumbs();
    queueIcons();
    pickName();
    const pos = positionOf(creator, state.profile.position);
    const name = `${state.profile.first_name} ${state.profile.last_name}`.trim();
    const buildName = creator.builds.find((b) => b.id === state.profile.build)?.name || '';
    const home = country(state.profile.nationality || 'US');
    $('#from-flag').textContent = home.flag;
    $('#home-wrap').hidden = (state.profile.nationality || 'US') !== 'US';
    $('#home-state').value = state.profile.hometown || '';
    $('#from-name').textContent = home.name;
    $('#tag-name').textContent = `${home.flag ? home.flag + ' ' : ''}${name || 'New kid'}`;
    $('#tag-line').textContent = `#${a.number} · ${pos.id} · ${formatHeight(state.profile.height_in)} now, ${formatHeight(state.profile.dream_in)} dream · ${state.profile.weight} lb · ${buildName}`;
    $('#pose-name').textContent = creator.parts.pose.find((p) => p.id === a.pose)?.label || '';
    onChange();
  }

  function pop() {
    preview.classList.remove('pop');
    void preview.offsetWidth;
    preview.classList.add('pop');
  }

  function showTab(id, focus) {
    activeTab = id;
    root.querySelectorAll('[role="tab"]').forEach((b) => {
      const on = b.dataset.tab === id;
      b.setAttribute('aria-selected', String(on));
      b.tabIndex = on ? 0 : -1;
      if (on && focus) b.focus();
      if (on) b.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    });
    root.querySelectorAll('[role="tabpanel"]').forEach((p) => { p.hidden = p.id !== `tab-${id}`; });
    const sub = $(`#tab-${id} .sub[aria-pressed="true"]`);
    if (sub) centerSub(sub);
    placeTools();
    drawPreview();
    stepLabel();
    paintThumbs();
    pickName();
    keepInView($(`#tab-${id}`));
  }

  function shuffleSize() {
    const pos = creator.positions[Math.floor(Math.random() * creator.positions.length)];
    state.profile.position = pos.id;
    state.profile.build = creator.builds[Math.floor(Math.random() * creator.builds.length)].id;
    state.profile.dream_in = pos.dream + Math.floor(Math.random() * 7) - 3;
    state.profile.weight_set = false;
    state.avatar.number = Math.floor(Math.random() * 100);
    state.avatar.pose = poses[Math.floor(Math.random() * poses.length)];
    syncHeightRange();
  }

  function shuffle(tabId) {
    remember();
    const tab = creator.tabs.find((t) => t.id === tabId);
    if (tabId === 'basics') shuffleSize();
    else for (const group of tab.shuffle || []) Object.assign(state.avatar, randomAvatar(Date.now() + Math.random(), group));
    paint();
    pop();
  }

  function setPose(step) {
    remember();
    const i = poses.indexOf(state.avatar.pose);
    state.avatar.pose = poses[(i + step + poses.length) % poses.length];
    frame = 0;
    paint();
  }

  root.addEventListener('change', (e) => {
    if (e.target.id !== 'home-state') return;
    state.profile.hometown = e.target.value || null;
    onChange();
  });

  root.addEventListener('click', (e) => {
    const tab = e.target.closest('[role="tab"]');
    if (tab) return showTab(tab.dataset.tab);
    if (e.target.closest('#from-btn')) return openFrom(fromPop.hidden);
    const opt = e.target.closest('.from-opt');
    if (opt) {
      remember();
      state.profile.nationality = opt.dataset.code;
      openFrom(false);
      return paint();
    }
    const sub = e.target.closest('.sub');
    if (sub) return showSect(activeTab, Number(sub.dataset.sect));
    const gate = e.target.closest('.gate-go');
    if (gate) {
      const sect = $(`#tab-${activeTab} [data-group="${gate.dataset.needs}"]`)?.closest('.sect');
      if (sect) showSect(activeTab, Number(sect.dataset.sect));
      return $(`#tab-${activeTab} .sub[aria-pressed="true"]`)?.focus({ preventScroll: true });
    }
    const st = e.target.closest('.sect-step');
    if (st) return moveSect(Number(st.dataset.step));
    const shuf = e.target.closest('[data-shuffle]');
    if (shuf) return shuffle(shuf.dataset.shuffle);
    const ps = e.target.closest('[data-pose-step]');
    if (ps) return setPose(Number(ps.dataset.poseStep));
    const btn = e.target.closest('[data-group]');
    if (btn && root.contains(btn)) {
      const g = btn.dataset.group;
      const cur = PROFILE_KEYS.has(g) ? state.profile[g] : state.avatar[g];
      if (cur === btn.dataset.value) return;
      remember();
      if (g === 'position') {
        state.profile.position = btn.dataset.value;
        if (!state.profile.dream_set) state.profile.dream_in = positionOf(creator, btn.dataset.value).dream;
        syncHeightRange();
      } else if (g === 'build') {
        state.profile.build = btn.dataset.value;
        syncHeightRange();
      }
      else {
        state.avatar[g] = btn.dataset.value;
        if (g === 'pose') frame = 0;
      }
      return paint();
    }
    const step = e.target.closest('[data-jersey]');
    if (step) {
      remember();
      state.avatar.number = (state.avatar.number + Number(step.dataset.jersey) + 100) % 100;
      paint();
    }
  });

  $('#creator-tabs').addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const ids = creator.tabs.map((t) => t.id);
    const i = ids.indexOf(activeTab) + (e.key === 'ArrowRight' ? 1 : -1);
    showTab(ids[(i + ids.length) % ids.length], true);
    e.preventDefault();
  });

  jersey.addEventListener('change', () => {
    const n = parseInt(jersey.value, 10);
    remember();
    state.avatar.number = Number.isFinite(n) ? Math.max(0, Math.min(99, n)) : state.avatar.number;
    paint();
  });
  height.addEventListener('pointerdown', remember);
  height.addEventListener('keydown', remember);
  height.addEventListener('input', () => { state.profile.dream_in = Number(height.value); state.profile.dream_set = true; syncHeightRange(); paint(); });
  weight.addEventListener('pointerdown', remember);
  weight.addEventListener('keydown', remember);
  weight.addEventListener('input', () => { state.profile.weight = Number(weight.value); state.profile.weight_set = true; paint(); });
  [first, last].forEach((input) => input.addEventListener('input', () => {
    state.profile.first_name = first.value;
    state.profile.last_name = last.value;
    err.hidden = true;
    first.removeAttribute('aria-invalid');
    last.removeAttribute('aria-invalid');
    paint();
  }));

  fromQ.addEventListener('input', listCountries);
  fromQ.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') openFrom(false);
    if (e.key === 'Enter') { e.preventDefault(); fromList.querySelector('.from-opt')?.click(); }
  });
  document.addEventListener('click', (e) => { if (!fromPop.hidden && !e.target.closest('.from')) openFrom(false); });

  undoBtn.addEventListener('click', () => {
    const prev = history.pop();
    if (!prev) return;
    const { avatar, profile } = JSON.parse(prev);
    Object.assign(state.avatar, avatar);
    Object.assign(state.profile, profile, { first_name: state.profile.first_name, last_name: state.profile.last_name });
    undoBtn.disabled = !history.length;
    syncHeightRange();
    paint();
  });

  $('#randomize').addEventListener('click', () => {
    remember();
    Object.assign(state.avatar, randomAvatar(Date.now()));
    shuffleSize();
    paint();
    pop();
  });

  $('#to-interview').addEventListener('click', () => {
    const f = first.value.trim();
    const l = last.value.trim();
    let msg = '';
    if (!f || !l) msg = 'He needs a first and last name. Colby will ask.';
    else if (!NAME_OK.test(f) || !NAME_OK.test(l)) msg = 'Letters only, please. Spaces, dashes and apostrophes are fine.';
    first.setAttribute('aria-invalid', String(!f || !NAME_OK.test(f)));
    last.setAttribute('aria-invalid', String(!!f && (!l || !NAME_OK.test(l))));
    if (msg) {
      if (nameRow.closest('.sect')) {
        if (docked.matches) setLook(true);
        showTab('basics');
        showSect('basics', 0, false);
      }
      err.textContent = msg;
      err.hidden = false;
      const bad = f && NAME_OK.test(f) ? last : first;
      bad.focus({ preventScroll: true });
      requestAnimationFrame(() => $('.name-row').scrollIntoView({ block: 'start', behavior: reduceMotion() ? 'auto' : 'smooth' }));
      return;
    }
    state.profile.first_name = f;
    state.profile.last_name = l;
    setLook(false);
    onDone();
  });

  const bar = $('.creator-bar');
  const panelTop = $('.preview-panel');
  if (window.IntersectionObserver) {
    new IntersectionObserver(([e]) => {
      const on = e.intersectionRatio < 0.4;
      if (bar.classList.contains('mini-on') === on) return;
      bar.classList.toggle('mini-on', on);
      if (on) drawPreview();
    }, { threshold: [0, 0.4, 1] }).observe(panelTop);
  }
  $('#look-toggle').addEventListener('click', () => setLook(!lookOpen));
  $('#look-done').addEventListener('click', () => {
    setLook(false);
    $('#look-toggle').focus({ preventScroll: true });
    panelTop.scrollIntoView({ block: 'start', behavior: reduceMotion() ? 'auto' : 'smooth' });
  });
  $('#mini').setAttribute('aria-label', 'Your player. Tap for the next pose');
  $('#mini').addEventListener('click', () => setPose(1));

  let tick = 0;
  setInterval(() => {
    if (reduceMotion() || document.hidden || (!preview.offsetParent && !mini?.offsetParent)) return;
    tick++;
    const frames = POSE_FRAMES[state.avatar.pose] || 1;
    const wasBlink = blink;
    blink = tick % 26 === 0;
    const next = frames > 1 && tick % 2 === 0 ? (frame + 1) % frames : frame;
    if (next !== frame || blink !== wasBlink) { frame = next; drawPreview(); }
  }, 140);

  syncHeightRange();
  placeNames();
  placeTools();
  paint();
  stepLabel();
  return { paint };
}
