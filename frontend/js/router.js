// Переключение экранов по location.hash (#/check, #/result/128, ...).
// Экран — модуль с функцией render(root, params, ctx), которая может вернуть функцию очистки.
// ctx.signal отменяется при уходе с экрана, ctx.alive() — экран ещё на месте.

let routes = [];
let outlet = null;
let fallbackPath = '/check';
let beforeEach = null;
let afterEach = null;
let current = null; // { path, cleanup, controller }

export function parseHash(hash = location.hash) {
  const raw = hash.replace(/^#/, '') || '/';
  return raw.startsWith('/') ? raw : `/${raw}`;
}

export function navigate(path, { replace = false } = {}) {
  const target = `#${path}`;
  if (location.hash === target) {
    render(path);
    return;
  }
  if (replace) {
    history.replaceState(null, '', target);
    render(path);
  } else {
    location.hash = target;
  }
}

function match(path) {
  for (const route of routes) {
    const m = route.pattern.exec(path);
    if (m) return { route, params: m.slice(1).map((p) => decodeURIComponent(p)) };
  }
  return null;
}

function teardown() {
  if (!current) return;
  if (current.controller) current.controller.abort();
  if (typeof current.cleanup === 'function') {
    try { current.cleanup(); } catch (e) { /* очистка не должна ломать навигацию */ }
  }
  current = null;
}

async function render(path, { keepScroll = false } = {}) {
  if (beforeEach) {
    const redirect = beforeEach(path);
    if (redirect && redirect !== path) {
      navigate(redirect, { replace: true });
      return;
    }
  }
  const found = match(path);
  if (!found) {
    navigate(fallbackPath, { replace: true });
    return;
  }
  teardown();
  const controller = new AbortController();
  const entry = { path, cleanup: null, controller };
  current = entry;
  const ctx = { signal: controller.signal, alive: () => current === entry, path };

  const root = document.createElement('div');
  root.className = 'screen';
  outlet.replaceChildren(root);
  if (!keepScroll) window.scrollTo(0, 0);
  if (afterEach) afterEach(path, found.route);

  try {
    const cleanup = await found.route.screen.render(root, found.params, ctx);
    if (current === entry) entry.cleanup = cleanup;
    else if (typeof cleanup === 'function') cleanup();
  } catch (e) {
    if (current === entry && found.route.onError) found.route.onError(root, e);
  }
}

// Перерисовать текущий экран (например, после смены языка).
export function refresh() {
  render(parseHash(), { keepScroll: true });
}

export function startRouter(options) {
  routes = options.routes;
  outlet = options.outlet;
  fallbackPath = options.fallback || fallbackPath;
  beforeEach = options.beforeEach || null;
  afterEach = options.afterEach || null;
  window.addEventListener('hashchange', () => render(parseHash()));
  render(parseHash());
}
