// Общие помощники интерфейса: создание элементов, состояния загрузки/ошибки/пусто,
// копирование, «Поделиться», озвучка, форматирование.

import { t, has, getLang } from './i18n.js';

/* ---------- создание DOM без innerHTML (данные с сервера не исполняются как HTML) ---------- */
export function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  if (attrs) {
    Object.entries(attrs).forEach(([k, v]) => {
      if (v === null || v === undefined || v === false) return;
      if (k === 'class') el.className = v;
      else if (k === 'text') el.textContent = v;
      else if (k === 'dataset') Object.assign(el.dataset, v);
      else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
      else if (k in el && typeof v !== 'string') el[k] = v;
      else el.setAttribute(k, v === true ? '' : v);
    });
  }
  appendChildren(el, children);
  return el;
}

function appendChildren(el, children) {
  children.forEach((c) => {
    if (c === null || c === undefined || c === false) return;
    if (Array.isArray(c)) appendChildren(el, c);
    else el.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  });
}

export function clear(el) {
  while (el.firstChild) el.removeChild(el.firstChild);
  return el;
}

// Инлайн-SVG иконки (stroke = currentColor).
const ICONS = {
  check: 'M12 3l7 3v6c0 4.5-3 7.7-7 9-4-1.3-7-4.5-7-9V6l7-3z M9 12l2 2 4-4',
  sim: 'M4 5h16v11H8l-4 4V5z M8 9h8 M8 12h5',
  report: 'M5 21V4 M5 4h11l-2 4 2 4H5',
  more: 'M5 12h.01 M12 12h.01 M19 12h.01',
  back: 'M15 5l-7 7 7 7',
  paste: 'M9 4h6v3H9z M7 5H5v16h14V5h-2',
  image: 'M4 5h16v14H4z M4 16l5-5 4 4 3-3 4 4 M15 9h.01',
  mic: 'M12 3a3 3 0 0 1 3 3v6a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3z M5 11a7 7 0 0 0 14 0 M12 18v3',
  copy: 'M8 8h12v12H8z M4 16V4h12',
  download: 'M12 4v11 M7 10l5 5 5-5 M5 20h14',
  share: 'M12 3v12 M7 8l5-5 5 5 M5 13v7h14v-7',
  bolt: 'M13 2L4 14h7l-1 8 9-12h-7z',
  eyeoff: 'M3 3l18 18 M10.6 6.1A9.8 9.8 0 0 1 12 6c5 0 9 6 9 6a17 17 0 0 1-3 3.4 M6.6 7.6C4.3 9.1 3 12 3 12s4 6 9 6a8.6 8.6 0 0 0 4.4-1.2 M9.9 10a3 3 0 0 0 4.1 4.1',
  diamond: 'M6 4h12l4 6-10 11L2 10z M2 10h20 M9 4l3 6 3-6 M12 10v11',
  chat: 'M4 5h16v11H8l-4 4V5z',
  worker: 'M9 3a3 3 0 1 1 0 6 3 3 0 0 1 0-6z M3 21v-1a6 6 0 0 1 9.5-4.9 M17.5 13a3.5 3.5 0 1 1 0 7 3.5 3.5 0 0 1 0-7z M17.5 15v3',
  plane: 'M2 20h20 M3.5 14.5l2.2 2.6L19.5 11.6a1.8 1.8 0 0 0-1.3-3.4L13 10 7 5.6l-2 .8 3.6 5.1-3.6 1.3-2-1.2-1.5.6z',
  bed: 'M3 6v14 M3 16h18v4 M21 16v-3a3 3 0 0 0-3-3h-7v6 M5.5 12.5a1.5 1.5 0 1 0 3 0 1.5 1.5 0 0 0-3 0z',
  smartphone: 'M7 2h10a1 1 0 0 1 1 1v18a1 1 0 0 1-1 1H7a1 1 0 0 1-1-1V3a1 1 0 0 1 1-1z M11 18h2',
  phone: 'M5 4h4l2 5-3 2a11 11 0 0 0 5 5l2-3 5 2v4a2 2 0 0 1-2 2A17 17 0 0 1 3 6a2 2 0 0 1 2-2z',
  globe: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z M3 12h18 M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z',
  card: 'M3 6h18v12H3z M3 10h18 M7 15h3',
  help: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.7.3-1 .9-1 1.7 M12 17h.01',
  settings: 'M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z M19 12a7 7 0 0 0-.1-1.2l2-1.6-2-3.4-2.4 1a7 7 0 0 0-2-1.2L14 3h-4l-.5 2.6a7 7 0 0 0-2 1.2l-2.4-1-2 3.4 2 1.6a7 7 0 0 0 0 2.4l-2 1.6 2 3.4 2.4-1a7 7 0 0 0 2 1.2L10 21h4l.5-2.6a7 7 0 0 0 2-1.2l2.4 1 2-3.4-2-1.6c.1-.4.1-.8.1-1.2z',
  lock: 'M6 11h12v10H6z M8 11V7a4 4 0 0 1 8 0v4',
  chevron: 'M9 5l7 7-7 7',
  send: 'M4 12l16-8-6 16-2-6-8-2z',
  close: 'M6 6l12 12 M18 6L6 18',
  speaker: 'M4 9h4l5-4v14l-5-4H4z M16 9a4 4 0 0 1 0 6 M18.5 6.5a8 8 0 0 1 0 11',
  whatsapp: 'M4 20l1.3-4A8 8 0 1 1 8 18.7L4 20z M9 9c0 3 3 6 6 6l1-1.5-2-1-1 1c-1-.5-2-1.5-2.5-2.5l1-1-1-2L9 9z'
};

export function icon(name, cls = 'icon') {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', cls);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const path = document.createElementNS(ns, 'path');
  path.setAttribute('d', ICONS[name] || '');
  svg.appendChild(path);
  return svg;
}

// Иконка переключателя темы: круг, левая половина закрашена.
export function themeIcon() {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', 'icon theme-icon');
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  const ring = document.createElementNS(ns, 'circle');
  ring.setAttribute('cx', '12'); ring.setAttribute('cy', '12'); ring.setAttribute('r', '8');
  const half = document.createElementNS(ns, 'path');
  half.setAttribute('d', 'M12 4a8 8 0 0 0 0 16z');
  half.setAttribute('fill', 'currentColor');
  half.setAttribute('stroke', 'none');
  svg.append(ring, half);
  return svg;
}

/* ---------- риск ---------- */
export const RISK_ICONS = { high: '🔴', medium: '🟡', low: '🟢', unknown: '⚪' };
export const RISK_LEVELS = ['high', 'medium', 'low', 'unknown'];

export function riskLevel(level) {
  return RISK_LEVELS.includes(level) ? level : 'unknown';
}

/* ---------- ошибки ---------- */
export function errorMessage(err) {
  const code = err && err.code ? err.code : 'server_error';
  if (has(`error.${code}`)) return t(`error.${code}`);
  if (err && err.message) return err.message;
  return t('error.server_error');
}

export function isAbort(err) {
  return !!err && err.code === 'aborted';
}

/* ---------- состояния экранов ---------- */
export function loadingView(textKey = 'common.loading') {
  return h('div', { class: 'state state-loading', role: 'status', 'aria-live': 'polite' },
    h('span', { class: 'spinner', 'aria-hidden': 'true' }),
    h('p', { text: t(textKey) }));
}

export function skeletonView(lines = 3) {
  const items = [];
  for (let i = 0; i < lines; i += 1) items.push(h('div', { class: 'skeleton' }));
  return h('div', { class: 'skeleton-group', role: 'status', 'aria-label': t('common.loading') }, items);
}

export function errorView(err, onRetry) {
  return h('div', { class: 'state state-error', role: 'alert' },
    h('div', { class: 'state-emoji', 'aria-hidden': 'true', text: err && (err.code === 'offline' || err.code === 'network') ? '📡' : '⚠️' }),
    h('p', { text: errorMessage(err) }),
    onRetry ? h('button', { class: 'btn btn-secondary', type: 'button', onclick: onRetry, text: t('common.retry') }) : null);
}

export function emptyView(textKey) {
  return h('div', { class: 'state state-empty' },
    h('div', { class: 'state-emoji', 'aria-hidden': 'true', text: '🗂️' }),
    h('p', { text: t(textKey) }));
}

/* ---------- шапка экрана ---------- */
// Заголовок страницы: [назад] Заголовок [значок-плашка] + серый подзаголовок.
// Стрелка «назад» к меню «Ещё» (back-top) на десктопе скрыта — там есть боковая панель.
export function pageHead({ title, badge, badgeIcon, badgeNode, lead, backHref, backTop = true }) {
  const pill = badgeNode || (badge
    ? h('span', { class: 'page-badge' }, badgeIcon ? icon(badgeIcon) : null, h('span', { text: badge }))
    : null);
  return h('header', { class: 'page-head' },
    h('div', { class: 'page-head-row' },
      backHref ? h('a', { class: `back-link${backTop ? ' back-top' : ''}`, href: backHref, 'aria-label': t('common.back') }, icon('back')) : null,
      h('h1', { text: title }),
      pill),
    lead ? h('p', { class: 'page-lead', text: lead }) : null);
}

export function screenTitle(titleKey, backHref) {
  return h('div', { class: 'screen-title' },
    backHref ? h('a', { class: 'back-link', href: backHref, 'aria-label': t('common.back') }, icon('back')) : null,
    h('h1', { text: t(titleKey) }));
}

/* ---------- уведомление ---------- */
let toastTimer = null;
export function toast(message) {
  let el = document.getElementById('toast');
  if (!el) {
    el = h('div', { id: 'toast', class: 'toast', role: 'status', 'aria-live': 'polite' });
    document.body.appendChild(el);
  }
  el.textContent = message;
  el.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
}

/* ---------- буфер обмена и «Поделиться» ---------- */
export async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) { /* пробуем запасной способ */ }
  try {
    const ta = h('textarea', { class: 'visually-hidden', readonly: true });
    ta.value = text;
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, text.length);
    const ok = document.execCommand('copy');
    ta.remove();
    return ok;
  } catch (e) {
    return false;
  }
}

// Возвращает 'shared' | 'copied' | 'cancelled' | 'failed'.
export async function shareText({ title, text, url }) {
  if (navigator.share) {
    try {
      await navigator.share({ title, text, url });
      return 'shared';
    } catch (e) {
      if (e && e.name === 'AbortError') return 'cancelled';
    }
  }
  const ok = await copyText([text, url].filter(Boolean).join('\n'));
  return ok ? 'copied' : 'failed';
}

export async function shareWithFeedback(data) {
  const res = await shareText(data);
  if (res === 'copied') toast(t('common.share_copied'));
  else if (res === 'failed') toast(t('common.copy_failed'));
}

/* ---------- озвучка ---------- */
const VOICE_KEY = 'onesafe.voice';

export function voiceSupported() {
  return 'speechSynthesis' in window && typeof window.SpeechSynthesisUtterance === 'function';
}

export function getVoiceEnabled() {
  try { return localStorage.getItem(VOICE_KEY) !== 'off'; } catch (e) { return true; }
}

export function setVoiceEnabled(on) {
  try { localStorage.setItem(VOICE_KEY, on ? 'on' : 'off'); } catch (e) { /* хранилище недоступно */ }
  if (!on) stopSpeaking();
}

function findVoice(prefix) {
  const voices = window.speechSynthesis.getVoices();
  return voices.find((v) => v.lang && v.lang.toLowerCase().startsWith(prefix)) || null;
}

// Если голоса для таджикского нет — читаем на русском.
export function speak(text, lang = getLang()) {
  if (!voiceSupported() || !text) return;
  const synth = window.speechSynthesis;
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text);
  let voice = findVoice(lang);
  let voiceLang = lang === 'tg' ? 'tg-TJ' : lang === 'en' ? 'en-US' : 'ru-RU';
  if (!voice && lang === 'tg') {
    voice = findVoice('ru');
    voiceLang = 'ru-RU';
  }
  if (voice) u.voice = voice;
  u.lang = voice ? voice.lang : voiceLang;
  u.rate = 0.95;
  synth.speak(u);
}

export function stopSpeaking() {
  if (voiceSupported()) window.speechSynthesis.cancel();
}

/* ---------- форматирование ---------- */
function locale() {
  const lang = getLang();
  const wanted = lang === 'tg' ? 'tg-TJ' : lang === 'en' ? 'en-GB' : 'ru-RU';
  try {
    return Intl.DateTimeFormat.supportedLocalesOf([wanted]).length ? wanted : 'ru-RU';
  } catch (e) {
    return 'ru-RU';
  }
}

export function formatDate(iso, withTime = false) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const opts = withTime
    ? { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }
    : { day: 'numeric', month: 'long', year: 'numeric' };
  try {
    return new Intl.DateTimeFormat(locale(), opts).format(d);
  } catch (e) {
    return d.toISOString().slice(0, withTime ? 16 : 10).replace('T', ' ');
  }
}

export function formatDayMonth(isoDate) {
  const d = new Date(`${isoDate}T12:00:00Z`);
  if (Number.isNaN(d.getTime())) return String(isoDate || '');
  try {
    return new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(d);
  } catch (e) {
    return String(isoDate).slice(5);
  }
}

export function formatNumber(n) {
  try {
    return new Intl.NumberFormat(locale()).format(n);
  } catch (e) {
    return String(n);
  }
}

// Множественное число: ключи вида "base.one", "base.few", "base.many", "base.other".
export function plural(baseKey, n) {
  let rule = 'other';
  try {
    const lang = getLang();
    rule = new Intl.PluralRules(lang === 'tg' ? 'tg' : lang).select(n);
  } catch (e) { /* остаётся other */ }
  const key = has(`${baseKey}.${rule}`) ? `${baseKey}.${rule}` : `${baseKey}.other`;
  return t(key, { n: formatNumber(n) });
}

export function schemeLabel(code) {
  return has(`scheme.${code}`) ? t(`scheme.${code}`) : (code ? t('scheme.other') : '—');
}

export function channelLabel(code) {
  return has(`channel.${code}`) ? t(`channel.${code}`) : (code || '—');
}

export function isStandalone() {
  return (window.matchMedia && window.matchMedia('(display-mode: standalone)').matches) || window.navigator.standalone === true;
}

export function isIOS() {
  const ua = navigator.userAgent || '';
  return /iPad|iPhone|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}
