// Общее состояние между экранами (в памяти + sessionStorage, чтобы пережить перезагрузку страницы).

const INPUTS_KEY = 'onesafe.inputs';
export const ONBOARDED_KEY = 'onesafe.onboarded';

export const state = {
  results: new Map(),     // check_id -> результат проверки (чтобы не запрашивать повторно)
  reportPrefill: null,    // данные для автозаполнения формы жалобы
  deferredInstall: null   // событие beforeinstallprompt
};

function readSession(key, fallback) {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}

function writeSession(key, value) {
  try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* хранилище недоступно */ }
}

// Исходный текст, который пользователь отправил на проверку (для поля «текст объявления» в жалобе).
export function rememberInput(checkId, text) {
  if (!text) return;
  const map = readSession(INPUTS_KEY, {});
  map[String(checkId)] = String(text).slice(0, 5000);
  const keys = Object.keys(map);
  if (keys.length > 20) delete map[keys[0]];
  writeSession(INPUTS_KEY, map);
}

export function recallInput(checkId) {
  return readSession(INPUTS_KEY, {})[String(checkId)] || '';
}

export function readLocal(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}

export function writeLocal(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* хранилище недоступно */ }
}

export { readSession, writeSession };
