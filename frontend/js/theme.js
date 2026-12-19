// Светлая / тёмная / системная тема. Атрибут data-theme на <html>, выбор хранится в localStorage.
// Первичная установка темы (без «мигания») делается инлайн-скриптом в <head>, этот модуль — дальнейшее управление.

const STORAGE_KEY = 'onesafe.theme';
const THEME_COLORS = { light: '#47061b', dark: '#141012' };
const PREFS = ['system', 'light', 'dark'];
const listeners = new Set();
const media = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;

export function getThemePref() {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return PREFS.includes(v) ? v : 'system';
  } catch (e) {
    return 'system';
  }
}

export function effectiveTheme(pref = getThemePref()) {
  if (pref === 'light' || pref === 'dark') return pref;
  return media && media.matches ? 'dark' : 'light';
}

function apply() {
  const pref = getThemePref();
  const root = document.documentElement;
  if (pref === 'system') root.removeAttribute('data-theme');
  else root.setAttribute('data-theme', pref);
  const eff = effectiveTheme(pref);
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', THEME_COLORS[eff]);
  listeners.forEach((fn) => fn(eff, pref));
}

export function setThemePref(pref) {
  if (!PREFS.includes(pref)) return;
  try { localStorage.setItem(STORAGE_KEY, pref); } catch (e) { /* хранилище недоступно */ }
  apply();
}

export function toggleTheme() {
  setThemePref(effectiveTheme() === 'dark' ? 'light' : 'dark');
}

export function onThemeChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function initTheme() {
  apply();
  if (media) {
    const onChange = () => { if (getThemePref() === 'system') apply(); };
    if (media.addEventListener) media.addEventListener('change', onChange);
    else if (media.addListener) media.addListener(onChange);
  }
}

// Значение CSS-переменной (для графиков Chart.js).
export function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}
