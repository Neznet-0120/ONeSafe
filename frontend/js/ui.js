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

// Инлайн-SVG иконки: набор Lucide (https://lucide.dev), lucide-static v1.94.0.
// ISC License. Copyright (c) 2026 Lucide Icons and Contributors.
// Permission to use, copy, modify, and/or distribute this software for any purpose with or without fee
// is hereby granted, provided that the above copyright notice and this permission notice appear in all copies.
// Каждая иконка — список элементов [тег, атрибуты] внутри viewBox 0 0 24 24 (stroke = currentColor).
const ICONS = {
  check: [['path', { d: 'M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z' }], ['path', { d: 'm9 12 2 2 4-4' }]], // shield-check
  sim: [['path', { d: 'M16 10a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 14.286V4a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z' }], ['path', { d: 'M20 9a2 2 0 0 1 2 2v10.286a.71.71 0 0 1-1.212.502l-2.202-2.202A2 2 0 0 0 17.172 19H10a2 2 0 0 1-2-2v-1' }]], // messages-square
  report: [['path', { d: 'M4 22V4a1 1 0 0 1 .4-.8A6 6 0 0 1 8 2c3 0 5 2 7.333 2q2 0 3.067-.8A1 1 0 0 1 20 4v10a1 1 0 0 1-.4.8A6 6 0 0 1 16 16c-3 0-5-2-8-2a6 6 0 0 0-4 1.528' }]], // flag
  more: [['circle', { cx: '12', cy: '12', r: '1' }], ['circle', { cx: '19', cy: '12', r: '1' }], ['circle', { cx: '5', cy: '12', r: '1' }]], // ellipsis
  back: [['path', { d: 'm15 18-6-6 6-6' }]], // chevron-left
  paste: [['path', { d: 'M12 14h8' }], ['path', { d: 'M16 4h2a2 2 0 0 1 2 2v2.37' }], ['path', { d: 'm17 17 3-3-3-3' }], ['path', { d: 'M8 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-.37' }], ['rect', { x: '8', y: '2', width: '8', height: '4', rx: '1' }]], // clipboard-paste
  image: [['rect', { width: '18', height: '18', x: '3', y: '3', rx: '2', ry: '2' }], ['circle', { cx: '9', cy: '9', r: '2' }], ['path', { d: 'm21 15-3.086-3.086a2 2 0 0 0-2.828 0L6 21' }]], // image
  mic: [['path', { d: 'M12 19v3' }], ['path', { d: 'M19 10v2a7 7 0 0 1-14 0v-2' }], ['rect', { x: '9', y: '2', width: '6', height: '13', rx: '3' }]], // mic
  copy: [['rect', { width: '14', height: '14', x: '8', y: '8', rx: '2', ry: '2' }], ['path', { d: 'M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2' }]], // copy
  download: [['path', { d: 'M12 15V3' }], ['path', { d: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4' }], ['path', { d: 'm7 10 5 5 5-5' }]], // download
  share: [['path', { d: 'M12 2v13' }], ['path', { d: 'm16 6-4-4-4 4' }], ['path', { d: 'M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8' }]], // share
  bolt: [['path', { d: 'M15.914 4a1.5 1.5 0 0 0-2.474-1.561l-9 9A1.5 1.5 0 0 0 5.5 14h4.002a.5.5 0 0 1 .471.666L8.086 20a1.5 1.5 0 0 0 2.475 1.56l9-9A1.5 1.5 0 0 0 18.5 10h-3.997a.5.5 0 0 1-.472-.667z' }]], // zap
  eyeoff: [['path', { d: 'M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.8 10.8 0 0 1-1.444 2.49' }], ['path', { d: 'M14.084 14.158a3 3 0 0 1-4.242-4.242' }], ['path', { d: 'M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143' }], ['path', { d: 'm2 2 20 20' }]], // eye-off
  diamond: [['path', { d: 'M10.5 3 8 9l4 13 4-13-2.5-6' }], ['path', { d: 'M17 3a2 2 0 0 1 1.6.8l3 4a2 2 0 0 1 .013 2.382l-7.99 10.986a2 2 0 0 1-3.247 0l-7.99-10.986A2 2 0 0 1 2.4 7.8l2.998-3.997A2 2 0 0 1 7 3z' }], ['path', { d: 'M2 9h20' }]], // gem
  chat: [['path', { d: 'M22 17a2 2 0 0 1-2 2H6.828a2 2 0 0 0-1.414.586l-2.202 2.202A.71.71 0 0 1 2 21.286V5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2z' }]], // message-square
  worker: [['path', { d: 'M11 15h2a2 2 0 1 0 0-4h-3c-.6 0-1.1.2-1.4.6L3 17' }], ['path', { d: 'm7 21 1.6-1.4c.3-.4.8-.6 1.4-.6h4c1.1 0 2.1-.4 2.8-1.2l4.6-4.4a2 2 0 0 0-2.75-2.91l-4.2 3.9' }], ['path', { d: 'm2 16 6 6' }], ['circle', { cx: '16', cy: '9', r: '2.9' }], ['circle', { cx: '6', cy: '5', r: '3' }]], // hand-coins
  plane: [['path', { d: 'M2 22h20' }], ['path', { d: 'M6.36 17.4 4 17l-2-4 1.1-.55a2 2 0 0 1 1.8 0l.17.1a2 2 0 0 0 1.8 0L8 12 5 6l.9-.45a2 2 0 0 1 2.09.2l4.02 3a2 2 0 0 0 2.1.2l4.19-2.06a2.4 2.4 0 0 1 1.73-.17L21 7a1.4 1.4 0 0 1 .87 1.99l-.38.76c-.23.46-.6.84-1.07 1.08L7.58 17.2a2 2 0 0 1-1.22.18Z' }]], // plane-takeoff
  bed: [['path', { d: 'M2 20v-8a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v8' }], ['path', { d: 'M4 10V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4' }], ['path', { d: 'M12 4v6' }], ['path', { d: 'M2 18h20' }]], // bed-double
  smartphone: [['rect', { x: '6', y: '2', width: '12', height: '20', rx: '2', ry: '2' }], ['path', { d: 'M12 18h.01' }]], // smartphone
  phone: [['path', { d: 'M13.832 16.568a1 1 0 0 0 1.213-.303l.355-.465A2 2 0 0 1 17 15h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2A18 18 0 0 1 2 4a2 2 0 0 1 2-2h3a2 2 0 0 1 2 2v3a2 2 0 0 1-.8 1.6l-.468.351a1 1 0 0 0-.292 1.233 14 14 0 0 0 6.392 6.384' }]], // phone
  globe: [['circle', { cx: '12', cy: '12', r: '10' }], ['path', { d: 'M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20' }], ['path', { d: 'M2 12h20' }]], // globe
  card: [['rect', { width: '20', height: '14', x: '2', y: '5', rx: '2' }], ['line', { x1: '2', x2: '22', y1: '10', y2: '10' }], ['path', { d: 'M6 14h2' }]], // credit-card
  help: [['circle', { cx: '12', cy: '12', r: '10' }], ['path', { d: 'M9 9.5a3 2.5 0 0 1 6 0c0 2-2 2-3 3.5' }], ['path', { d: 'M12 17h.01' }]], // circle-help
  settings: [['path', { d: 'M9.671 4.136a2.34 2.34 0 0 1 4.659 0 2.34 2.34 0 0 0 3.319 1.915 2.34 2.34 0 0 1 2.33 4.033 2.34 2.34 0 0 0 0 3.831 2.34 2.34 0 0 1-2.33 4.033 2.34 2.34 0 0 0-3.319 1.915 2.34 2.34 0 0 1-4.659 0 2.34 2.34 0 0 0-3.32-1.915 2.34 2.34 0 0 1-2.33-4.033 2.34 2.34 0 0 0 0-3.831A2.34 2.34 0 0 1 6.35 6.051a2.34 2.34 0 0 0 3.319-1.915' }], ['circle', { cx: '12', cy: '12', r: '3' }]], // settings
  lock: [['rect', { width: '18', height: '11', x: '3', y: '11', rx: '2', ry: '2' }], ['path', { d: 'M7 11V7a5 5 0 0 1 10 0v4' }]], // lock
  chevron: [['path', { d: 'm9 18 6-6-6-6' }]], // chevron-right
  send: [['path', { d: 'M10.03 15.76a3 3 0 0 0-1.8-1.8l-5.71-2.08a1 1 0 0 1 .1-1.8l17-7a1 1 0 0 1 1.3 1.3l-7 17a1 1 0 0 1-1.86-.04z' }], ['path', { d: 'M20.7 3.3 9.34 14.66' }]], // send
  close: [['path', { d: 'M18 6 6 18' }], ['path', { d: 'm6 6 12 12' }]], // x
  speaker: [['path', { d: 'M11 4.702a.705.705 0 0 0-1.203-.498L6.413 7.587A1.4 1.4 0 0 1 5.416 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.416a1.4 1.4 0 0 1 .997.413l3.383 3.384A.705.705 0 0 0 11 19.298z' }], ['path', { d: 'M16 9a5 5 0 0 1 0 6' }], ['path', { d: 'M19.364 18.364a9 9 0 0 0 0-12.728' }]], // volume-2
  whatsapp: [['path', { d: 'M2.992 16.342a2 2 0 0 1 .094 1.167l-1.065 3.29a1 1 0 0 0 1.236 1.168l3.413-.998a2 2 0 0 1 1.099.092 10 10 0 1 0-4.777-4.719' }]], // message-circle
};

export function icon(name, cls = 'icon') {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('class', cls);
  svg.setAttribute('aria-hidden', 'true');
  svg.setAttribute('focusable', 'false');
  (ICONS[name] || []).forEach(([tag, attrs]) => {
    const el = document.createElementNS(ns, tag);
    Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
    svg.appendChild(el);
  });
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
