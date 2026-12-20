// Service worker ONeSafe: кэширует только статику (HTML, CSS, JS, i18n, иконки) для офлайн-открытия.
// Запросы к /api/ и /share-target НЕ кэшируются и НЕ перехватываются.
// При изменении файлов меняйте версию кэша: onesafe-v18 → onesafe-v19.

const CACHE = 'onesafe-v18';

const STATIC = [
  './',
  'index.html',
  'manifest.json',
  'css/app.css',
  'js/config.js',
  'js/api.js',
  'js/mock.js',
  'js/i18n.js',
  'js/router.js',
  'js/app.js',
  'js/ui.js',
  'js/theme.js',
  'js/store.js',
  'js/countries.js',
  'js/contacts.js',
  'js/screens/onboarding.js',
  'js/screens/check.js',
  'js/screens/result.js',
  'js/screens/report.js',
  'js/screens/pay.js',
  'js/screens/sim.js',
  'js/screens/more.js',
  'js/screens/before.js',
  'js/screens/help.js',
  'js/screens/settings.js',
  'js/screens/privacy.js',
  'i18n/tg.json',
  'i18n/ru.json',
  'i18n/en.json',
  'icons/icon.svg',
  'icons/icon-192.png',
  'icons/icon-512.png',
  'icons/maskable-512.png',
  'icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(STATIC)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('onesafe-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

function isBypassed(url) {
  return url.pathname.startsWith('/api/') || url.pathname.startsWith('/share-target');
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || isBypassed(url)) return;

  // Страница приложения: сначала сеть (чтобы получать обновления), без сети — из кэша.
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && url.pathname === '/') {
            const copy = res.clone();
            caches.open(CACHE).then((cache) => cache.put('./', copy));
          }
          return res;
        })
        .catch(() => caches.match(req, { ignoreSearch: true }).then((hit) => hit || caches.match('./')))
    );
    return;
  }

  // Статика: отдаём из кэша сразу и обновляем в фоне.
  event.respondWith(
    caches.open(CACHE).then((cache) => cache.match(req).then((hit) => {
      const network = fetch(req)
        .then((res) => {
          if (res.ok && res.type === 'basic') cache.put(req, res.clone());
          return res;
        })
        .catch(() => hit || Response.error());
      return hit || network;
    }))
  );
});
