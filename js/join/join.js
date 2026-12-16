import { loadGameData } from './data.js?v=e98c5fcd4e';
import { DEFAULT_AVATAR, randomAvatar, normalizeAvatar } from './avatar.js?v=7c815eeba1';
import { mountCreator } from './creator-ui.js?v=d7b02ff493';
import { mountInterview } from './interview-ui.js?v=94b5240955';
import { renderReveal } from './reveal-ui.js?v=1b0b64e95a';
import { buildPlayer, buildPayload } from './build.js?v=301f44015d';
import { submitPlayer, saveMode, startSignIn, takeResume } from './submit.js?v=6566f68bae';

const DRAFT = 'cv_join_draft';
const root = document.getElementById('join');
const $ = (sel) => root.querySelector(sel);
const pick = (list) => list[Math.floor(Math.random() * list.length)];

const smooth = () => (matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');
const mode = saveMode().catch(() => 'demo');

function syncPad() {
  const html = document.documentElement;
  const head = document.querySelector('.site-head');
  let top = head ? Math.max(0, head.getBoundingClientRect().bottom) : 0;
  const bar = $('.creator-bar');
  if (!$('#step-create').hidden && bar && matchMedia('(max-width: 899px)').matches) {
    top = Math.max(top, (parseFloat(getComputedStyle(bar).top) || 0) + bar.offsetHeight);
  }
  const tabbar = document.querySelector('.tabbar');
  let bottom = tabbar && getComputedStyle(tabbar).display !== 'none' ? tabbar.offsetHeight : 0;
  const go = $('.go-row');
  if (!$('#step-create').hidden && go && getComputedStyle(go).position === 'sticky') {
    bottom = Math.max(bottom, (parseFloat(getComputedStyle(go).bottom) || 0) + go.offsetHeight);
  }
  html.style.scrollPaddingTop = Math.round(top + 10) + 'px';
  html.style.scrollPaddingBottom = Math.round(bottom + 10) + 'px';
}
addEventListener('resize', syncPad);

import('../lib/shell.js?v=3201227ae6').then((m) => m.initShell?.('join.html')).catch(() => {}).then(() => requestAnimationFrame(syncPad));

function freshState() {
  return {
    step: 'create',
    profile: { first_name: '', last_name: '', nationality: 'US', position: 'SG', dream_in: 76, height_in: 71, build: 'athletic' },
    avatar: { ...DEFAULT_AVATAR, ...randomAvatar(Date.now()), height_in: 72, build: 'athletic' },
    answers: {},
  };
}

function loadDraft() {
  try {
    const saved = JSON.parse(sessionStorage.getItem(DRAFT));
    if (saved?.profile && saved?.avatar) return { ...freshState(), ...saved, avatar: normalizeAvatar(saved.avatar) };
  } catch {}
  return freshState();
}

const state = loadDraft();
const save = () => { try { sessionStorage.setItem(DRAFT, JSON.stringify(state)); } catch { /* storage blocked */ } };
let data;
let interview;

function allAnswered() {
  return data.interview.questions.every((q) => state.answers[q.id]);
}

function showStep(step, scroll = true) {
  state.step = step;
  save();
  const onInterview = step !== 'create';
  $('#step-create').hidden = onInterview;
  $('#step-interview').hidden = !onInterview;
  $('#join-lede').hidden = onInterview;
  syncPad();
  root.querySelectorAll('.steps li').forEach((li) => {
    const order = ['create', 'interview', 'reveal'];
    const here = order.indexOf(step);
    const mine = order.indexOf(li.dataset.step);
    li.classList.toggle('done', mine < here);
    if (mine === here) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  });
  if (scroll) window.scrollTo({ top: 0, behavior: smooth() });
}

function reveal(scene, say) {
  showStep('reveal', false);
  const built = buildPlayer(data, state.profile, state.answers);
  scene.setMood('flip');
  say(pick(data.interview.reveal.intro), 'flip', () => {
    scene.setMood('excited');
    setTimeout(() => scene.setMood('idle'), 1400);
  });
  $('#qa').innerHTML = '';
  const qa = $('#report');
  renderReveal(qa, data, state, built, {
    mode,
    resume: takeResume(),
    onSignIn: () => startSignIn(),
    onSubmit: async () => {
      const res = await submitPlayer(buildPayload(state.profile, state.avatar, state.answers, built));
      try { sessionStorage.removeItem(DRAFT); } catch { /* storage blocked */ }
      return res;
    },
    onRedo: () => {
      qa.innerHTML = '';
      state.answers = {};
      save();
      showStep('interview');
      interview.start(0);
    },
    onEdit: () => showStep('create'),
  });
  qa.scrollIntoView({ behavior: smooth(), block: 'start' });
}

function enterInterview() {
  const spec = { ...state.avatar, height_in: state.profile.height_in, build: state.profile.build };
  if (!interview) {
    interview = mountInterview($('#step-interview'), data, state, { onFinish: reveal, onSave: save });
  } else interview.scene.setPlayer(spec);
  if (allAnswered()) {
    showStep('interview');
    return reveal(interview.scene, interview.say);
  }
  showStep('interview');
  const firstOpen = data.interview.questions.findIndex((q) => !state.answers[q.id]);
  interview.start(Math.max(0, firstOpen));
}

function updateNextLabel() {
  $('#to-interview').textContent = data && allAnswered() ? 'Back to my report' : 'Finish look and meet the scout';
}

async function lede() {
  const n = data.interview.questions.length;
  const how = { demo: 'This is a demo, so he only saves in this browser.', signin: 'Saving him needs a Discord sign-in.', ready: "You're signed in, so saving him takes one tap." };
  $('#join-lede').textContent = `Make him, answer ${n} quick questions from Colby, then see his ratings. ${how[await mode] || how.signin}`;
}

async function boot() {
  try {
    data = await loadGameData();
  } catch (err) {
    $('#load-err').hidden = false;
    $('#load-err').textContent = `Couldn't load the game files (${err.message}). `;
    const retry = document.createElement('button');
    retry.type = 'button';
    retry.className = 'btn small';
    retry.textContent = 'Try again';
    retry.addEventListener('click', () => location.reload());
    $('#load-err').append(retry);
    return;
  }
  mountCreator($('#step-create'), data, state, {
    onChange: () => { save(); updateNextLabel(); },
    onDone: enterInterview,
  });
  root.classList.add('ready');
  lede();
  syncPad();
  import('./cap.js?v=c6a50f8551').then((m) => m.showPlayerCap(root)).catch(() => {});
  if (state.step !== 'create' && state.profile.first_name && state.profile.last_name) enterInterview();
  else showStep('create');
}

boot();
