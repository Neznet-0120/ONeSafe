// Единственное место, где фронтенд обращается к серверу.
// При CONFIG.USE_MOCK === true все функции отвечают из js/mock.js,
// иначе — делают fetch(CONFIG.API_BASE + путь) с таймаутом.
// Любая ошибка приходит в виде ApiError { code, message, status }.

import { CONFIG } from './config.js';
import { getLang } from './i18n.js';

const STATUS_TO_CODE = {
  400: 'bad_request',
  401: 'unauthorized',
  403: 'unauthorized',
  404: 'not_found',
  413: 'too_large',
  429: 'rate_limited',
  503: 'ai_unavailable'
};

export class ApiError extends Error {
  constructor(code, message = '', status = 0) {
    super(message || code);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
  }
}

function toApiError(e) {
  if (e instanceof ApiError) return e;
  if (e && typeof e === 'object' && typeof e.code === 'string') {
    return new ApiError(e.code, e.message || '', e.status || 0);
  }
  return new ApiError('server_error', e && e.message ? e.message : '', 0);
}

// Случайный анонимный ID устройства: бэкенд считает жалобы от разных людей,
// а не от одного IP (в общем Wi-Fi у всех один IP). Хранится только у пользователя,
// на сервере — только его хэш. getRandomValues работает и без HTTPS.
const DEVICE_KEY = 'onesafe.device';
function deviceId() {
  try {
    let id = localStorage.getItem(DEVICE_KEY);
    if (!/^[A-Za-z0-9_-]{8,64}$/.test(id || '')) {
      const bytes = crypto.getRandomValues(new Uint8Array(16));
      id = Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
      localStorage.setItem(DEVICE_KEY, id);
    }
    return id;
  } catch (e) {
    return null; // хранилище недоступно — бэкенд посчитает по IP
  }
}

let mockModule = null;
async function mock() {
  if (!mockModule) mockModule = await import('./mock.js');
  return mockModule;
}

// Мок-вызов с поддержкой отмены через AbortSignal.
async function callMock(fnName, args, signal) {
  if (signal && signal.aborted) throw new ApiError('aborted', '', 0);
  const m = await mock();
  const work = m[fnName](...args, signal);
  if (!signal) {
    try { return await work; } catch (e) { throw toApiError(e); }
  }
  let onAbort;
  const aborted = new Promise((_, reject) => {
    onAbort = () => reject(new ApiError('aborted', '', 0));
    signal.addEventListener('abort', onAbort, { once: true });
  });
  try {
    return await Promise.race([work, aborted]);
  } catch (e) {
    throw toApiError(e);
  } finally {
    signal.removeEventListener('abort', onAbort);
  }
}

// Настоящий запрос к бэкенду.
async function request(method, path, { body, json, token, signal, as = 'json' } = {}) {
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, CONFIG.REQUEST_TIMEOUT_MS);
  const onOuterAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) controller.abort();
    else signal.addEventListener('abort', onOuterAbort, { once: true });
  }

  const headers = { Accept: as === 'json' ? 'application/json' : '*/*' };
  let payload = body;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    payload = JSON.stringify(json);
  }
  if (token) headers.Authorization = `Bearer ${token}`;
  const device = deviceId();
  if (device) headers['X-Device-Id'] = device;

  let res;
  try {
    res = await fetch(CONFIG.API_BASE + path, { method, headers, body: payload, signal: controller.signal });
  } catch (e) {
    if (timedOut) throw new ApiError('timeout', '', 0);
    if (signal && signal.aborted) throw new ApiError('aborted', '', 0);
    throw new ApiError(navigator.onLine === false ? 'offline' : 'network', '', 0);
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener('abort', onOuterAbort);
  }

  if (!res.ok) {
    let code = STATUS_TO_CODE[res.status] || 'server_error';
    let message = '';
    try {
      const data = await res.json();
      if (data && data.error) {
        if (typeof data.error.code === 'string') code = data.error.code;
        if (typeof data.error.message === 'string') message = data.error.message;
      }
    } catch (e) { /* тело ошибки не JSON — оставляем код по статусу */ }
    throw new ApiError(code, message, res.status);
  }

  try {
    if (as === 'blob') return await res.blob();
    return await res.json();
  } catch (e) {
    throw new ApiError('server_error', '', res.status);
  }
}

/* ---------- 4.1 POST /api/check ---------- */
export async function checkMessage({ text, url, imageFile, lang, signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('checkMessage', [{ text, url, imageFile, lang }], signal);
  const form = new FormData();
  if (text) form.append('text', text);
  if (url) form.append('url', url);
  if (imageFile) form.append('image', imageFile, imageFile.name || 'screenshot.jpg');
  form.append('lang', lang);
  return request('POST', '/api/check', { body: form, signal });
}

/* ---------- 4.2 GET /api/checks/{check_id} ---------- */
export async function getCheck(checkId, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('getCheck', [checkId, getLang()], signal);
  return request('GET', `/api/checks/${encodeURIComponent(checkId)}`, { signal });
}

/* ---------- 4.4 POST /api/reports ---------- */
export async function createReport(report, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('createReport', [report], signal);
  return request('POST', '/api/reports', { json: report, signal });
}

/* ---------- 4.5 GET /api/identifier ---------- */
export async function checkIdentifier(value, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('checkIdentifier', [value], signal);
  return request('GET', `/api/identifier?value=${encodeURIComponent(value)}`, { signal });
}

/* ---------- POST /api/pay-check: ситуация + номер → вердикт ---------- */
export async function payCheck(body, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('payCheck', [body], signal);
  return request('POST', '/api/pay-check', { json: body, signal });
}

/* ---------- 4.6 Тренажёр ---------- */
export async function getSimScenarios(lang, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('getSimScenarios', [lang], signal);
  return request('GET', `/api/sim/scenarios?lang=${encodeURIComponent(lang)}`, { signal });
}

export async function startSim(scenarioId, lang, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('startSim', [scenarioId, lang], signal);
  return request('POST', '/api/sim/start', { json: { scenario_id: scenarioId, lang }, signal });
}

export async function sendSimMessage(sessionId, text, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('sendSimMessage', [sessionId, text], signal);
  return request('POST', `/api/sim/${encodeURIComponent(sessionId)}/message`, { json: { text }, signal });
}

/* ---------- 4.7 Страны ---------- */
export async function getCountries(lang, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('getCountries', [lang], signal);
  return request('GET', `/api/countries?lang=${encodeURIComponent(lang)}`, { signal });
}

export async function getCountry(code, lang, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('getCountry', [code, lang], signal);
  return request('GET', `/api/countries/${encodeURIComponent(code)}?lang=${encodeURIComponent(lang)}`, { signal });
}

/* ---------- 4.8 Панель IOM ---------- */
export async function adminLogin(password, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('adminLogin', [password], signal);
  return request('POST', '/api/admin/login', { json: { password }, signal });
}

export async function getAdminStats(token, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('getAdminStats', [token], signal);
  return request('GET', '/api/admin/stats', { token, signal });
}

// P2: возвращает Blob с CSV.
export async function downloadAdminCsv(token, { signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('downloadAdminCsv', [token], signal);
  return request('GET', '/api/admin/export.csv', { token, signal, as: 'blob' });
}

/* ---------- 4.9 POST /api/voice (P2) ---------- */
export async function checkVoice({ audioBlob, lang, signal } = {}) {
  if (CONFIG.USE_MOCK) return callMock('checkVoice', [{ audioBlob, lang }], signal);
  const form = new FormData();
  const ext = (audioBlob.type || '').includes('mp4') ? 'm4a' : 'webm';
  form.append('audio', audioBlob, `voice.${ext}`);
  form.append('lang', lang);
  return request('POST', '/api/voice', { body: form, signal });
}

/* ---------- Статика: файлы переводов ---------- */
export async function loadTranslations(lang) {
  const res = await fetch(`i18n/${lang}.json`);
  if (!res.ok) throw new ApiError('not_found', '', res.status);
  return res.json();
}
