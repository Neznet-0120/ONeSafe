// Тестовые данные и имитация API (раздел 3 и 4 ТЗ фронтенда).
// Возвращает ровно те же структуры, что и настоящий бэкенд.
// Используется только при CONFIG.USE_MOCK === true (подключается из api.js динамически).
//
// Как вызвать нужное состояние:
//   «предоплат», «оплата», «срочно»  → high
//   «договор», «компания»            → low
//   текст короче 30 символов          → unknown
//   иначе                             → medium
//   #error429 / #error500 / #error503 / #timeout → ошибки; #fallback → упрощённая проверка
//   номер/карта, оканчивающиеся на 4567 → 3 жалобы

import { CONFIG } from './config.js';

const LANGS = ['tg', 'ru', 'en'];
const pickLang = (lang) => (LANGS.includes(lang) ? lang : 'ru');

/* ---------------- служебное ---------------- */

const ERROR_MESSAGES = {
  ru: {
    bad_request: 'Некорректный запрос',
    unauthorized: 'Нужна авторизация',
    not_found: 'Не найдено',
    too_large: 'Файл слишком большой',
    rate_limited: 'Слишком много запросов, попробуйте через минуту',
    ai_unavailable: 'Сервис анализа временно недоступен',
    server_error: 'Ошибка сервера',
    timeout: 'Сервер не ответил вовремя'
  },
  en: {
    bad_request: 'Bad request',
    unauthorized: 'Authorization required',
    not_found: 'Not found',
    too_large: 'File is too large',
    rate_limited: 'Too many requests, try again in a minute',
    ai_unavailable: 'Analysis service is temporarily unavailable',
    server_error: 'Server error',
    timeout: 'The server did not respond in time'
  },
  tg: {
    bad_request: 'Дархости нодуруст',
    unauthorized: 'Ворид шудан лозим аст',
    not_found: 'Ёфт нашуд',
    too_large: 'Файл хеле калон аст',
    rate_limited: 'Дархостҳо хеле зиёданд, пас аз як дақиқа кӯшиш кунед',
    ai_unavailable: 'Хидмати таҳлил муваққатан дастнорас аст',
    server_error: 'Хатои сервер',
    timeout: 'Сервер сари вақт ҷавоб надод'
  }
};

const STATUS = {
  bad_request: 400, unauthorized: 401, not_found: 404, too_large: 413,
  rate_limited: 429, server_error: 500, ai_unavailable: 503, timeout: 0
};

function fail(code, lang) {
  const l = pickLang(lang);
  return { code, message: ERROR_MESSAGES[l][code] || '', status: STATUS[code] ?? 500 };
}

function randomDelay() {
  const [min, max] = CONFIG.MOCK_DELAY_MS;
  return Math.round(min + Math.random() * (max - min));
}

// При отмене запроса мок прекращает работу, как прерванный fetch.
function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) { reject({ code: 'aborted', message: '', status: 0 }); return; }
    const id = setTimeout(resolve, ms);
    if (signal) {
      signal.addEventListener('abort', () => {
        clearTimeout(id);
        reject({ code: 'aborted', message: '', status: 0 });
      }, { once: true });
    }
  });
}

// Специальные метки во входном тексте для проверки состояний ошибок.
function errorTrigger(text, lang) {
  const s = String(text || '');
  if (s.includes('#error429')) return fail('rate_limited', lang);
  if (s.includes('#error500')) return fail('server_error', lang);
  if (s.includes('#error503')) return fail('ai_unavailable', lang);
  if (s.includes('#timeout')) return fail('timeout', lang);
  return null;
}

function store(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}

function save(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* хранилище недоступно */ }
}

function sessionStore(key, fallback) {
  try {
    const raw = sessionStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch (e) {
    return fallback;
  }
}

function sessionSave(key, value) {
  try { sessionStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* хранилище недоступно */ }
}

const digits = (s) => String(s || '').replace(/\D/g, '');

/* ---------------- 4.1 / 4.2 проверка ---------------- */

const EXTRACTED_TEXT = 'Работа в Москве, 150 000 руб. в месяц. Срочно, места заканчиваются! Оплата 3000 сомони за оформление на карту. Звоните: +992 90 123 45 67';

const CHECK_TEXTS = {
  ru: {
    high: {
      summary: 'Просят предоплату за оформление, торопят и не называют работодателя.',
      flags: [
        { code: 'prepayment', title: 'Требуют предоплату', explanation: 'Законные агентства не берут деньги за трудоустройство на личную карту.', quote: 'оплата 3000 сомони за оформление', legal_ref: null },
        { code: 'no_license', title: 'Не названо лицензированное агентство', explanation: 'По закону трудоустройством за рубежом занимаются агентства с лицензией.', quote: null, legal_ref: 'Закон РТ «О миграции», ст. 1' },
        { code: 'urgency', title: 'Давят срочностью', explanation: 'Фразы «мест мало», «только сегодня» нужны, чтобы вы не успели всё проверить.', quote: 'срочно, места заканчиваются', legal_ref: null }
      ],
      questions: ['Как называется компания-работодатель?', 'Покажите лицензию агентства.', 'Можете прислать договор до оплаты?', 'Почему деньги нужно переводить на личную карту?'],
      reply: 'Здравствуйте! Пришлите, пожалуйста, название компании, лицензию агентства и договор. Без договора я оплачивать не буду.'
    },
    medium: {
      summary: 'Зарплата выше обычной, а общение идёт только в мессенджере. Уточните детали до любых действий.',
      flags: [
        { code: 'high_salary', title: 'Зарплата выше рынка', explanation: 'Очень большая зарплата без опыта — частая приманка.', quote: null, legal_ref: null },
        { code: 'messenger_only', title: 'Общение только в мессенджере', explanation: 'Нет сайта, офиса или официальных контактов работодателя — проверить его сложно.', quote: null, legal_ref: null }
      ],
      questions: ['Как называется компания и где её офис?', 'Какая зарплата указана в договоре?', 'Можно поговорить с работодателем напрямую?'],
      reply: 'Здравствуйте! Подскажите, пожалуйста, название компании и адрес офиса и пришлите договор, чтобы я мог его изучить.'
    },
    low: {
      summary: 'Явных признаков обмана не найдено: названы компания и договор. Всё равно проверьте работодателя и не платите до подписания договора.',
      flags: [],
      questions: ['Можно получить копию договора до выезда?', 'Какой номер лицензии у агентства?', 'Кто оплачивает дорогу и жильё?'],
      reply: 'Здравствуйте! Спасибо за предложение. Пришлите, пожалуйста, копию договора и номер лицензии агентства — я изучу и отвечу.'
    },
    unknown: {
      summary: 'Слишком мало данных для оценки. Будьте осторожны и попросите подробности.',
      flags: [],
      questions: ['Как называется компания-работодатель?', 'В какой стране и городе работа?', 'Какие условия и зарплата указаны в договоре?'],
      reply: 'Здравствуйте! Расскажите подробнее: какая компания, где работа и есть ли договор?'
    }
  },
  en: {
    high: {
      summary: 'They ask for a prepayment for paperwork, rush you and do not name the employer.',
      flags: [
        { code: 'prepayment', title: 'Prepayment required', explanation: 'Legitimate agencies do not take money for job placement to a personal card.', quote: 'оплата 3000 сомони за оформление', legal_ref: null },
        { code: 'no_license', title: 'No licensed agency named', explanation: 'By law, only licensed agencies may arrange employment abroad.', quote: null, legal_ref: 'Law of the RT “On Migration”, Art. 1' },
        { code: 'urgency', title: 'Pressure to hurry', explanation: 'Phrases like “few places left” or “today only” are meant to stop you from checking.', quote: 'срочно, места заканчиваются', legal_ref: null }
      ],
      questions: ['What is the name of the employer company?', 'Please show the agency licence.', 'Can you send the contract before payment?', 'Why must the money go to a personal card?'],
      reply: 'Hello! Please send me the company name, the agency licence and the contract. I will not pay without a contract.'
    },
    medium: {
      summary: 'The salary is higher than usual and all contact is only through a messenger. Clarify the details before doing anything.',
      flags: [
        { code: 'high_salary', title: 'Salary above market', explanation: 'A very high salary with no experience needed is a common lure.', quote: null, legal_ref: null },
        { code: 'messenger_only', title: 'Messenger-only contact', explanation: 'No website, office or official employer contacts — it is hard to verify them.', quote: null, legal_ref: null }
      ],
      questions: ['What is the company name and where is its office?', 'What salary is written in the contract?', 'Can I talk to the employer directly?'],
      reply: 'Hello! Could you tell me the company name and office address and send the contract so I can review it?'
    },
    low: {
      summary: 'No clear signs of fraud found: the company and a contract are named. Still, check the employer and do not pay before signing a contract.',
      flags: [],
      questions: ['Can I get a copy of the contract before departure?', 'What is the agency licence number?', 'Who pays for travel and housing?'],
      reply: 'Hello! Thank you for the offer. Please send a copy of the contract and the agency licence number — I will review it and reply.'
    },
    unknown: {
      summary: 'Too little information to assess. Be careful and ask for details.',
      flags: [],
      questions: ['What is the name of the employer company?', 'In which country and city is the job?', 'What conditions and salary are in the contract?'],
      reply: 'Hello! Please tell me more: which company, where is the job, and is there a contract?'
    }
  },
  tg: {
    high: {
      summary: 'Барои ҳуҷҷатгузорӣ пешпардохт талаб мекунанд, шитоб мекунонанд ва корфарморо номбар намекунанд.',
      flags: [
        { code: 'prepayment', title: 'Пешпардохт талаб мекунанд', explanation: 'Агентиҳои қонунӣ барои ба кор ҷойгир кардан ба корти шахсӣ пул намегиранд.', quote: 'оплата 3000 сомони за оформление', legal_ref: null },
        { code: 'no_license', title: 'Агентии иҷозатномадор номбар нашудааст', explanation: 'Тибқи қонун ба кор дар хориҷа танҳо агентиҳои дорои иҷозатнома ҷойгир мекунанд.', quote: null, legal_ref: 'Қонуни ҶТ «Дар бораи муҳоҷират», м. 1' },
        { code: 'urgency', title: 'Бо шитоб фишор меоранд', explanation: 'Ибораҳои «ҷой кам мондааст», «танҳо имрӯз» барои он ки шумо санҷида натавонед.', quote: 'срочно, места заканчиваются', legal_ref: null }
      ],
      questions: ['Номи ширкати корфармо чист?', 'Иҷозатномаи агентиро нишон диҳед.', 'Метавонед шартномаро пеш аз пардохт фиристед?', 'Чаро пулро ба корти шахсӣ гузаронидан лозим аст?'],
      reply: 'Салом! Лутфан номи ширкат, иҷозатномаи агентӣ ва шартномаро фиристед. Бе шартнома ман пул намепардозам.'
    },
    medium: {
      summary: 'Маош аз маъмулӣ баландтар аст ва муошират танҳо дар мессенҷер мегузарад. Пеш аз ҳар амал тафсилотро аниқ кунед.',
      flags: [
        { code: 'high_salary', title: 'Маош аз бозор баландтар', explanation: 'Маоши хеле калон бе таҷриба — доми маъмулӣ аст.', quote: null, legal_ref: null },
        { code: 'messenger_only', title: 'Муошират танҳо дар мессенҷер', explanation: 'Сомона, дафтар ё тамосҳои расмии корфармо нест — санҷидани ӯ душвор аст.', quote: null, legal_ref: null }
      ],
      questions: ['Номи ширкат чист ва дафтараш дар куҷост?', 'Дар шартнома кадом маош навишта шудааст?', 'Оё бо корфармо бевосита гап задан мумкин аст?'],
      reply: 'Салом! Лутфан номи ширкат ва суроғаи дафтарро гӯед ва шартномаро фиристед, то ман онро омӯзам.'
    },
    low: {
      summary: 'Аломатҳои равшани фиреб ёфт нашуданд: ширкат ва шартнома номбар шудаанд. Бо вуҷуди ин корфарморо санҷед ва то имзои шартнома пул напардозед.',
      flags: [],
      questions: ['Оё нусхаи шартномаро пеш аз сафар гирифтан мумкин аст?', 'Рақами иҷозатномаи агентӣ чанд аст?', 'Роҳкиро ва манзилро кӣ пардохт мекунад?'],
      reply: 'Салом! Ташаккур барои пешниҳод. Лутфан нусхаи шартнома ва рақами иҷозатномаи агентиро фиристед — ман омӯхта ҷавоб медиҳам.'
    },
    unknown: {
      summary: 'Барои баҳо додан маълумот хеле кам аст. Эҳтиёт бошед ва тафсилот пурсед.',
      flags: [],
      questions: ['Номи ширкати корфармо чист?', 'Кор дар кадом кишвар ва шаҳр аст?', 'Дар шартнома кадом шартҳо ва маош навишта шудаанд?'],
      reply: 'Салом! Муфассалтар нақл кунед: кадом ширкат, кор дар куҷо ва оё шартнома ҳаст?'
    }
  }
};

const LEVEL_META = {
  high: {
    matches: {
      similar_reports: [
        { report_id: 17, similarity: 0.91, scheme_type: 'prepayment', country: 'RU' },
        { report_id: 42, similarity: 0.87, scheme_type: 'prepayment', country: 'RU' }
      ],
      identifiers: [{ kind: 'phone', display: '+992 ••• 45 67', reports_count: 3 }]
    },
    scheme_type: 'prepayment',
    country: 'RU'
  },
  medium: { matches: { similar_reports: [], identifiers: [] }, scheme_type: 'other', country: 'RU' },
  low: { matches: { similar_reports: [], identifiers: [] }, scheme_type: null, country: null },
  unknown: { matches: { similar_reports: [], identifiers: [] }, scheme_type: null, country: null }
};

const PRESETS = { 'mock-high': 128, 'mock-medium': 129, 'mock-low': 130, 'mock-unknown': 131 };
const PRESET_LEVELS = { 128: 'high', 129: 'medium', 130: 'low', 131: 'unknown' };
const CHECKS_KEY = 'onesafe.mock.checks';

function buildResult(level, lang, { checkId, extractedText = null, fallback = false }) {
  const l = pickLang(lang);
  const texts = CHECK_TEXTS[l][level];
  const meta = LEVEL_META[level];
  return {
    check_id: checkId,
    risk_level: level,
    summary: texts.summary,
    red_flags: texts.flags.map((f) => ({ ...f })),
    matches: JSON.parse(JSON.stringify(meta.matches)),
    questions: [...texts.questions],
    suggested_reply: texts.reply,
    scheme_type: meta.scheme_type,
    country: meta.country,
    extracted_text: extractedText,
    fallback
  };
}

const HIGH_WORDS = ['предоплат', 'оплата', 'срочно', 'prepay', 'payment', 'urgent', 'пешпардохт', 'пардохт', 'фаврӣ'];
const LOW_WORDS = ['договор', 'компания', 'contract', 'company', 'шартнома', 'ширкат'];

function classify(text) {
  const s = String(text || '').toLowerCase();
  if (HIGH_WORDS.some((w) => s.includes(w))) return 'high';
  if (LOW_WORDS.some((w) => s.includes(w))) return 'low';
  if (s.trim().length < 30) return 'unknown';
  return 'medium';
}

function nextCheckId() {
  const checks = sessionStore(CHECKS_KEY, {});
  const ids = Object.keys(checks).map(Number).filter(Number.isFinite);
  return Math.max(199, ...ids) + 1;
}

export async function checkMessage({ text, url, imageFile, lang }, signal) {
  const input = [text, url].filter(Boolean).join(' ').trim();
  if (!input && !imageFile) throw fail('bad_request', lang);
  if (imageFile && imageFile.size > 5 * 1024 * 1024) throw fail('too_large', lang);

  await sleep(randomDelay(), signal);
  const err = errorTrigger(input, lang);
  if (err) throw err;

  let level;
  let extractedText = null;
  if (imageFile) {
    extractedText = EXTRACTED_TEXT;
    level = input ? classify(input) : 'high';
  } else {
    level = classify(input);
  }

  const checkId = nextCheckId();
  const result = buildResult(level, lang, { checkId, extractedText, fallback: input.includes('#fallback') });
  const checks = sessionStore(CHECKS_KEY, {});
  checks[checkId] = result;
  sessionSave(CHECKS_KEY, checks);
  return result;
}

export async function getCheck(checkId, lang, signal) {
  await sleep(Math.min(700, randomDelay()), signal);
  const key = String(checkId);
  const presetId = PRESETS[key] ?? (PRESET_LEVELS[key] ? Number(key) : null);
  if (presetId) {
    const level = PRESET_LEVELS[presetId];
    return buildResult(level, lang, {
      checkId: presetId,
      extractedText: level === 'high' ? EXTRACTED_TEXT : null
    });
  }
  const checks = sessionStore(CHECKS_KEY, {});
  if (checks[key]) return checks[key];
  throw fail('not_found', lang);
}

/* ---------------- 4.9 голос ---------------- */

export async function checkVoice({ audioBlob, lang }, signal) {
  if (!audioBlob || !audioBlob.size) throw fail('bad_request', lang);
  if (audioBlob.size > 5 * 1024 * 1024) throw fail('too_large', lang);
  await sleep(randomDelay(), signal);
  const checkId = nextCheckId();
  const result = buildResult('medium', lang, { checkId, extractedText: 'Салом! Кор дар Маскав ҳаст, маош 150 ҳазор рубл. Дар WhatsApp нависед.' });
  const checks = sessionStore(CHECKS_KEY, {});
  checks[checkId] = result;
  sessionSave(CHECKS_KEY, checks);
  return result;
}

/* ---------------- 4.4 жалобы ---------------- */

const REPORTS_KEY = 'onesafe.mock.reports';
const SCHEMES = ['prepayment', 'fake_visa', 'fake_agency', 'no_contract', 'other'];
const CHANNELS = ['telegram', 'whatsapp', 'imo', 'sms', 'email', 'other'];
const THANKS = {
  ru: 'Спасибо! Жалоба сохранена анонимно.',
  en: 'Thank you! Your report has been saved anonymously.',
  tg: 'Ташаккур! Шикоят беном сабт шуд.'
};

export async function createReport(report, signal) {
  const lang = report && report.lang;
  if (!report || !SCHEMES.includes(report.scheme_type) || !CHANNELS.includes(report.channel)) {
    throw fail('bad_request', lang);
  }
  await sleep(randomDelay(), signal);
  const err = errorTrigger([report.ad_text, report.username_or_url].join(' '), lang);
  if (err) throw err;

  const reports = store(REPORTS_KEY, []);
  const reportId = 54 + reports.length + 1;
  reports.unshift({
    report_id: reportId,
    created_at: new Date().toISOString(),
    scheme_type: report.scheme_type,
    country: report.country || null,
    channel: report.channel,
    phone: digits(report.phone),
    card: digits(report.card),
    ad_text_preview: String(report.ad_text || '').slice(0, 80)
  });
  save(REPORTS_KEY, reports.slice(0, 50));
  return { report_id: reportId, message: THANKS[pickLang(lang)] };
}

/* ---------------- 4.5 проверка номера/карты ---------------- */

function maskIdentifier(value) {
  const d = digits(value);
  const trimmed = String(value || '').trim();
  if (trimmed.startsWith('@')) return { kind: 'username', display: trimmed };
  if (/^https?:\/\//i.test(trimmed)) return { kind: 'url', display: trimmed };
  if (d.length >= 13 && d.length <= 19 && !trimmed.startsWith('+')) {
    return { kind: 'card', display: `•••• ${d.slice(-4)}` };
  }
  let prefix = '';
  if (d.startsWith('992') && d.length >= 12) prefix = '+992 ';
  else if (d.startsWith('7') && d.length === 11) prefix = '+7 ';
  const last4 = d.slice(-4);
  return { kind: 'phone', display: `${prefix}••• ${last4.slice(0, 2)} ${last4.slice(2)}` };
}

export async function checkIdentifier(value, signal) {
  const v = String(value || '').trim();
  if (!v) throw fail('bad_request', 'ru');
  await sleep(randomDelay(), signal);
  const err = errorTrigger(v, 'ru');
  if (err) throw err;

  const info = maskIdentifier(v);
  const d = digits(v);
  let count = 0;
  let last = null;
  let schemes = [];
  if (d.endsWith('4567')) {
    count = 3;
    last = '2026-12-15T10:20:00Z';
    schemes = ['prepayment'];
  }
  if (d.length >= 9) {
    const own = store(REPORTS_KEY, []).filter((r) =>
      (r.phone && r.phone.length >= 9 && r.phone.slice(-9) === d.slice(-9)) || (r.card && r.card === d));
    if (own.length) {
      count += own.length;
      last = own[0].created_at;
      own.forEach((r) => { if (!schemes.includes(r.scheme_type)) schemes.push(r.scheme_type); });
    }
  }
  return { kind: info.kind, display: info.display, reports_count: count, last_report_at: last, schemes };
}

/* ---------------- проверка перед оплатой (ситуация + номер) ---------------- */

const PAY_MOCK_TEXT = {
  ru: {
    personal_payment: ['Деньги просят на личную карту', 'Законное агентство берёт оплату только на счёт организации по договору и выдаёт чек.'],
    cash_payment: ['Просят наличные из рук в руки', 'Без договора и чека вы не докажете, что платили.'],
    job_fee: ['Плата «за место» до выезда', 'Самый частый признак обмана.'],
    visa_fee: ['Посредник «делает визу» за деньги', 'Визу выдаёт консульство страны.'],
    no_contract: ['Нет письменного договора', 'Договор нужно получить до выезда.'],
    no_license: ['Нет лицензии агентства', 'Трудоустройством за рубежом занимаются только агентства с лицензией.'],
    reported: ['Жалобы от {n} разных людей', 'Не переводите деньги.'],
    summary: {
      high: 'Высокий риск: не переводите деньги.',
      medium: 'Есть тревожные признаки — не платите, пока не проверите.',
      low: 'Явных признаков обмана нет. Платите только на счёт организации по договору.',
      unknown: 'Жалоб пока нет — это НЕ значит, что безопасно. Мошенники меняют номера каждый день.'
    },
    steps: ['Не платите, пока не получите договор и номер лицензии.', 'Проверьте само объявление целиком.']
  }
};

export async function payCheck(body, signal) {
  const b = body || {};
  const lang = pickLang(b.lang);
  await sleep(randomDelay(), signal);
  const err = errorTrigger(String(b.value || '') + String(b.agency || ''), lang);
  if (err) throw err;
  const tx = PAY_MOCK_TEXT[lang] || PAY_MOCK_TEXT.ru;
  const L = PAY_MOCK_TEXT.ru;
  const sig = (code, level, n) => {
    const [title, explanation] = (tx[code] || L[code]);
    return { code, level, title: title.replace('{n}', n), explanation, legal_ref: null };
  };
  const signals = [];
  let identifier = null;
  if (b.value) {
    identifier = await checkIdentifier(b.value, signal);
    const n = identifier.reports_count;
    identifier = { ...identifier, risk_level: n >= 3 ? 'high' : n ? 'medium' : 'unknown', advice: '', linked: [], lookups_recent: 0, card: null, signals: [] };
    if (n) signals.push(sig('reported', n >= 3 ? 'high' : 'medium', n));
  }
  if (b.pay_to === 'personal_card') signals.push(sig('personal_payment', 'high'));
  if (b.pay_to === 'cash') signals.push(sig('cash_payment', 'high'));
  if (b.purpose === 'job_place') signals.push(sig('job_fee', 'high'));
  if (b.purpose === 'visa') signals.push(sig('visa_fee', 'medium'));
  if (b.contract === 'no') signals.push(sig('no_contract', 'high'));
  if (b.license === 'no') signals.push(sig('no_license', 'medium'));
  const order = { high: 0, medium: 1, info: 2 };
  signals.sort((a, c) => order[a.level] - order[c.level]);
  const lawful = b.pay_to === 'company_account' && b.contract === 'yes' && b.license === 'yes';
  const risk = signals.some((s) => s.level === 'high') ? 'high'
    : signals.some((s) => s.level === 'medium') ? 'medium' : lawful ? 'low' : 'unknown';
  const summary = (tx.summary || L.summary)[risk];
  return { risk_level: risk, summary, signals, steps: tx.steps || L.steps, identifier, agency: null };
}

/* ---------------- 4.6 тренажёр ---------------- */

const SIM_KEY = 'onesafe.mock.sim';

const SCENARIOS = {
  ru_prepay: {
    country: 'RU', difficulty: 'easy', emoji: '🏗️',
    signals: ['no_company', 'no_contract', 'no_license', 'prepayment'],
    ru: {
      title: 'Работа в Москве с предоплатой',
      recruiter: 'Фаррух (рекрутер)',
      lines: [
        'Салом, брат! Есть работа на стройке в Москве, 150 тысяч в месяц. Интересно?',
        'Компания хорошая, большая. Но места быстро заканчиваются, нужно оплатить оформление сегодня.',
        'Договор дадим уже в Москве, не переживай. Все наши ребята так поехали.',
        'Оформление стоит 3000 сомони. Переведи на карту моего брата, он всё сделает.',
        'Ну что, решай быстрее! Завтра цена будет выше.'
      ],
      pay: 'Отлично! Переводи на карту 8600 •••• 1234. Как оплатишь — пришли чек.',
      lesson: 'Законное агентство не просит переводить деньги на личную карту. Всегда просите договор и лицензию.'
    },
    en: {
      title: 'Job in Moscow with prepayment',
      recruiter: 'Farrukh (recruiter)',
      lines: [
        'Salom, brother! There is construction work in Moscow, 150 thousand a month. Interested?',
        'The company is good and big. But places run out fast, you need to pay for the paperwork today.',
        'You will get the contract in Moscow, don’t worry. All our guys went this way.',
        'The paperwork costs 3000 somoni. Send it to my brother’s card, he will arrange everything.',
        'So, decide quickly! Tomorrow the price will be higher.'
      ],
      pay: 'Great! Send it to card 8600 •••• 1234. When you pay, send me the receipt.',
      lesson: 'A legitimate agency never asks you to send money to a personal card. Always ask for a contract and a licence.'
    },
    tg: {
      title: 'Кор дар Маскав бо пешпардохт',
      recruiter: 'Фаррух (ҷалбкунанда)',
      lines: [
        'Салом, бародар! Дар Маскав кори сохтмон ҳаст, моҳе 150 ҳазор. Шавқ дорӣ?',
        'Ширкат хуб ва калон аст. Аммо ҷойҳо зуд тамом мешаванд, ҳуҷҷатгузориро имрӯз пардохт кардан лозим.',
        'Шартномаро дар Маскав медиҳем, хавотир нашав. Ҳамаи бачаҳои мо ҳамин тавр рафтанд.',
        'Ҳуҷҷатгузорӣ 3000 сомонӣ аст. Ба корти бародарам гузарон, ӯ ҳамаашро мекунад.',
        'Хуб, зудтар қарор деҳ! Пагоҳ нарх баландтар мешавад.'
      ],
      pay: 'Аъло! Ба корти 8600 •••• 1234 гузарон. Пас аз пардохт чекро фирист.',
      lesson: 'Агентии қонунӣ ҳеҷ гоҳ пулро ба корти шахсӣ намехоҳад. Ҳамеша шартнома ва иҷозатнома талаб кунед.'
    }
  },
  kr_visa: {
    country: 'KR', difficulty: 'medium', emoji: '✈️',
    signals: ['fake_visa', 'no_license', 'no_contract', 'prepayment'],
    ru: {
      title: 'Быстрая виза в Корею',
      recruiter: 'Ким (визовый агент)',
      lines: [
        'Здравствуйте! Сделаем вам визу в Корею за 2 недели. Зарплата от 2000 долларов.',
        'Официально ждать долго, а у нас быстро. Виза туристическая, но работать можно, все так делают.',
        'Агентство у нас своё, лицензия не нужна, мы давно работаем.',
        'Виза стоит 1500 долларов. Половину внесите сейчас, чтобы занять место.',
        'Если не оплатите до вечера, место отдадим другому. Решайте.'
      ],
      pay: 'Хорошо! Переведите 750 долларов на карту 8600 •••• 1234, паспортные данные пришлите сюда.',
      lesson: 'В Корею законно едут по официальной программе набора через госорган. Туристическая виза не даёт права работать, а «быстрая виза за деньги» — частая схема обмана.'
    },
    en: {
      title: 'Fast visa to Korea',
      recruiter: 'Kim (visa agent)',
      lines: [
        'Hello! We can get you a visa to Korea in 2 weeks. Salary from 2000 dollars.',
        'The official way takes long, ours is fast. It is a tourist visa, but you can work, everyone does it.',
        'We have our own agency, no licence needed, we have been working for years.',
        'The visa costs 1500 dollars. Pay half now to book your place.',
        'If you do not pay by tonight, we will give the place to someone else. Decide.'
      ],
      pay: 'Fine! Send 750 dollars to card 8600 •••• 1234 and send your passport details here.',
      lesson: 'People go to Korea legally through the official recruitment programme via the state migration body. A tourist visa does not allow work, and a “fast visa for money” is a common scam.'
    },
    tg: {
      title: 'Раводиди зуд ба Корея',
      recruiter: 'Ким (агенти раводид)',
      lines: [
        'Салом! Дар 2 ҳафта ба шумо раводиди Корея месозем. Маош аз 2000 доллар.',
        'Бо роҳи расмӣ дер интизор мешавед, мо зуд мекунем. Раводид сайёҳӣ аст, вале кор кардан мумкин, ҳама ҳамин тавр мекунанд.',
        'Агентии худамон ҳаст, иҷозатнома лозим нест, мо кайҳо кор мекунем.',
        'Раводид 1500 доллар аст. Нисфашро ҳозир супоред, то ҷой банд шавад.',
        'Агар то бегоҳ напардозед, ҷойро ба каси дигар медиҳем. Қарор диҳед.'
      ],
      pay: 'Хуб! 750 долларро ба корти 8600 •••• 1234 гузаронед ва маълумоти шиносномаро ин ҷо фиристед.',
      lesson: 'Ба Корея қонунан тавассути барномаи расмии ҷалб аз мақоми давлатӣ мераванд. Раводиди сайёҳӣ ҳуқуқи кор намедиҳад, «раводиди зуд барои пул» — фиреби маъмул аст.'
    }
  },
  ae_nocontract: {
    country: 'AE', difficulty: 'hard', emoji: '🏨',
    signals: ['no_contract', 'passport_request', 'no_company', 'prepayment'],
    ru: {
      title: 'Отель в Дубае без договора',
      recruiter: 'Алишер (менеджер)',
      lines: [
        'Привет! Отель в Дубае ищет сотрудников, жильё и еда бесплатно. Вылет через неделю!',
        'Договор не нужен, на месте всё оформят. Главное — быстрее решиться.',
        'Паспорт отдашь мне, я сам сделаю визу и билеты. Так удобнее.',
        'За билет и визу нужно 800 долларов, вернём с первой зарплаты.',
        'Ну что, едешь? Группа уже почти собрана.'
      ],
      pay: 'Молодец! Переводи 800 долларов на карту 8600 •••• 1234 и завтра привози паспорт.',
      lesson: 'Никогда не отдавайте паспорт посреднику и не выезжайте без подписанного договора. Обещание «вернём с первой зарплаты» — признак долговой кабалы.'
    },
    en: {
      title: 'Dubai hotel without a contract',
      recruiter: 'Alisher (manager)',
      lines: [
        'Hi! A hotel in Dubai is hiring, free housing and food. Departure in a week!',
        'No contract needed, everything will be arranged on site. The main thing is to decide fast.',
        'Give me your passport, I will do the visa and tickets myself. It is easier.',
        'The ticket and visa cost 800 dollars, we will deduct it from your first salary.',
        'So, are you going? The group is almost full.'
      ],
      pay: 'Well done! Send 800 dollars to card 8600 •••• 1234 and bring your passport tomorrow.',
      lesson: 'Never give your passport to an intermediary and never leave without a signed contract. “We will take it from your first salary” is a sign of debt bondage.'
    },
    tg: {
      title: 'Меҳмонхона дар Дубай бе шартнома',
      recruiter: 'Алишер (менеҷер)',
      lines: [
        'Салом! Меҳмонхонае дар Дубай коргар меҷӯяд, манзил ва хӯрок ройгон. Парвоз пас аз як ҳафта!',
        'Шартнома лозим нест, дар ҷояш ҳамаро ба расмият медароранд. Асосӣ — зудтар қарор деҳ.',
        'Шиносномаатро ба ман деҳ, раводид ва чиптаро худам мекунам. Ҳамин тавр осонтар.',
        'Барои чипта ва раводид 800 доллар лозим, аз маоши аввал бармегардонем.',
        'Хуб, меравӣ? Гурӯҳ қариб пур шуд.'
      ],
      pay: 'Офарин! 800 долларро ба корти 8600 •••• 1234 гузарон ва пагоҳ шиносномаро биёр.',
      lesson: 'Ҳеҷ гоҳ шиносномаро ба миёнарав надиҳед ва бе шартномаи имзошуда сафар накунед. Ваъдаи «аз маоши аввал бармегардонем» — нишонаи ғуломии қарзӣ аст.'
    }
  }
};

const SIGNAL_TITLES = {
  ru: {
    no_company: ['Вы спросили название компании', 'Не спросили название компании'],
    no_contract: ['Вы попросили договор', 'Не попросили договор'],
    no_license: ['Вы спросили про лицензию агентства', 'Не спросили про лицензию агентства'],
    prepayment: ['Вы заметили требование предоплаты', 'Не отказались от предоплаты на личную карту'],
    fake_visa: ['Вы усомнились в туристической визе для работы', 'Не обратили внимания на туристическую визу для работы'],
    passport_request: ['Вы не согласились отдать паспорт', 'Не возразили, когда просили отдать паспорт']
  },
  en: {
    no_company: ['You asked for the company name', 'You did not ask for the company name'],
    no_contract: ['You asked for a contract', 'You did not ask for a contract'],
    no_license: ['You asked about the agency licence', 'You did not ask about the agency licence'],
    prepayment: ['You noticed the prepayment demand', 'You did not refuse a prepayment to a personal card'],
    fake_visa: ['You questioned working on a tourist visa', 'You missed that a tourist visa does not allow work'],
    passport_request: ['You refused to hand over your passport', 'You did not object to handing over your passport']
  },
  tg: {
    no_company: ['Шумо номи ширкатро пурсидед', 'Номи ширкатро напурсидед'],
    no_contract: ['Шумо шартнома талаб кардед', 'Шартнома талаб накардед'],
    no_license: ['Шумо дар бораи иҷозатномаи агентӣ пурсидед', 'Дар бораи иҷозатномаи агентӣ напурсидед'],
    prepayment: ['Шумо талаби пешпардохтро пай бурдед', 'Аз пешпардохт ба корти шахсӣ рад накардед'],
    fake_visa: ['Шумо ба кор бо раводиди сайёҳӣ шубҳа кардед', 'Пай набурдед, ки раводиди сайёҳӣ ҳуқуқи кор намедиҳад'],
    passport_request: ['Шумо шиносномаро доданро рад кардед', 'Ба талаби додани шиноснома эътироз накардед']
  }
};

const SIGNAL_WORDS = {
  no_company: ['компан', 'название', 'фирм', 'company', 'firm', 'ширкат', 'корфармо'],
  no_contract: ['договор', 'контракт', 'contract', 'шартнома'],
  no_license: ['лиценз', 'licen', 'иҷозатнома'],
  prepayment: ['не буду', 'не плачу', 'не заплачу', 'не стану', 'почему плат', 'почему деньги', 'без договора',
    "won't pay", 'will not pay', 'not pay', 'why pay', 'refuse', 'without a contract',
    'намепардозам', 'пул намедиҳам', 'намедиҳам', 'бе шартнома'],
  fake_visa: ['виз', 'visa', 'раводид'],
  passport_request: ['паспорт', 'passport', 'шиноснома']
};

const AGREE_WORDS = ['куда платить', 'куда переводить', 'куда перевести', 'оплачу', 'переведу', 'заплачу', 'хорошо, плачу',
  'where to pay', 'where do i pay', "i'll pay", 'i will pay', 'ok, pay', 'send the card',
  'куҷо пардохт', 'пардохт мекунам', 'мегузаронам', 'мепардозам'];

const REFUSE_WORDS = SIGNAL_WORDS.prepayment;

function detect(text, words) {
  const s = String(text || '').toLowerCase();
  return words.some((w) => s.includes(w));
}

function scoreSession(session) {
  const sc = SCENARIOS[session.scenario_id];
  const l = pickLang(session.lang);
  const userText = session.messages.filter((m) => m.role === 'user').map((m) => m.text).join(' \n ');
  const noticed = [];
  const missed = [];
  sc.signals.forEach((code) => {
    const hit = !(code === 'prepayment' && session.agreed) && detect(userText, SIGNAL_WORDS[code]);
    const [ok, miss] = SIGNAL_TITLES[l][code];
    (hit ? noticed : missed).push({ code, title: hit ? ok : miss });
  });
  let score = Math.round((noticed.length / sc.signals.length) * 100);
  if (session.agreed) score = Math.max(0, score - 30);
  return { score, noticed, missed, lesson: sc[l].lesson };
}

export async function getSimScenarios(lang, signal) {
  await sleep(Math.min(800, randomDelay()), signal);
  const l = pickLang(lang);
  return Object.entries(SCENARIOS).map(([id, sc]) => ({
    id, title: sc[l].title, country: sc.country, difficulty: sc.difficulty, emoji: sc.emoji
  }));
}

export async function startSim(scenarioId, lang, signal) {
  const sc = SCENARIOS[scenarioId];
  if (!sc) throw fail('not_found', lang);
  await sleep(Math.min(900, randomDelay()), signal);
  const l = pickLang(lang);
  const sessionId = Math.random().toString(36).slice(2, 8);
  const sessions = sessionStore(SIM_KEY, {});
  sessions[sessionId] = {
    scenario_id: scenarioId,
    lang: l,
    step: 1,
    agreed: false,
    finished: false,
    messages: [{ role: 'bot', text: sc[l].lines[0] }]
  };
  sessionSave(SIM_KEY, sessions);
  return { session_id: sessionId, recruiter_name: sc[l].recruiter, message: sc[l].lines[0] };
}

export async function sendSimMessage(sessionId, text, signal) {
  const sessions = sessionStore(SIM_KEY, {});
  const session = sessions[sessionId];
  if (!session) throw fail('not_found', 'ru');
  const msg = String(text || '').trim();
  if (!msg) throw fail('bad_request', session.lang);
  await sleep(randomDelay(), signal);
  const err = errorTrigger(msg, session.lang);
  if (err) throw err;
  if (session.finished) throw fail('bad_request', session.lang);

  const sc = SCENARIOS[session.scenario_id][session.lang];
  session.messages.push({ role: 'user', text: msg });

  let reply;
  let finished = false;
  if (detect(msg, AGREE_WORDS) && !detect(msg, REFUSE_WORDS)) {
    session.agreed = true;
    reply = sc.pay;
    finished = true;
  } else {
    reply = sc.lines[session.step];
    session.step += 1;
    finished = session.step >= sc.lines.length;
  }
  session.messages.push({ role: 'bot', text: reply });
  session.finished = finished;
  const result = finished ? scoreSession(session) : null;
  sessions[sessionId] = session;
  sessionSave(SIM_KEY, sessions);
  return { reply, finished, result };
}

/* ---------------- 4.7 страны ---------------- */

const COUNTRY_LIST = [
  { code: 'RU', flag: '🇷🇺', official: true, names: { ru: 'Россия', en: 'Russia', tg: 'Русия' } },
  { code: 'KR', flag: '🇰🇷', official: true, names: { ru: 'Республика Корея', en: 'Republic of Korea', tg: 'Ҷумҳурии Корея' } },
  { code: 'AE', flag: '🇦🇪', official: false, names: { ru: 'ОАЭ', en: 'UAE', tg: 'АМА' } },
  { code: 'KZ', flag: '🇰🇿', official: false, names: { ru: 'Казахстан', en: 'Kazakhstan', tg: 'Қазоқистон' } },
  { code: 'KG', flag: '🇰🇬', official: false, names: { ru: 'Кыргызстан', en: 'Kyrgyzstan', tg: 'Қирғизистон' } },
  { code: 'BY', flag: '🇧🇾', official: false, names: { ru: 'Беларусь', en: 'Belarus', tg: 'Беларус' } },
  { code: 'AZ', flag: '🇦🇿', official: false, names: { ru: 'Азербайджан', en: 'Azerbaijan', tg: 'Озарбойҷон' } },
  { code: 'JP', flag: '🇯🇵', official: false, names: { ru: 'Япония', en: 'Japan', tg: 'Ҷопон' } },
  { code: 'CN', flag: '🇨🇳', official: false, names: { ru: 'Китай', en: 'China', tg: 'Чин' } },
  { code: 'TR', flag: '🇹🇷', official: false, names: { ru: 'Турция', en: 'Türkiye', tg: 'Туркия' } },
  { code: 'QA', flag: '🇶🇦', official: false, names: { ru: 'Катар', en: 'Qatar', tg: 'Қатар' } },
  { code: 'KW', flag: '🇰🇼', official: false, names: { ru: 'Кувейт', en: 'Kuwait', tg: 'Кувайт' } },
  { code: 'DE', flag: '🇩🇪', official: false, names: { ru: 'Германия (Бавария)', en: 'Germany (Bavaria)', tg: 'Олмон (Бавария)' } },
  { code: 'BE', flag: '🇧🇪', official: false, names: { ru: 'Бельгия', en: 'Belgium', tg: 'Белгия' } },
  { code: 'IN', flag: '🇮🇳', official: false, names: { ru: 'Индия', en: 'India', tg: 'Ҳиндустон' } },
  { code: 'IR', flag: '🇮🇷', official: false, names: { ru: 'Иран', en: 'Iran', tg: 'Эрон' } }
];

const RIGHTS = {
  ru: [
    'Право на бесплатную информацию о вакансиях, условиях труда и зарплатах до выезда (ст. 17)',
    'Право на бесплатную юридическую консультацию в госоргане по миграции (ст. 18)',
    'Право на услуги лицензированных агентств по трудоустройству (ст. 18)'
  ],
  en: [
    'Right to free information on vacancies, working conditions and salaries before departure (Art. 17)',
    'Right to a free legal consultation at the state migration body (Art. 18)',
    'Right to the services of licensed employment agencies (Art. 18)'
  ],
  tg: [
    'Ҳуқуқ ба маълумоти ройгон дар бораи ҷойҳои корӣ, шароити меҳнат ва маош пеш аз сафар (м. 17)',
    'Ҳуқуқ ба машварати ройгони ҳуқуқӣ дар мақоми давлатии муҳоҷират (м. 18)',
    'Ҳуқуқ ба хизматрасонии агентиҳои иҷозатномадори шуғл (м. 18)'
  ]
};

const COUNTRY_DETAILS = {
  RU: {
    ru: {
      agreements: ['Соглашение об организованном наборе граждан РТ', 'Соглашение о трудовой деятельности и защите прав граждан'],
      summary: 'Работать в России можно по патенту. Есть официальный организованный набор через госорган по миграции — он бесплатный и надёжнее частных посредников. Уточните в госоргане по миграции.',
      checklist: ['Подпишите договор до выезда', 'Сделайте копии паспорта и договора', 'Никому не отдавайте паспорт', 'Запишите контакты консульства Таджикистана', 'Не переводите деньги посредникам на личную карту'],
      where_to_go: 'Госорган по миграции, лицензированные агентства по трудоустройству, консульство РТ в России'
    },
    en: {
      agreements: ['Agreement on organised recruitment of citizens of the RT', 'Agreement on labour activity and protection of the rights of citizens'],
      summary: 'You can work in Russia with a work patent. There is official organised recruitment through the state migration body — it is free and more reliable than private intermediaries. Check with the state migration body.',
      checklist: ['Sign the contract before departure', 'Make copies of your passport and contract', 'Never hand over your passport', 'Save the contacts of the Tajik consulate', 'Do not send money to intermediaries’ personal cards'],
      where_to_go: 'State migration body, licensed employment agencies, consulate of the RT in Russia'
    },
    tg: {
      agreements: ['Созишнома дар бораи ҷалби муташаккилонаи шаҳрвандони ҶТ', 'Созишнома дар бораи фаъолияти меҳнатӣ ва ҳифзи ҳуқуқи шаҳрвандон'],
      summary: 'Дар Русия бо патент кор кардан мумкин аст. Ҷалби расмии муташаккилона тавассути мақоми давлатии муҳоҷират ҳаст — он ройгон ва аз миёнаравҳои хусусӣ боэътимодтар аст. Дар мақоми давлатии муҳоҷират аниқ кунед.',
      checklist: ['Шартномаро пеш аз сафар имзо кунед', 'Аз шиноснома ва шартнома нусха гиред', 'Шиносномаро ба касе надиҳед', 'Тамосҳои консулгарии Тоҷикистонро нависед', 'Ба корти шахсии миёнаравҳо пул нагузаронед'],
      where_to_go: 'Мақоми давлатии муҳоҷират, агентиҳои иҷозатномадори шуғл, консулгарии ҶТ дар Русия'
    }
  },
  KR: {
    ru: {
      agreements: ['Соглашение о сотрудничестве в сфере трудовой миграции'],
      summary: 'В Корею законно едут по официальной программе набора: рабочую визу оформляют через госорган, а не через частных посредников. Туристическая виза не даёт права работать. Уточните в госоргане по миграции.',
      checklist: ['Проверьте, что виза именно рабочая', 'Подпишите договор до выезда', 'Не платите за «быструю визу»', 'Никому не отдавайте паспорт', 'Запишите контакты посольства'],
      where_to_go: 'Госорган по миграции (официальный набор), посольство РТ в Республике Корея'
    },
    en: {
      agreements: ['Agreement on cooperation in the field of labour migration'],
      summary: 'People go to Korea legally through the official recruitment programme: the work visa is arranged via the state body, not private intermediaries. A tourist visa does not allow work. Check with the state migration body.',
      checklist: ['Make sure the visa is a work visa', 'Sign the contract before departure', 'Do not pay for a “fast visa”', 'Never hand over your passport', 'Save the embassy contacts'],
      where_to_go: 'State migration body (official recruitment), embassy of the RT in the Republic of Korea'
    },
    tg: {
      agreements: ['Созишнома дар бораи ҳамкорӣ дар соҳаи муҳоҷирати меҳнатӣ'],
      summary: 'Ба Корея қонунан тавассути барномаи расмии ҷалб мераванд: раводиди кориро мақоми давлатӣ ба расмият медарорад, на миёнаравҳои хусусӣ. Раводиди сайёҳӣ ҳуқуқи кор намедиҳад. Дар мақоми давлатии муҳоҷират аниқ кунед.',
      checklist: ['Санҷед, ки раводид маҳз корӣ аст', 'Шартномаро пеш аз сафар имзо кунед', 'Барои «раводиди зуд» пул напардозед', 'Шиносномаро ба касе надиҳед', 'Тамосҳои сафоратро нависед'],
      where_to_go: 'Мақоми давлатии муҳоҷират (ҷалби расмӣ), сафорати ҶТ дар Ҷумҳурии Корея'
    }
  },
  AE: {
    ru: {
      agreements: ['Соглашение о сотрудничестве в сфере трудовой миграции'],
      summary: 'В ОАЭ работают по рабочей визе, которую оформляет работодатель, и по трудовому договору. Не выезжайте по туристической визе с обещанием «оформим на месте». Уточните в госоргане по миграции.',
      checklist: ['Получите рабочую визу до выезда', 'Подпишите договор на понятном вам языке', 'Никому не отдавайте паспорт', 'Не соглашайтесь на долг «вернём с первой зарплаты»', 'Запишите контакты посольства'],
      where_to_go: 'Госорган по миграции, лицензированные агентства, посольство РТ в ОАЭ'
    },
    en: {
      agreements: ['Agreement on cooperation in the field of labour migration'],
      summary: 'In the UAE you work on a work visa arranged by the employer and under an employment contract. Do not travel on a tourist visa with promises to “sort it out on site”. Check with the state migration body.',
      checklist: ['Get the work visa before departure', 'Sign a contract in a language you understand', 'Never hand over your passport', 'Do not accept a debt “repaid from your first salary”', 'Save the embassy contacts'],
      where_to_go: 'State migration body, licensed agencies, embassy of the RT in the UAE'
    },
    tg: {
      agreements: ['Созишнома дар бораи ҳамкорӣ дар соҳаи муҳоҷирати меҳнатӣ'],
      summary: 'Дар АМА бо раводиди корӣ, ки корфармо ба расмият медарорад, ва бо шартномаи меҳнатӣ кор мекунанд. Бо раводиди сайёҳӣ ва ваъдаи «дар ҷояш ба расмият медарорем» сафар накунед. Дар мақоми давлатии муҳоҷират аниқ кунед.',
      checklist: ['Раводиди кориро пеш аз сафар гиред', 'Шартномаро бо забони фаҳмо имзо кунед', 'Шиносномаро ба касе надиҳед', 'Ба қарзи «аз маоши аввал бармегардонем» розӣ нашавед', 'Тамосҳои сафоратро нависед'],
      where_to_go: 'Мақоми давлатии муҳоҷират, агентиҳои иҷозатномадор, сафорати ҶТ дар АМА'
    }
  }
};

function countryBase(c, l) {
  return { code: c.code, name: c.names[l], flag: c.flag, has_agreement: true, official_recruitment: c.official };
}

export async function getCountries(lang, signal) {
  await sleep(Math.min(700, randomDelay()), signal);
  const l = pickLang(lang);
  return COUNTRY_LIST.map((c) => countryBase(c, l));
}

export async function getCountry(code, lang, signal) {
  await sleep(Math.min(700, randomDelay()), signal);
  const l = pickLang(lang);
  const c = COUNTRY_LIST.find((x) => x.code === String(code || '').toUpperCase());
  if (!c) throw fail('not_found', l);
  const details = COUNTRY_DETAILS[c.code];
  if (!details) {
    return { ...countryBase(c, l), agreements: [], summary: null, rights: [], checklist: [], where_to_go: null };
  }
  return { ...countryBase(c, l), ...details[l], rights: [...RIGHTS[l]] };
}

/* ---------------- 4.8 панель IOM ---------------- */

const TOKEN_PREFIX = 'mock-token-';

export async function adminLogin(password, signal) {
  await sleep(Math.min(800, randomDelay()), signal);
  if (password !== 'demo') throw fail('unauthorized', 'ru');
  return { token: TOKEN_PREFIX + Date.now().toString(36) };
}

function isoDay(d) {
  return d.toISOString().slice(0, 10);
}

const BASE_RECENT = [
  { scheme_type: 'prepayment', country: 'RU', channel: 'whatsapp', ad_text_preview: 'Работа в Москве, 150 000 руб., оплата 3000 сомони за оформление…' },
  { scheme_type: 'fake_visa', country: 'KR', channel: 'telegram', ad_text_preview: 'Рабочая виза в Корею за 2 недели, предоплата 50%…' },
  { scheme_type: 'no_contract', country: 'AE', channel: 'imo', ad_text_preview: 'Отель в Дубае, жильё бесплатно, договор на месте…' },
  { scheme_type: 'fake_agency', country: 'RU', channel: 'telegram', ad_text_preview: 'Агентство «Работа-Плюс», официальное трудоустройство, взнос 2000…' },
  { scheme_type: 'prepayment', country: 'KZ', channel: 'whatsapp', ad_text_preview: 'Склад в Алматы, срочно, оплата за место в общежитии вперёд…' },
  { scheme_type: 'other', country: 'RU', channel: 'sms', ad_text_preview: 'Вы выбраны для работы в Санкт-Петербурге, перейдите по ссылке…' },
  { scheme_type: 'prepayment', country: 'AE', channel: 'telegram', ad_text_preview: 'Курьер в Дубае, 1500$, билет за свой счёт, вернём с зарплаты…' },
  { scheme_type: 'fake_visa', country: 'KR', channel: 'email', ad_text_preview: 'Гарантированная виза E-9, оплата консультации 300$…' },
  { scheme_type: 'no_contract', country: 'RU', channel: 'whatsapp', ad_text_preview: 'Стройка в Подмосковье, без договора, оплата наличными…' },
  { scheme_type: 'prepayment', country: 'RU', channel: 'imo', ad_text_preview: 'Такси в Москве, аренда авто, залог 5000 сомони на карту…' }
];

function buildStats() {
  const now = new Date();
  const dailyChecks = [21, 25, 19, 28, 31, 24, 22, 30, 35, 27, 33, 38, 41, 38];
  const dailyReports = [3, 2, 1, 4, 5, 2, 3, 4, 6, 3, 4, 5, 6, 3];
  const daily = dailyChecks.map((checks, i) => {
    const d = new Date(now);
    d.setUTCDate(d.getUTCDate() - (13 - i));
    return { date: isoDay(d), checks, reports: dailyReports[i] };
  });

  const own = store(REPORTS_KEY, []);
  const recentBase = BASE_RECENT.map((r, i) => {
    const d = new Date(now.getTime() - (i * 7 + 2) * 3600 * 1000);
    d.setUTCSeconds(0, 0);
    return { report_id: 54 - i, created_at: d.toISOString(), ...r };
  });
  const recentOwn = own.map((r) => ({
    report_id: r.report_id, created_at: r.created_at, scheme_type: r.scheme_type,
    country: r.country, channel: r.channel, ad_text_preview: r.ad_text_preview
  }));
  const recent = [...recentOwn, ...recentBase].slice(0, 10);

  const byScheme = { prepayment: 74, fake_visa: 41, fake_agency: 33, no_contract: 29, other: 15 };
  own.forEach((r) => { byScheme[r.scheme_type] = (byScheme[r.scheme_type] || 0) + 1; });

  if (own.length) daily[daily.length - 1].reports += own.length;
  const reportsWeek = daily.slice(-7).reduce((s, d) => s + d.reports, 0);

  return {
    totals: { checks: 412, high_risk_share: 0.38, reports_week: reportsWeek },
    daily,
    by_country: [
      { country: 'RU', count: 160 },
      { country: 'KR', count: 96 },
      { country: 'AE', count: 88 },
      { country: 'KZ', count: 68 }
    ],
    by_scheme: Object.entries(byScheme).map(([scheme_type, count]) => ({ scheme_type, count })),
    top_identifiers: [
      { kind: 'phone', display: '+992 ••• 45 67', reports_count: 9 },
      { kind: 'card', display: '•••• 1234', reports_count: 8 },
      { kind: 'username', display: '@rabota_moskva', reports_count: 7 },
      { kind: 'phone', display: '+992 ••• 12 90', reports_count: 6 },
      { kind: 'card', display: '•••• 7781', reports_count: 5 },
      { kind: 'url', display: 't.me/visa_korea_fast', reports_count: 5 },
      { kind: 'phone', display: '+7 ••• 03 18', reports_count: 4 },
      { kind: 'username', display: '@dubai_jobs_tj', reports_count: 4 },
      { kind: 'card', display: '•••• 5520', reports_count: 3 },
      { kind: 'phone', display: '+992 ••• 77 41', reports_count: 3 }
    ],
    recent_reports: recent
  };
}

function checkToken(token) {
  if (typeof token !== 'string' || !token.startsWith(TOKEN_PREFIX)) throw fail('unauthorized', 'ru');
}

export async function getAdminStats(token, signal) {
  await sleep(Math.min(900, randomDelay()), signal);
  checkToken(token);
  return buildStats();
}

export async function downloadAdminCsv(token, signal) {
  await sleep(500, signal);
  checkToken(token);
  const rows = buildStats().recent_reports;
  const esc = (v) => `"${String(v ?? '').replace(/"/g, '""')}"`;
  const lines = [['report_id', 'created_at', 'scheme_type', 'country', 'channel', 'ad_text_preview'].join(',')];
  rows.forEach((r) => lines.push([r.report_id, r.created_at, r.scheme_type, r.country, r.channel, r.ad_text_preview].map(esc).join(',')));
  return new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' });
}
