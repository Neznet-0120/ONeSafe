// Загрузка стран через api.js с запасной копией в localStorage,
// чтобы раздел «Перед выездом» открывался и без интернета.

import { getCountries, getCountry } from './api.js';
import { readLocal, writeLocal } from './store.js';

const OFFLINE_CODES = ['network', 'offline', 'timeout'];

async function withCache(key, loader) {
  try {
    const data = await loader();
    writeLocal(key, data);
    return { data, cached: false };
  } catch (err) {
    const saved = readLocal(key, null);
    if (saved && err && OFFLINE_CODES.includes(err.code)) return { data: saved, cached: true };
    throw err;
  }
}

export function loadCountries(lang, signal) {
  return withCache(`onesafe.cache.countries.${lang}`, () => getCountries(lang, { signal }));
}

export function loadCountry(code, lang, signal) {
  return withCache(`onesafe.cache.country.${code}.${lang}`, () => getCountry(code, lang, { signal }));
}
