// #/sim — тренажёр: выбор сценария; #/sim/{session_id} — чат с «вербовщиком» и итог.

import { t, getLang } from '../i18n.js';
import { h, icon, skeletonView, errorView, emptyView, isAbort, screenTitle, pageHead, shareWithFeedback, toast, errorMessage, plural } from '../ui.js';
import { has } from '../i18n.js';
import { getSimScenarios, startSim, sendSimMessage } from '../api.js';
import { readSession, writeSession } from '../store.js';
import { navigate } from '../router.js';

const QUICK_REPLIES = ['sim.quick_company', 'sim.quick_contract', 'sim.quick_pay'];
const sessionKey = (id) => `onesafe.sim.${id}`;

/* ---------------- выбор сценария ---------------- */
const DIFFICULTY_ORDER = { easy: 0, medium: 1, hard: 2 };
// Контрактное поле emoji → линейная иконка карточки.
const SCENARIO_ICONS = { '🏗': 'worker', '👷': 'worker', '✈': 'plane', '🛫': 'plane', '🏨': 'bed', '🛏': 'bed' };

function scenarioIcon(emoji) {
  const key = String(emoji || '').replace(/\uFE0F/g, '');
  return SCENARIO_ICONS[key] || 'sim';
}

// Описание: из ответа API, если бэкенд его пришлёт, иначе — из словаря по id сценария.
function scenarioDesc(sc) {
  if (sc.description) return sc.description;
  const key = `sim.desc.${sc.id}`;
  return has(key) ? t(key) : '';
}

function renderList(root, ctx) {
  const list = h('ol', { class: 'scenario-list' });
  const badge = h('span', { class: 'page-badge', hidden: true });
  const levels = h('span', { class: 'sim-levels', hidden: true });
  root.append(h('div', { class: 'sim-screen' },
    pageHead({ title: t('sim.title'), badgeNode: badge, lead: t('sim.lead') }),
    h('div', { class: 'sim-section' },
      h('h2', { class: 'sim-section-title', text: t('sim.order') }),
      levels),
    list));

  async function start(sc, btn) {
    btn.disabled = true;
    btn.classList.add('is-loading');
    try {
      const res = await startSim(sc.id, getLang(), { signal: ctx.signal });
      if (!ctx.alive()) return;
      writeSession(sessionKey(res.session_id), {
        scenario_id: sc.id,
        scenario_title: sc.title,
        scenario_desc: sc.description || '',
        emoji: sc.emoji,
        recruiter_name: res.recruiter_name,
        messages: [{ role: 'bot', text: res.message }],
        finished: false,
        result: null
      });
      navigate(`/sim/${encodeURIComponent(res.session_id)}`);
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      btn.disabled = false;
      btn.classList.remove('is-loading');
      list.prepend(errorView(err, () => { list.firstChild.remove(); start(sc, btn); }));
    }
  }

  async function load() {
    list.replaceChildren(skeletonView(3));
    try {
      const scenarios = await getSimScenarios(getLang(), { signal: ctx.signal });
      if (!ctx.alive()) return;
      if (!Array.isArray(scenarios) || !scenarios.length) {
        list.replaceChildren(emptyView('sim.empty'));
        return;
      }
      const ordered = scenarios
        .map((sc, i) => ({ sc, i }))
        .sort((a, b) => ((DIFFICULTY_ORDER[a.sc.difficulty] ?? 3) - (DIFFICULTY_ORDER[b.sc.difficulty] ?? 3)) || a.i - b.i)
        .map((x) => x.sc);
      badge.replaceChildren(h('span', { 'aria-hidden': 'true', text: '🎓 ' }), t('sim.badge', { count: plural('sim.scenarios_count', ordered.length) }));
      badge.hidden = false;
      levels.textContent = plural('sim.levels_count', ordered.length);
      levels.hidden = false;
      list.replaceChildren(...ordered.map((sc, i) => {
        const desc = scenarioDesc(sc);
        const level = DIFFICULTY_ORDER[sc.difficulty] === undefined ? null : sc.difficulty;
        const btn = h('button', { class: 'scenario-card', type: 'button' },
          h('span', { class: 'scenario-icon', 'aria-hidden': 'true' }, icon(scenarioIcon(sc.emoji))),
          h('span', { class: 'scenario-body' },
            h('span', { class: 'scenario-meta' },
              h('span', { class: 'scenario-step', text: t('sim.step', { n: i + 1 }) }),
              level ? h('span', { class: `difficulty difficulty-${level}`, text: t(`difficulty.${level}`) }) : null),
            h('span', { class: 'scenario-title', text: sc.title }),
            desc ? h('span', { class: 'scenario-desc', text: desc }) : null),
          h('span', { class: 'scenario-go' },
            h('span', { class: 'scenario-go-text', text: t('sim.start') }),
            icon('chevron')));
        btn.addEventListener('click', () => start(sc, btn));
        return h('li', null, btn);
      }));
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      list.replaceChildren(errorView(err, load));
    }
  }
  load();
}

/* ---------------- итог ---------------- */
function scoreRing(score) {
  const ns = 'http://www.w3.org/2000/svg';
  const r = 52;
  const len = 2 * Math.PI * r;
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 120 120');
  svg.setAttribute('class', 'ring');
  svg.setAttribute('aria-hidden', 'true');
  const bg = document.createElementNS(ns, 'circle');
  const fg = document.createElementNS(ns, 'circle');
  [bg, fg].forEach((c) => {
    c.setAttribute('cx', '60'); c.setAttribute('cy', '60'); c.setAttribute('r', String(r));
  });
  bg.setAttribute('class', 'ring-bg');
  fg.setAttribute('class', `ring-fg ${score >= 70 ? 'ring-good' : score >= 40 ? 'ring-mid' : 'ring-bad'}`);
  fg.setAttribute('stroke-dasharray', String(len));
  fg.setAttribute('stroke-dashoffset', String(len * (1 - Math.max(0, Math.min(100, score)) / 100)));
  svg.append(bg, fg);
  return svg;
}

function renderSummary(session, onRestart) {
  const res = session.result;
  const score = Math.round(Number(res.score) || 0);
  const noticed = Array.isArray(res.noticed) ? res.noticed : [];
  const missed = Array.isArray(res.missed) ? res.missed : [];
  return h('section', { class: 'sim-result', 'aria-labelledby': 'sim-result-title' },
    h('h2', { id: 'sim-result-title', text: t('sim.result_title') }),
    h('div', { class: 'ring-wrap', role: 'img', 'aria-label': t('sim.score_label', { score }) },
      scoreRing(score),
      h('div', { class: 'ring-text' }, h('strong', { text: String(score) }), h('span', { text: '/100' }))),
    noticed.length ? h('div', { class: 'block' },
      h('h3', { text: t('sim.noticed') }),
      h('ul', { class: 'check-list good' }, noticed.map((n) => h('li', null, h('span', { 'aria-hidden': 'true' }, '✅ '), n.title)))) : null,
    missed.length ? h('div', { class: 'block' },
      h('h3', { text: t('sim.missed') }),
      h('ul', { class: 'check-list bad' }, missed.map((n) => h('li', null, h('span', { 'aria-hidden': 'true' }, '❌ '), n.title)))) : null,
    res.lesson ? h('div', { class: 'lesson' }, h('h3', null, h('span', { 'aria-hidden': 'true' }, '💡 '), t('sim.lesson')), h('p', { text: res.lesson })) : null,
    h('div', { class: 'action-stack' },
      h('button', { class: 'btn btn-primary btn-block', type: 'button', onclick: onRestart, text: t('sim.again') }),
      h('button', {
        class: 'btn btn-secondary btn-block', type: 'button',
        onclick: () => shareWithFeedback({
          title: 'ONeSafe',
          text: t('sim.share_text', { score, title: session.scenario_title || '' }),
          url: `${location.origin}${location.pathname}#/sim`
        })
      }, icon('share'), h('span', { text: t('sim.share') })),
      h('a', { class: 'btn btn-ghost btn-block', href: '#/sim', text: t('sim.other') })));
}

/* ---------------- чат ---------------- */
function renderChat(root, sessionId, ctx) {
  const session = readSession(sessionKey(sessionId), null);
  if (!session) {
    root.append(h('div', { class: 'sim-screen' },
      screenTitle('sim.title', '#/sim'),
      errorView({ code: 'sim_not_found' }, null),
      h('a', { class: 'btn btn-primary btn-block', href: '#/sim', text: t('sim.choose') })));
    return;
  }

  let busy = false;
  const save = () => writeSession(sessionKey(sessionId), session);
  // Реплика без ответа (запрос прервали перерисовкой или уходом) — считаем недоставленной.
  if (!session.finished && session.messages.length && session.messages[session.messages.length - 1].role === 'user') {
    session.messages.pop();
    save();
  }
  const log = h('div', { class: 'chat-log', role: 'log', 'aria-live': 'polite', 'aria-label': t('sim.chat_label') });
  const footer = h('div', { class: 'chat-footer' });
  // «О ситуации» и подсказка — первые элементы ленты: прокручиваются вместе с сообщениями
  const descKey = `sim.desc.${session.scenario_id}`;
  const desc = session.scenario_desc || (has(descKey) ? t(descKey) : '');
  const logHead = [
    desc ? h('div', { class: 'chat-intro' },
      h('p', { class: 'chat-intro-label', text: t('sim.about') }),
      h('p', { text: desc })) : null,
    h('p', { class: 'chat-note', text: t('sim.note') })
  ].filter(Boolean);

  function bubble(m) {
    return h('div', { class: `bubble bubble-${m.role === 'user' ? 'user' : 'bot'}` }, h('p', { text: m.text }));
  }

  function scrollDown() {
    requestAnimationFrame(() => {
      log.scrollTop = log.scrollHeight;
      if (!fullscreen) footer.scrollIntoView({ block: 'end', behavior: 'smooth' });
    });
  }

  /* ---------- телефон: чат на весь экран, как в мессенджере ----------
     Шапка чата сверху, сообщения прокручиваются посередине (прижаты к низу), поле ввода внизу.
     Высота и положение = видимая область (visualViewport), поэтому при открытой клавиатуре
     экран чата просто сжимается над ней и ничего не уезжает. */
  const mobileMq = window.matchMedia ? window.matchMedia('(max-width: 1023px)') : null;
  let fullscreen = false;
  let screenEl = null;
  const rootStyle = document.documentElement.style;

  // Самая большая высота экрана без клавиатуры — от неё считаем, открыта ли клавиатура
  // (некоторые браузеры уменьшают при клавиатуре и innerHeight, поэтому сравнивать с ним нельзя).
  let fullHeight = 0;
  const resetFullHeight = () => { fullHeight = 0; };

  function syncViewport() {
    if (!fullscreen) return;
    // iPhone прокручивает саму страницу, чтобы показать поле ввода, — тогда чат съезжает вверх,
    // а под полем появляется пустое место. Страница под чатом не прокручивается: возвращаем её.
    if (window.scrollY || window.scrollX) window.scrollTo(0, 0);
    const vv = window.visualViewport;
    const height = vv ? vv.height : window.innerHeight;
    fullHeight = Math.max(fullHeight, height, window.innerHeight);
    rootStyle.setProperty('--vv-top', `${vv ? vv.offsetTop : 0}px`);
    rootStyle.setProperty('--vv-h', `${height}px`);
    // клавиатура открыта — убираем нижний отступ под «полоску» iPhone, поле ввода прямо над клавиатурой
    screenEl.classList.toggle('kb-open', height < fullHeight * 0.8);
    // браузер мог сам сдвинуть экран чата, показывая поле ввода, — возвращаем на место
    if (screenEl.scrollTop) screenEl.scrollTop = 0;
    log.scrollTop = log.scrollHeight;
  }

  function applyMode() {
    const on = !!(mobileMq && mobileMq.matches) && !(session.finished && session.result);
    if (on === fullscreen) { syncViewport(); return; }
    fullscreen = on;
    screenEl.classList.toggle('chat-fullscreen', on);
    document.body.classList.toggle('chat-open', on);
    // анимация появления страницы (transform) сместила бы fixed-экран чата — отключаем её
    const wrap = screenEl.closest('.screen');
    if (wrap) wrap.style.animation = on ? 'none' : '';
    if (on) {
      syncViewport();
      window.scrollTo(0, 0);
    } else {
      rootStyle.removeProperty('--vv-top');
      rootStyle.removeProperty('--vv-h');
      screenEl.classList.remove('kb-open');
    }
  }

  const vv = window.visualViewport;
  if (vv) {
    vv.addEventListener('resize', syncViewport);
    vv.addEventListener('scroll', syncViewport);
  }
  window.addEventListener('resize', syncViewport);
  window.addEventListener('scroll', syncViewport);
  window.addEventListener('orientationchange', resetFullHeight);
  if (mobileMq) mobileMq.addEventListener ? mobileMq.addEventListener('change', applyMode) : mobileMq.addListener(applyMode);

  function teardown() {
    if (vv) {
      vv.removeEventListener('resize', syncViewport);
      vv.removeEventListener('scroll', syncViewport);
    }
    window.removeEventListener('resize', syncViewport);
    window.removeEventListener('scroll', syncViewport);
    window.removeEventListener('orientationchange', resetFullHeight);
    if (mobileMq) mobileMq.removeEventListener ? mobileMq.removeEventListener('change', applyMode) : mobileMq.removeListener(applyMode);
    document.body.classList.remove('chat-open');
    rootStyle.removeProperty('--vv-top');
    rootStyle.removeProperty('--vv-h');
  }

  // Поле ввода и кнопка создаются один раз: при отправке они не пересоздаются и не блокируются,
  // поэтому клавиатура не закрывается между сообщениями.
  const inputEl = h('input', {
    class: 'chat-input', type: 'text', enterkeyhint: 'send', autocomplete: 'off',
    placeholder: t('sim.placeholder'), 'aria-label': t('sim.placeholder')
  });
  // после появления клавиатуры держим последние сообщения в поле зрения
  // клавиатура выезжает с анимацией, а событие о новом размере приходит не во всех браузерах —
  // перепроверяем размер несколько раз
  inputEl.addEventListener('focus', () => { [0, 100, 300, 600, 1000].forEach((ms) => setTimeout(syncViewport, ms)); });
  inputEl.addEventListener('blur', () => { [100, 400].forEach((ms) => setTimeout(syncViewport, ms)); });
  const keepFocus = (e) => { if (document.activeElement === inputEl) e.preventDefault(); };
  const sendBtn = h('button', { class: 'send-btn', type: 'submit', 'aria-label': t('sim.send') }, icon('send'));
  sendBtn.addEventListener('pointerdown', keepFocus);
  const form = h('form', {
    class: 'chat-form',
    onsubmit: (e) => {
      e.preventDefault();
      if (busy) return;
      const value = inputEl.value;
      if (!value.trim()) return;
      inputEl.value = '';
      send(value, { fromInput: true });
    }
  }, inputEl, sendBtn);

  async function restart() {
    try {
      const res = await startSim(session.scenario_id, getLang(), { signal: ctx.signal });
      if (!ctx.alive()) return;
      writeSession(sessionKey(res.session_id), {
        ...session,
        recruiter_name: res.recruiter_name,
        messages: [{ role: 'bot', text: res.message }],
        finished: false,
        result: null
      });
      navigate(`/sim/${encodeURIComponent(res.session_id)}`);
    } catch (err) {
      if (!isAbort(err) && ctx.alive()) toast(errorMessage(err));
    }
  }

  const quick = h('div', { class: 'quick-replies' });

  function renderFooter() {
    if (session.finished && session.result) {
      if (document.activeElement === inputEl) inputEl.blur();
      footer.replaceChildren(renderSummary(session, restart));
      if (screenEl) applyMode(); // итог показываем обычной страницей с прокруткой
      return;
    }
    quick.replaceChildren(...QUICK_REPLIES.map((key) => {
      const chip = h('button', { class: 'chip', type: 'button', disabled: busy, onclick: () => send(t(key)) }, t(key));
      chip.addEventListener('pointerdown', keepFocus);
      return chip;
    }));
    sendBtn.disabled = busy;
    if (!footer.contains(form)) footer.replaceChildren(quick, form);
  }

  function renderLog(extra) {
    log.replaceChildren(...logHead, ...session.messages.map(bubble), ...(extra || []));
    scrollDown();
  }

  async function send(text, { fromInput = false } = {}) {
    const msg = String(text || '').trim();
    if (!msg || busy || session.finished) return;
    busy = true;
    session.messages.push({ role: 'user', text: msg });
    save();
    const typing = h('div', { class: 'bubble bubble-bot typing', 'aria-label': t('sim.typing') },
      h('span', { class: 'dots', 'aria-hidden': 'true' }, h('i'), h('i'), h('i')),
      h('span', { class: 'typing-text', text: t('sim.typing') }));
    renderLog([typing]);
    renderFooter();
    try {
      const res = await sendSimMessage(sessionId, msg, { signal: ctx.signal });
      if (!ctx.alive()) return;
      session.messages.push({ role: 'bot', text: res.reply });
      session.finished = !!res.finished;
      session.result = res.finished ? res.result : null;
      save();
      busy = false;
      renderLog();
      renderFooter();
      if (session.finished) scrollDown();
    } catch (err) {
      if (isAbort(err) || !ctx.alive()) return;
      busy = false;
      // Сообщение не доставлено — убираем его, чтобы повторить.
      session.messages.pop();
      save();
      if (fromInput && !inputEl.value) inputEl.value = msg;
      renderLog([errorView(err, () => { if (fromInput && inputEl.value === msg) inputEl.value = ''; send(msg, { fromInput }); })]);
      renderFooter();
    }
  }

  screenEl = h('div', { class: 'chat-screen' },
    h('div', { class: 'chat-header' },
      h('a', { class: 'back-link', href: '#/sim', 'aria-label': t('common.back') }, icon('back')),
      h('span', { class: 'avatar', 'aria-hidden': 'true', text: session.emoji || '🧑' }),
      h('div', { class: 'chat-who' },
        h('h1', { text: session.recruiter_name || '' }),
        h('p', { class: 'muted', text: session.scenario_title || '' }))),
    log,
    footer);
  // экран чата никогда не прокручивается сам — прокручивается только лента сообщений
  screenEl.addEventListener('scroll', () => { if (screenEl.scrollTop) screenEl.scrollTop = 0; });
  root.append(screenEl);
  applyMode();
  renderLog();
  renderFooter();
  return teardown;
}

export function render(root, params, ctx) {
  if (params && params[0]) return renderChat(root, params[0], ctx);
  return renderList(root, ctx);
}
