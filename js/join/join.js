import { loadGameData } from './data.js?v=e98c5fcd4e';
import { DEFAULT_AVATAR, randomAvatar, normalizeAvatar } from './avatar.js?v=761ba1e1e9';
import { mountCreator } from './creator-ui.js?v=5ccbd700a0';
import { mountInterview } from './interview-ui.js?v=e7c5ac0152';
import { renderReveal } from './reveal-ui.js?v=99f385f3bd';
import { buildPlayer, buildPayload } from './build.js?v=301f44015d';
import { submitPlayer } from './submit.js?v=e42616dc3d';

const DRAFT = 'cv_join_draft';
const root = document.getElementById('join');
const $ = (sel) => root.querySelector(sel);
const pick = (list) => list[Math.floor(Math.random() * list.length)];

import('../lib/shell.js?v=1c847fcb15').then((m) => m.initShell?.('join.html')).catch(() => {});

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
const save = () => sessionStorage.setItem(DRAFT, JSON.stringify(state));
let data;
let interview;

function allAnswered() {
  return data.interview.questions.every((q) => state.answers[q.id]);
}

function showStep(step) {
  state.step = step;
  save();
  const onInterview = step !== 'create';
  $('#step-create').hidden = onInterview;
  $('#step-interview').hidden = !onInterview;
  root.querySelectorAll('.steps li').forEach((li) => {
    const order = ['create', 'interview', 'reveal'];
    const here = order.indexOf(step);
    const mine = order.indexOf(li.dataset.step);
    li.classList.toggle('done', mine < here);
    if (mine === here) li.setAttribute('aria-current', 'step');
    else li.removeAttribute('aria-current');
  });
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

function reveal(scene, say) {
  showStep('reveal');
  const built = buildPlayer(data, state.profile, state.answers);
  scene.setMood('flip');
  say(pick(data.interview.reveal.intro), 'flip', () => {
    scene.setMood('excited');
    setTimeout(() => scene.setMood('idle'), 1400);
  });
  $('#qa').innerHTML = '';
  const qa = $('#report');
  setTimeout(() => {
    renderReveal(qa, data, state, built, {
      onSubmit: async () => {
        const res = await submitPlayer(buildPayload(state.profile, state.avatar, state.answers, built));
        sessionStorage.removeItem(DRAFT);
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
    setTimeout(() => qa.scrollIntoView({ behavior: 'smooth', block: 'start' }), 900);
  }, 700);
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
  $('#to-interview').textContent = data && allAnswered() ? 'Back to my report' : 'Next: meet the scout';
}

async function boot() {
  try {
    data = await loadGameData();
  } catch (err) {
    $('#load-err').hidden = false;
    $('#load-err').textContent = `Couldn't load the game files (${err.message}). Try a refresh.`;
    return;
  }
  mountCreator($('#step-create'), data, state, {
    onChange: () => { save(); updateNextLabel(); },
    onDone: enterInterview,
  });
  root.classList.add('ready');
  import('./cap.js?v=bb0f49ad37').then((m) => m.showPlayerCap(root)).catch(() => {});
  if (state.step !== 'create' && state.profile.first_name && state.profile.last_name) enterInterview();
  else showStep('create');
}

boot();
