// Точка входа приложения ONeSafe.

import { initI18n, applyI18n, setLang, getLang, onLangChange, t } from './i18n.js';
import { initTheme, toggleTheme, effectiveTheme, onThemeChange } from './theme.js';
import { startRouter, refresh } from './router.js';
import { icon, themeIcon, errorView, stopSpeaking } from './ui.js';
import { state, readLocal, ONBOARDED_KEY } from './store.js';

import * as onboarding from './screens/onboarding.js';
import * as check from './screens/check.js';
import * as result from './screens/result.js';
import * as report from './screens/report.js';
import * as pay from './screens/pay.js';
import * as sim from './screens/sim.js';
import * as more from './screens/more.js';
import * as before from './screens/before.js';
import * as help from './screens/help.js';
import * as settings from './screens/settings.js';
import * as privacy from './screens/privacy.js';

const onError = (root, err) => {
  root.replaceChildren(errorView(err, () => refresh()));
};

const ROUTES = [
  { pattern: /^\/onboarding$/, screen: onboarding, tab: null },
  { pattern: /^\/check(?:\?.*)?$/, screen: check, tab: 'check' }, // ?error=… — после «Поделиться»
  { pattern: /^\/result\/([^/]+)$/, screen: result, tab: 'check' },
  { pattern: /^\/report$/, screen: report, tab: 'report' },
  { pattern: /^\/pay$/, screen: pay, tab: 'more' },
  { pattern: /^\/sim$/, screen: sim, tab: 'sim' },
  { pattern: /^\/sim\/([^/]+)$/, screen: sim, tab: 'sim' },
  { pattern: /^\/more$/, screen: more, tab: 'more' },
  { pattern: /^\/before$/, screen: before, tab: 'more' },
  { pattern: /^\/before\/([A-Za-z]{2})$/, screen: before, tab: 'more' },
  { pattern: /^\/help$/, screen: help, tab: 'more' },
  { pattern: /^\/settings$/, screen: settings, tab: 'more' },
  { pattern: /^\/privacy$/, screen: privacy, tab: 'more' }
].map((r) => ({ ...r, onError }));

function onboarded() {
  return readLocal(ONBOARDED_KEY, false) === true;
}

function setupHeader() {
  document.querySelectorAll('.lang-switch [data-lang]').forEach((btn) => {
    btn.addEventListener('click', () => setLang(btn.dataset.lang));
  });
  const toggle = document.getElementById('theme-toggle');
  toggle.replaceChildren(themeIcon());
  toggle.addEventListener('click', toggleTheme);
  updateHeader();
}

function updateHeader() {
  const lang = getLang();
  document.querySelectorAll('.lang-switch [data-lang]').forEach((btn) => {
    btn.setAttribute('aria-pressed', String(btn.dataset.lang === lang));
  });
  document.getElementById('theme-toggle').dataset.theme = effectiveTheme();
}

function setupNav() {
  document.querySelectorAll('#bottom-nav [data-icon]').forEach((a) => {
    a.insertBefore(icon(a.dataset.icon), a.firstChild);
  });
}

function highlightTab(path, route) {
  const tab = route ? route.tab : null;
  document.body.classList.toggle('no-nav', !tab);
  document.querySelectorAll('#bottom-nav [data-tab], #bottom-nav [data-path]').forEach((a) => {
    const active = a.dataset.path
      ? path === a.dataset.path || path.startsWith(`${a.dataset.path}/`)
      : a.dataset.tab === tab;
    a.classList.toggle('active', active);
    if (active) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  });
}

function setupOffline() {
  const banner = document.getElementById('offline-banner');
  const update = () => { banner.hidden = navigator.onLine !== false; };
  window.addEventListener('online', update);
  window.addEventListener('offline', update);
  update();
}

function setupInstallPrompt() {
  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    state.deferredInstall = e;
    document.dispatchEvent(new CustomEvent('onesafe:installable'));
  });
  window.addEventListener('appinstalled', () => {
    state.deferredInstall = null;
    document.dispatchEvent(new CustomEvent('onesafe:installable'));
  });
}

function registerServiceWorker() {
  if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('sw.js').catch(() => { /* офлайн-режим недоступен, приложение работает и без него */ });
  });
}

async function boot() {
  initTheme();
  setupInstallPrompt();
  registerServiceWorker();
  await initI18n();
  applyI18n(document);
  setupHeader();
  setupNav();
  setupOffline();

  onThemeChange(updateHeader);
  onLangChange(() => {
    stopSpeaking();
    updateHeader();
    refresh();
  });

  startRouter({
    routes: ROUTES,
    outlet: document.getElementById('main'),
    fallback: '/check',
    beforeEach: (path) => {
      if (path === '/' || path === '') return onboarded() ? '/check' : '/onboarding';
      return null;
    },
    afterEach: (path, route) => {
      stopSpeaking();
      highlightTab(path, route);
    }
  });
}

boot().catch(() => {
  const main = document.getElementById('main');
  main.replaceChildren(errorView({ code: 'server_error' }, () => location.reload()));
  document.title = t('app.title');
});
