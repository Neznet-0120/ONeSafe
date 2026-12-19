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

## Сверх контракта

`GET /api/health` → `{"ok": true, "llm_enabled": true}`.
