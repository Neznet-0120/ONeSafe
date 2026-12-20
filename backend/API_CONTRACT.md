# Контракт API «ONeSafe» — заметки бэкенда

**Источник истины — раздел 4 «Контракт API» в «ТЗ: фронтенд «ONeSafe»».** Бэкенд возвращает все поля оттуда с теми же именами и типами. Этот файл описывает только то, что сверх контракта: **дополнительные поля** (фронтенд может их игнорировать — ничего не сломается) и **уточнения поведения**. Живая схема — `http://localhost:8000/docs` (модели в `app/schemas.py`).

Правило при расхождениях — как в ТЗ: правится тот, кто отклонился; изменения — сначала в разделе 4 ТЗ фронтенда.

## Общее

- Ошибки — всегда `{"error": {"code", "message"}}`, `message` уже на языке запроса. Коды: `bad_request` 400, `unauthorized` 401, `not_found` 404, `too_large` 413, `rate_limited` 429, `ai_unavailable` 503, `server_error` 500. `{"detail": ...}` не бывает.
- Язык: поле `lang` / `?lang=`, иначе cookie `lang`, иначе `tg`. **Просьба к фронтенду:** дублировать выбранный язык в cookie `lang` (`document.cookie = "lang=tg; path=/; max-age=31536000"`) — только так `/share-target` (его шлёт Android, а не наш JS) отвечает на нужном языке.
- Даты — ISO 8601 UTC: `"2026-12-19T08:42:11Z"`.
- Номер карты никогда не возвращается — только `"•••• 1234"`.

## 4.1 `POST /api/check` / 4.2 `GET /api/checks/{id}`

Все поля контракта есть. `questions` — всегда 3–5, `suggested_reply` — всегда непустой. `legal_ref` — только ссылки на реально найденные фрагменты закона/соглашений, иначе `null`. Изображения: jpg, png (а также webp, heic), ≤ 5 МБ.

Дополнительные поля:

| Поле | Зачем |
| --- | --- |
| `created_at`, `lang` | когда и на каком языке сделана проверка |
| `matches.similar_reports[].ad_text_preview`, `.created_at` | показать, на какую жалобу похоже |
| `matches.identifiers[].last_reported_at` | дата последней жалобы на номер |
| `identifiers[]` — `{kind, display, value}` | все найденные в тексте номера/карты/@username/ссылки (у карт `value: null`) |
| `legal_sources[]` — `{ref, doc_title, article, country, snippet}` | текст фрагмента закона для `legal_ref` (искать по `ref`) |
| `report_prefill` — `{check_id, scheme_type, country, phone, username_or_url, card_display, ad_text}` | **автозаполнение формы «Сообщить»** одной кнопкой |

Про карту в жалобе: номер карты на клиент не приходит, поэтому в форме показывайте `card_display`, а в `POST /api/reports` отправьте `check_id` и **не** отправляйте `card` — сервер сам привяжет карту из проверки.

## 4.3 `POST /share-target`

Как в контракте: `303` на `/#/result/{check_id}`. При ошибке или пустом вводе — `303` на `/#/check?error=1`, при превышении лимита — `/#/check?error=rate_limited`. Файл принимается в поле `image` (как в `manifest.json`), а также `files` / `file` / `media`.

## 4.4 `POST /api/reports`

Ответ `201`: `{"report_id", "message"}` по контракту (`message` переведён) + дополнительно `created_at` и `identifiers: [{kind, display, reports_count, last_reported_at}]` — сколько разных людей теперь пожаловались на эти номера. Необязательный заголовок `X-Device-Id` (случайный id из localStorage, 8–64 символа `A-Za-z0-9_-`) — чтобы жалобы разных людей из одной сети считались раздельно; без него «человек» = IP. Не больше 5 жалоб с одного IP за 24 часа, дальше `429 rate_limited`.

Уточнения: кроме `scheme_type` и `channel` нужно хотя бы одно из `phone` / `card` / `username_or_url` / `ad_text` / `check_id`, иначе `400`. Нераспознанный номер → `400` («Введите номер телефона, карты, @username или ссылку»). Неизвестный `check_id` → `404`. `country` — 2 буквы ISO.

## 4.5 `GET /api/identifier?value=`

По контракту: `kind`, `display`, `reports_count`, `last_report_at`, `schemes`. Дополнительно: `risk_level` (`high` — жалобы от 3+ разных людей, `medium` — от 1–2, `unknown` — жалоб нет; `reports_count` — число разных жалобщиков) и `advice` — готовый текст-напоминание про личную карту на языке запроса. Принимает: телефон (9 цифр = таджикский номер), карту (16 цифр, пробелы/дефисы можно), `@username`, ссылку (`t.me/x` = `@x`). Иначе `400`.

Дополнительно (необязательные поля, старые клиенты их игнорируют): `linked` — другие реквизиты из тех же жалоб (до 3, с числом жалобщиков), `lookups_recent` — сколько **других** людей проверяли этот номер за `LOOKUPS_WINDOW_DAYS` дней, `card` — `{valid, system, system_name, country}` (контрольная сумма и платёжная система по первым цифрам; сам номер не возвращается), `signals` — признаки в формате `PaySignal` (см. ниже). Каждый вызов запоминает хэш номера и хэш проверяющего (удаляется через `LOOKUPS_KEEP_DAYS`).

## Проверка перед оплатой: `POST /api/pay-check`

Номер — только один из сигналов: мошенник меняет карту за минуту, поэтому «жалоб нет» = `unknown`, никогда не `low`.

Запрос (всё необязательно, но хотя бы одно поле нужно, иначе `400`):
```json
{"value": "2200 0000 0000 0004", "pay_to": "personal_card", "purpose": "job_place",
 "contract": "no", "license": "unknown", "country": "KR", "agency": "Кор Сервис", "lang": "ru"}
```
`pay_to`: `personal_card | company_account | cash | unknown`; `purpose`: `job_place | visa | ticket | medical | documents | other | unknown`; `contract`, `license`: `yes | no | unknown`.

Ответ: `risk_level`, `summary`, `signals` (сначала самые серьёзные), `steps` (что делать), `identifier` (как в 4.5 или `null`), `agency` (`{query, status, matches, source, updated}` или `null`).
`PaySignal` = `{code, level, title, explanation, legal_ref}`; `level`: `high` и `medium` поднимают вердикт, `info` только поясняет.

| Признак | Уровень |
|---|---|
| `reported` (3+ жалобщика) / `reported_weak` (1–2) | high / medium |
| `linked_scam` — был в жалобе вместе с реквизитом, на который 3+ жалоб («сменил карту») / `linked` | high / medium |
| `many_lookups` — `LOOKUPS_ALERT`+ других людей проверяли номер («одну карту рассылают многим») | medium |
| `card_foreign` — карта национальной системы другой страны (Мир → RU), а работа в третьей | medium |
| `card_invalid`, `card_national`, `card_international` | info |
| `personal_payment`, `cash_payment`, `job_fee`, `no_contract` | high |
| `visa_fee`, `no_license`, `agency_not_found` | medium |
| `agency_expired` | high |
| `agency_licensed`, `agency_registry_unavailable`, `official_channel` | info |

Вердикт: есть `high` → `high`; есть `medium` → `medium`; оплата на счёт компании + договор + лицензия (и агентство не «не найдено») → `low`; иначе `unknown`.

`GET /api/agencies/check?q=` → `{query, status: licensed | expired | not_found | registry_unavailable, matches, source, updated}`. Пока официальный список не загружен (`scripts/load_agencies.py`), статус всегда `registry_unavailable` — мы не называем агентство нелицензированным без списка.

## Для банков и госорганов: `GET /api/partner/identifier?value=`

Заголовок `X-Partner-Key` (ключи в `PARTNER_KEYS=name:key,...`; пусто — API выключен, всегда `401`). Ответ как в 4.5. Проверки партнёров не считаются в `lookups_recent`. Лимит 600 запросов в минуту на партнёра. Подробнее — `docs/PARTNERS.md`.

## 4.6 Тренажёр

- `GET /api/sim/scenarios` — массив по контракту + `description`, `recruiter_name`. Сценарии: `ru_prepayment`, `kr_fake_visa`, `ru_patent`, `ae_no_contract`, `tr_refund`, `de_fake_agency`.
- `POST /api/sim/start` — `{session_id, recruiter_name, message}` + `scenario_id`, `suggestions` (3 быстрых ответа), `turn`, `max_turns`.
- `POST /api/sim/{id}/message` — `{reply, finished, result}` + `session_id`, `scenario_id`, `recruiter_name`, `suggestions` (новые быстрые ответы под каждую реплику), `turn`, `max_turns`, `fallback`. При `finished: true` поле `reply` = `null`.
- Игра заканчивается, когда пользователь явно отказался платить, попросил и договор, и лицензию, согласился заплатить (балл ≤ 30), или после 6 реплик. Сообщение в завершённую сессию → `400`, неизвестная сессия → `404`.

## 4.7 Страны

- `GET /api/countries` — массив по контракту (16 стран) + `agreements` (названия) и `has_details` (`true` у RU, KR, AE). `official_recruitment` может быть `null` = «не указано в соглашении».
- `GET /api/countries/{code}` — все поля контракта (`agreements` — строки, `where_to_go` — строка) + `official_channel`, `warnings`, `contacts: [{name, phone, url, note}]`, `sources`, `disclaimer`. У стран без полной карточки `summary` = `null`, но общие `rights`, `checklist`, `where_to_go` есть всегда. Неизвестный код → `404`.

## 4.8 Панель IOM

- `POST /api/admin/login` → `{token}` + `expires_in` (секунды, 12 ч). Неверный пароль → `401`.
- `GET /api/admin/stats` — по контракту; `daily` — ровно 14 точек (дни без данных = 0, дни по времени Душанбе). Дополнительно `totals.reports_total`, `top_identifiers[].last_reported_at`.
- `GET /api/admin/export.csv` — UTF-8 с BOM. Для скачивания обычной ссылкой токен можно передать в запросе: `/api/admin/export.csv?token=<token>`.

## 4.9 `POST /api/voice`

Как в контракте; `extracted_text` = расшифровка. Аудио ≤ 10 МБ (ogg/opus из WhatsApp, webm, mp3, m4a, wav). Без нейросети → `503 ai_unavailable` (предложите вставить текст).

## Умный чат проверки (приложение и бот): `POST /api/chat`

Собеседник понимает разговорный таджикский (кириллица и латиница) и смесь с русским и отвечает грамотно на языке человека. Если в сообщении предложение работы, он проверяет его. Если в сообщении только номер, он ищет номер в базе. Сервер ничего из разговора не хранит: клиент присылает последние реплики сам. Лимит: 30 запросов в минуту, проверки идут ещё и под лимиты `/api/check` и `/api/identifier`.

**Запрос**
```json
{
  "messages": [
    {"role": "user", "text": "салом ака"},
    {"role": "bot",  "text": "Ваалейкум ассалом! …"},
    {"role": "user", "text": "дар Маскав кор, 3000 сомонӣ ба корт мепурсад"},
    {"role": "bot",  "check_id": 412},
    {"role": "user", "text": "чаро хатарнок?"}
  ],
  "lang": "tg",
  "run_check": true
}
```
- `messages`: до 12 последних реплик, старые первыми, последняя от пользователя и с текстом.
- Реплику бота, в которой был показан результат проверки, отправляйте как `{"role": "bot", "check_id": N}`: сервер сам подставит вердикт в контекст, и на «почему опасно?» собеседник ответит по существу.
- `run_check: true` нужен приложению: проверка выполняется в этом же запросе. Бот присылает `false` и сам вызывает `/api/check`.
- `lang` — язык интерфейса. На нём приходят результаты проверки (`check`, `number`). `reply` пишется на языке, на котором писал человек.

**Ответ**
```json
{
  "intent": "chat" | "check" | "number",
  "reply": "Санҷидам. Натиҷа:",
  "reply_lang": "tg",
  "ad_text": "…",           // intent=check: что именно проверялось
  "value": "+992 93 …",     // intent=number
  "check": { …CheckResult как в /api/check… } | null,
  "number": { …IdentifierInfo как в /api/identifier… } | null,
  "fallback": false
}
```
| intent | что показать |
|---|---|
| `chat` | пузырь бота с `reply` |
| `check` | `reply` + карточку результата из `check` (те же поля, что в `/api/check`: `risk_level`, `summary`, `red_flags`, `questions`, `topic`…). Карточку можно открыть экраном `#/result/{check.check_id}`. В историю добавьте `{"role":"bot","check_id": check.check_id}` |
| `number` | `reply` + карточку номера из `number` (как на экране проверки номера) |

`check.topic == "not_job"`: это не вакансия (аренда, продажа…). Покажите «ℹ️ Это не вакансия» вместо «Мало данных».

Что работает без нейросети: приветствие, благодарность и «проверь» без текста получают вежливые шаблонные ответы. Предложение работы и номер всё равно проверяются. Текст длиннее 300 символов и сообщение, состоящее только из номера, проверяются сразу, без обращения к модели. Скриншоты и голос по-прежнему отправляются в `/api/check` и `/api/voice`. Их результат добавьте в историю как `{"role":"bot","check_id": N}`.

Ошибки: `400 bad_request` (пустой список, последняя реплика не от пользователя или без текста), `429 rate_limited`.

## Проверка в интернете: `POST /api/checks/{check_id}/web?lang=tg`

Вызывайте после показа результата `/api/check` (или `check` из `/api/chat`): ответ приходит за 5–30 секунд, поэтому показывайте под результатом «🔎 Проверяю в интернете…». Результат кэшируется по проверке и языку: повторный вызов отвечает сразу. Лимит: 10 в минуту.

Что делается: из текста берутся контакты посредника и название компании → поиск в интернете (жалобы, реестры, отзывы), возраст сайта (RDAP/WHOIS), страница `t.me/…` (есть ли аккаунт, канал это или человек), Google Safe Browsing (если задан ключ). Номера карт никуда не отправляются.

```json
{
  "check_id": 412,
  "status": "done" | "partial" | "nothing_to_check",
  "risk_level": "high",          // риск проверки, повышенный находками (никогда не понижается)
  "raised": true,                // true → покажите «⬆️ Риск повышен» и обновите плашку риска
  "summary": "В интернете найдены тревожные сведения.",
  "findings": [
    {"kind": "web" | "domain" | "telegram" | "safe_browsing",
     "level": "high" | "medium" | "info",
     "text": "На форуме предупреждают, что этот номер берёт деньги за оформление.",
     "sources": [{"title": "forum.example", "url": "https://…"}]}
  ],
  "searched": ["rabota24.ru", "@hr_job", "+992 ••• 66 70"],
  "search_queries": ["…"],
  "search_entry_point_html": "<style>…</style><div>…</div>" | null,
  "platforms": [                  // где искали и сколько страниц об этом объявлении нашли (найденные — первыми)
    {"platform": "reviews", "name": "отзывы о работодателях", "found": 1},
    {"platform": "instagram", "name": "Instagram", "found": 0}
  ],
  "conclusion": "На antijob жалуются, что компания не платит зарплату.",   // вывод по найденному
  "advice": "Не платите, пока не получите договор.",                       // что делать
  "suggested_reply": "Здравствуйте! Я видел отзывы о невыплатах. Пришлите, пожалуйста, договор и номер лицензии."
}
```
У каждого `sources[]` есть ещё `platform` (ключ, как в `platforms`) и `platform_name` (на языке запроса).

Где ищем (одна проверка — до 5 поисковых запросов): весь интернет; соцсети — Instagram, Facebook, VK, Одноклассники, Telegram, TikTok, YouTube (то, что открыто поисковикам: закрытые профили и группы не видны); отзывы о работодателях (antijob, pravda-sotrudnikov, otzovik…), реестры компаний (rusprofile, checko, list-org…), сайты вакансий (hh.ru, trudvsem, somon.tj…), карты и справочники (2ГИС). Что ищем: названия компаний и агентств, телефоны, сайт, @имя из объявления; имена частных людей и номера карт — нет.

Как показать: блок «🔎 Проверка в интернете» внутри результата проверки (не отдельный экран): `conclusion` (жирно) → «Где искали: …» из `platforms` (у найденных — число) → находки со ссылками → «💡 Совет» из `advice` → «✍️ Что написать посреднику» из `suggested_reply` с кнопкой «Копировать» (как у `suggested_reply` проверки; если он есть, показывайте его вместо ответа из проверки — он учитывает найденное). Поля `conclusion`, `advice`, `suggested_reply`, `platforms` бывают пустыми, если поиск не выполнялся.
- `status`: `done` — поиск выполнен; `partial` — поиск сейчас недоступен, показаны только быстрые проверки (сайт, Telegram); `nothing_to_check` — нет контактов, компании и сайта или это не вакансия: блок можно не показывать.
- Находки уже отсортированы: high → medium → info. Иконки как у признаков: 🔴 / 🟡 / ℹ️. `sources` — ссылки, открывайте в новой вкладке (`rel="noopener noreferrer"`).
- `search_entry_point_html` приходит, только если поиск шёл через Google внутри Gemini (платный тариф). Тогда по правилам Google его нужно показать как есть (в `iframe srcdoc` или `innerHTML` в отдельном блоке).
- Пустой `findings` при `done` — «жалоб не найдено», это не значит «безопасно» (текст уже в `summary`).

Ошибки: `404 not_found` (нет такой проверки), `429 rate_limited`, `503` (проверка в интернете выключена на сервере).

## Сверх контракта

`GET /api/health` → `{"ok": true, "llm_enabled": true}`.
