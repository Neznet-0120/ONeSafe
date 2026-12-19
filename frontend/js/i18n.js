// Переводы интерфейса. Все тексты — в i18n/*.json (плоские ключи вида "risk.high").
// Если ключа нет в выбранном языке — берём из ru.

import { loadTranslations } from './api.js';

export const LANGS = ['tg', 'ru', 'en'];
const DEFAULT_LANG = 'tg';
const FALLBACK_LANG = 'ru';
const STORAGE_KEY = 'onesafe.lang';

let current = readStoredLang();
let dict = {};
let fallback = {};
const listeners = new Set();

function readStoredLang() {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return LANGS.includes(v) ? v : DEFAULT_LANG;
  } catch (e) {
    return DEFAULT_LANG;
  }
}

// Кука lang нужна бэкенду для «Поделиться» (/share-target): там нет JS, только форма.
function setLangCookie(lang) {
  try { document.cookie = `lang=${lang}; path=/; max-age=31536000; SameSite=Lax`; } catch (e) { /* без куки — таджикский */ }
}
setLangCookie(current);

function storeLang(lang) {
  try { localStorage.setItem(STORAGE_KEY, lang); } catch (e) { /* хранилище недоступно */ }
  setLangCookie(lang);
}

export function getLang() {
  return current;
}

async function load(lang) {
  try {
    return await loadTranslations(lang);
  } catch (e) {
    return null;
  }
}

export async function initI18n() {
  fallback = (await load(FALLBACK_LANG)) || {};
  if (current === FALLBACK_LANG) {
    dict = fallback;
  } else {
    const d = await load(current);
    if (d) dict = d;
    else { current = FALLBACK_LANG; dict = fallback; }
  }
  document.documentElement.lang = current;
}

export async function setLang(lang) {
  if (!LANGS.includes(lang) || lang === current) return;
  const d = lang === FALLBACK_LANG ? fallback : await load(lang);
  if (!d) return;
  current = lang;
  dict = d;
  storeLang(lang);
  document.documentElement.lang = lang;
  applyI18n(document);
  listeners.forEach((fn) => fn(lang));
}

export function onLangChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function has(key) {
  return Object.prototype.hasOwnProperty.call(dict, key) || Object.prototype.hasOwnProperty.call(fallback, key);
}

export function t(key, params) {
  let s = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key]
    : Object.prototype.hasOwnProperty.call(fallback, key) ? fallback[key] : key;
  if (params) {
    s = s.replace(/\{(\w+)\}/g, (m, name) => (params[name] !== undefined ? String(params[name]) : m));
  }
  return s;
}

// Заполняет элементы с атрибутами data-i18n, data-i18n-placeholder, data-i18n-aria-label, data-i18n-title.
export function applyI18n(root = document) {
  root.querySelectorAll('[data-i18n]').forEach((el) => { el.textContent = t(el.dataset.i18n); });
  root.querySelectorAll('[data-i18n-placeholder]').forEach((el) => { el.placeholder = t(el.dataset.i18nPlaceholder); });
  root.querySelectorAll('[data-i18n-aria-label]').forEach((el) => { el.setAttribute('aria-label', t(el.dataset.i18nAriaLabel)); });
  root.querySelectorAll('[data-i18n-title]').forEach((el) => { el.title = t(el.dataset.i18nTitle); });
  const titleKey = document.documentElement.dataset.titleKey;
  if (titleKey) document.title = t(titleKey);
}
