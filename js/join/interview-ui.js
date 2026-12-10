import { createScene } from './scene.js?v=0367468ae5';
import { createTyper } from './typer.js?v=6cd0740007';
import { renderIcon } from './icons.js?v=d5ba33e854';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pick = (list) => list[Math.floor(Math.random() * list.length)];

export function mountInterview(root, data, state, { onFinish, onSave }) {
  const { interview } = data;
  const $ = (sel) => root.querySelector(sel);
  const bubbleText = $('#bubble-text');
  const live = $('#bubble-live');
  const typer = createTyper(bubbleText);
  const scene = createScene($('#scene'), { ...state.avatar, height_in: state.profile.height_in, build: state.profile.build });
  const qa = $('#qa');
  const hud = $('#hud');
  let index = 0;
  let locked = false;
  let shown = -1;

  function say(text, mood = 'talk', after) {
    live.textContent = text;
    scene.setMood(mood === 'talk' ? 'idle' : mood);
    scene.setTalking(true);
    typer.type(text, () => {
      scene.setTalking(false);
      if (mood === 'excited') setTimeout(() => scene.setMood('idle'), 900);
      after?.();
    });
  }

  function reveal(el) {
    const nav = document.querySelector('.tabbar, .bottom-nav');
    const floor = nav && getComputedStyle(nav).display !== 'none' ? nav.getBoundingClientRect().top : innerHeight;
    const room = qa.closest('.dialog').getBoundingClientRect().top - 72;
    const over = Math.min(el.getBoundingClientRect().bottom + 12 - floor, room);
    if (over > 0) window.scrollBy({ top: over, behavior: 'smooth' });
  }

  function dots() {
    return interview.questions.map((q, i) => {
      const cls = i === index ? 'now' : state.answers[q.id] ? 'done' : '';
      const gap = i > 0 && q.topic !== interview.questions[i - 1].topic ? ' gap' : '';
      return `<span class="pdot ${cls}${gap}" aria-hidden="true"></span>`;
    }).join('');
  }

  function renderQuestion() {
    const q = interview.questions[index];
    const picked = state.answers[q.id];
    const last = index === interview.questions.length - 1;
    hud.innerHTML = `
      <button type="button" class="back" ${index === 0 ? 'disabled' : ''} aria-label="Previous question">Back</button>
      <div class="dots" role="img" aria-label="Question ${index + 1} of ${interview.questions.length}">${dots()}</div>
      <span class="qnum num">${index + 1}/${interview.questions.length}</span>
      <span class="chapter">${esc(q.topic)}</span>`;
    qa.innerHTML = `
      <div class="pane hold">
        <div class="answers" role="group" aria-label="${esc(q.prompt)}">
          ${q.answers.map((a, i) => `
            <button type="button" class="answer" data-answer="${a.id}" aria-pressed="${picked === a.id}" style="--i:${i}">
              <span class="orb"><canvas data-icon="${a.icon}"></canvas></span>
              <span class="answer-label">${esc(a.label)}</span>
            </button>`).join('')}
        </div>
        <div class="qa-foot">
          <button type="button" class="btn cheddar next" ${picked ? '' : 'hidden'}>${last ? 'See my report' : 'Next'}</button>
        </div>
      </div>`;
    qa.querySelectorAll('canvas[data-icon]').forEach((c) => renderIcon(c, c.dataset.icon));
    shown = index;
    locked = false;
  }

  function ask(intro) {
    if (shown !== index || locked) renderQuestion();
    const q = interview.questions[index];
    const pane = qa.querySelector('.pane');
    pane.classList.add('hold');
    say(intro ? `${intro} ${q.prompt}` : q.prompt, 'talk', () => {
      pane.classList.remove('hold');
      reveal(qa.querySelector('.answers'));
    });
  }

  function choose(id) {
    if (locked) return;
    const q = interview.questions[index];
    const answer = q.answers.find((a) => a.id === id);
    locked = true;
    state.answers[q.id] = id;
    onSave();
    qa.querySelectorAll('.answer').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.answer === id));
      b.disabled = b.dataset.answer !== id;
    });
    hud.querySelector('.dots').innerHTML = dots();
    scene.resetMarks();
    scene.setMood('scribble');
    typer.type('...', null);
    live.textContent = '';
    setTimeout(() => {
      say(pick(answer.replies), 'excited', () => {
        const next = qa.querySelector('.next');
        next.hidden = false;
        next.focus({ preventScroll: true });
        reveal(next);
      });
    }, 650);
  }

  hud.addEventListener('click', (e) => {
    if (!e.target.closest('.back') || index === 0) return;
    index -= 1;
    ask('Changed your mind? Sure.');
  });
  qa.addEventListener('click', (e) => {
    const ans = e.target.closest('.answer');
    if (ans && !ans.disabled && !ans.closest('.hold')) return choose(ans.dataset.answer);
    if (e.target.closest('.next')) {
      typer.skip();
      if (index === interview.questions.length - 1) return onFinish(scene, say);
      index += 1;
      const topic = interview.questions[index].topic;
      const lines = topic !== interview.questions[index - 1].topic && interview.chapters?.[topic];
      ask(lines ? pick(lines) : Math.random() < 0.4 ? pick(interview.next_lines) : '');
    }
  });
  $('#bubble').addEventListener('click', () => typer.skip());

  return {
    start(fromIndex = 0) {
      index = fromIndex;
      renderQuestion();
      if (fromIndex === 0) {
        const hi = pick(interview.greetings).replaceAll('{first}', state.profile.first_name);
        say(hi, 'excited', () => setTimeout(() => ask(), 500));
      } else ask();
    },
    scene,
    say,
    destroy() { scene.destroy(); },
  };
}
