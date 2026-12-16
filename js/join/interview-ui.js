import { createScene } from './scene.js?v=73c37c0f35';
import { createTyper } from './typer.js?v=8a398c5035';
import { renderIcon } from './icons.js?v=f2ce1b4fe2';

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const pick = (list) => list[Math.floor(Math.random() * list.length)];
const INSTANT = 'cv_join_instant';

export function mountInterview(root, data, state, { onFinish, onSave }) {
  const { interview } = data;
  const $ = (sel) => root.querySelector(sel);
  const bubbleText = $('#bubble-text');
  const live = $('#bubble-live');
  const typer = createTyper(bubbleText);
  const instantBtn = $('#instant');
  const setInstant = (on) => {
    typer.instant = on;
    instantBtn.setAttribute('aria-pressed', String(on));
    try { localStorage.setItem(INSTANT, on ? '1' : ''); } catch {}
  };
  try { setInstant(localStorage.getItem(INSTANT) === '1'); } catch { setInstant(false); }
  instantBtn.addEventListener('click', () => setInstant(!typer.instant));
  const scene = createScene($('#scene'), { ...state.avatar, height_in: state.profile.height_in, build: state.profile.build });
  const qa = $('#qa');
  const hud = $('#hud');
  let index = 0;
  let locked = false;
  let shown = -1;
  let turn = 0;
  let auto = 0;
  const game = root.querySelector('.game');
  const compact = () => game.classList.add('compact');
  // Once the answers are live, the last one has to sit above the tab bar. Wait for the office to shrink, then nudge.
  function settle() {
    clearTimeout(settle.t);
    settle.t = setTimeout(() => qa.querySelector('.answers')?.scrollIntoView({ block: 'nearest', behavior: smooth() }), smooth() === 'auto' ? 0 : 480);
  }
  function goLive() {
    if (!game.classList.contains('intro')) return;
    game.classList.remove('intro');
    compact();
    settle();
  }

  function cancelAuto() {
    clearTimeout(auto);
    auto = 0;
    qa.querySelector('.next')?.classList.remove('counting');
  }
  function queueAdvance(ms) {
    cancelAuto();
    const next = qa.querySelector('.next');
    if (!next) return;
    next.style.setProperty('--beat', `${ms}ms`);
    void next.offsetWidth;
    next.classList.add('counting');
    const mine = turn;
    auto = setTimeout(() => { if (mine === turn) advance(); }, ms);
  }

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

  const smooth = () => (matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth');
  function reveal(el) {
    if (el) el.scrollIntoView({ block: 'nearest', behavior: smooth() });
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
    const hadFocus = qa.contains(document.activeElement);
    cancelAuto();
    qa.innerHTML = `
      <div class="pane">
        <h2 class="prompt" id="q-prompt" tabindex="-1">${esc(q.prompt)}</h2>
        <div class="answers" role="group" aria-labelledby="q-prompt">
          ${q.answers.map((a, i) => `
            <button type="button" class="answer" data-answer="${a.id}" aria-pressed="${picked === a.id}" style="--i:${i}">
              <span class="orb"><canvas data-icon="${a.icon}"></canvas></span>
              <span class="answer-label">${esc(a.label)}</span>
            </button>`).join('')}
        </div>
        <div class="qa-foot">
          <button type="button" class="btn cheddar next${picked ? '' : ' wait'}" ${picked ? '' : 'aria-hidden="true" tabindex="-1"'}>${last ? 'See my report' : 'Next question'}</button>
        </div>
      </div>`;
    qa.querySelectorAll('canvas[data-icon]').forEach((c) => renderIcon(c, c.dataset.icon));
    if (hadFocus) qa.querySelector('#q-prompt').focus({ preventScroll: true });
    shown = index;
    turn += 1;
    locked = false;
  }

  function ask(intro) {
    if (shown !== index || locked) renderQuestion();
    say(intro || pick(interview.next_lines), 'talk');
  }

  function choose(id) {
    const q = interview.questions[index];
    if (locked && state.answers[q.id] === id) return;
    const answer = q.answers.find((a) => a.id === id);
    locked = true;
    state.answers[q.id] = id;
    onSave();
    qa.querySelectorAll('.answer').forEach((b) => {
      b.setAttribute('aria-pressed', String(b.dataset.answer === id));
    });
    hud.querySelector('.dots').innerHTML = dots();
    compact();
    cancelAuto();
    scene.resetMarks();
    scene.setMood('scribble');
    const next = qa.querySelector('.next');
    next.classList.remove('wait');
    next.removeAttribute('aria-hidden');
    next.removeAttribute('tabindex');
    next.focus({ preventScroll: true });
    reveal(next);
    const reply = pick(answer.replies);
    const mine = turn;
    const beat = () => { if (mine === turn) queueAdvance(typer.instant ? Math.min(2400, 800 + reply.length * 22) : 800); };
    if (typer.instant) return say(reply, 'excited', beat);
    typer.type('...', null);
    live.textContent = '';
    setTimeout(() => { if (mine === turn && state.answers[q.id] === id) say(reply, 'excited', beat); }, 300);
  }

  function advance() {
    typer.skip();
    cancelAuto();
    if (index === interview.questions.length - 1) return onFinish(scene, say);
    index += 1;
    const topic = interview.questions[index].topic;
    const lines = topic !== interview.questions[index - 1].topic && interview.chapters?.[topic];
    ask(lines ? pick(lines) : '');
  }

  hud.addEventListener('click', (e) => {
    if (!e.target.closest('.back') || index === 0) return;
    cancelAuto();
    index -= 1;
    ask('Changed your mind? Sure.');
  });
  qa.addEventListener('click', (e) => {
    const ans = e.target.closest('.answer');
    if (ans && !ans.disabled) return choose(ans.dataset.answer);
    if (e.target.closest('.next:not(.wait)')) advance();
  });
  $('#bubble').addEventListener('click', () => typer.skip());

  return {
    start(fromIndex = 0) {
      index = fromIndex;
      renderQuestion();
      if (fromIndex === 0) {
        game.classList.remove('compact');
        game.classList.add('intro');
        const hi = pick(interview.greetings).replaceAll('{first}', state.profile.first_name);
        say(hi, 'excited', goLive);
      } else {
        game.classList.remove('intro');
        compact();
        ask();
        settle();
      }
    },
    scene,
    say,
    destroy() { scene.destroy(); },
  };
}
