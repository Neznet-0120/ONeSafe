"""Bot UI texts. Written for people with low digital literacy: short sentences, simple words,
one idea per line, emoji as visual anchors. Tajik is the default language."""

from __future__ import annotations

LANGS = ("tg", "ru", "en")
DEFAULT_LANG = "tg"

T: dict[str, dict[str, str]] = {
    "welcome": {
        "tg": "Салом! 👋 Ман <b>ONeSafe</b> ҳастам.\n"
        "Ман ба шумо кӯмак мекунам, ки эълони кории қалбакиро шиносед.\n\n"
        "Эълонро ба ман фиристед:\n"
        "✍️ матн\n📷 акс (скриншот)\n🎤 паёми овозӣ\n\n"
        "Ман мегӯям: хатар ҳаст ё не.\n\n"
        "💬 Ё танҳо бо забони худ нависед — тоҷикӣ, русӣ ё омехта. Саволатонро мепурсед, ман ҷавоб медиҳам.",
        "ru": "Салом! 👋 Я <b>ONeSafe</b>.\n"
        "Я помогаю распознать фальшивые объявления о работе.\n\n"
        "Пришлите мне объявление:\n"
        "✍️ текст\n📷 фото (скриншот)\n🎤 голосовое сообщение\n\n"
        "Я скажу: опасно или нет.\n\n"
        "💬 Или просто напишите как вам удобно — по-таджикски, по-русски или вперемешку. Задайте вопрос — я отвечу.",
        "en": "Hi! 👋 I am <b>ONeSafe</b>.\n"
        "I help you spot fake job offers.\n\n"
        "Send me the job offer:\n"
        "✍️ text\n📷 photo (screenshot)\n🎤 voice message\n\n"
        "I will tell you if it is dangerous.\n\n"
        "💬 Or just write to me in your own words and ask a question — I will answer.",
    },
    "choose_lang": {
        "tg": "Забонро интихоб кунед:",
        "ru": "Выберите язык:",
        "en": "Choose your language:",
    },
    "lang_set": {
        "tg": "✅ Забон: Тоҷикӣ",
        "ru": "✅ Язык: Русский",
        "en": "✅ Language: English",
    },
    "send_ad": {
        "tg": "Эълонро ин ҷо фиристед: матн, акс ё паёми овозӣ 🎤\n"
        "Паёмро аз WhatsApp ё Telegram нусха карда, ин ҷо гузоред.",
        "ru": "Пришлите объявление сюда: текст, фото или голосовое 🎤\n"
        "Можно скопировать сообщение из WhatsApp или Telegram и вставить сюда.",
        "en": "Send the job offer here: text, photo or voice 🎤\n"
        "You can copy a message from WhatsApp or Telegram and paste it here.",
    },
    "number_prompt": {
        "tg": "📞 Рақами телефон, корт ё @номро нависед.\nМан мегӯям, ки дар бораи он шикоят ҳаст ё не.",
        "ru": "📞 Напишите номер телефона, карты или @имя.\nЯ скажу, есть ли на него жалобы.",
        "en": "📞 Type a phone number, card number or @name.\nI will tell you if people have reported it.",
    },
    "not_identifier": {
        "tg": "Ин ба рақам, корт ё @ном монанд нест. Дубора нависед ё эълонро фиристед.",
        "ru": "Это не похоже на номер, карту или @имя. Напишите ещё раз или пришлите объявление.",
        "en": "This does not look like a number, card or @name. Try again or send the job offer.",
    },
    "checking": {
        "tg": "⏳ Санҷида истодаам… (10–20 сония)",
        "ru": "⏳ Проверяю… (10–20 секунд)",
        "en": "⏳ Checking… (10–20 seconds)",
    },
    "photo_unreadable": {
        "tg": "📷 Аксро ҳоло хонда натавонистам.\nЯк дақиқа пас боз фиристед ё матни эълонро нусха карда фиристед.",
        "ru": "📷 Сейчас не получилось прочитать фото.\nПришлите его ещё раз через минуту или скопируйте текст объявления.",
        "en": "📷 I could not read the photo right now.\nSend it again in a minute, or copy the text of the offer.",
    },
    # ---- result
    "head_high": {
        "tg": "🔴 <b>ХАТАРИ БАЛАНД</b>\nПул ва ҳуҷҷат нафиристед!",
        "ru": "🔴 <b>ВЫСОКИЙ РИСК</b>\nНе отправляйте деньги и документы!",
        "en": "🔴 <b>HIGH RISK</b>\nDo not send money or documents!",
    },
    "head_medium": {
        "tg": "🟡 <b>ЭҲТИЁТ ШАВЕД</b>\nПеш аз пардохт ҳамаашро санҷед.",
        "ru": "🟡 <b>ОСТОРОЖНО</b>\nПроверьте всё до оплаты.",
        "en": "🟡 <b>BE CAREFUL</b>\nCheck everything before you pay.",
    },
    "head_low": {
        "tg": "🟢 <b>ХАТАР КАМ</b>\nАммо боз ҳам санҷед.",
        "ru": "🟢 <b>РИСК НИЗКИЙ</b>\nНо всё равно проверьте.",
        "en": "🟢 <b>LOW RISK</b>\nBut still check.",
    },
    "head_unknown": {
        "tg": "⚪ <b>МАЪЛУМОТ КАМ</b>\nМатни пурраи эълон ё акси онро фиристед.",
        "ru": "⚪ <b>МАЛО ДАННЫХ</b>\nПришлите полный текст объявления или его фото.",
        "en": "⚪ <b>NOT ENOUGH INFO</b>\nSend the full text of the offer or a photo of it.",
    },
    "web_checking": {
        "tg": "🔎 Дар интернет месанҷам… (то 30 сония)",
        "ru": "🔎 Проверяю в интернете… (до 30 секунд)",
        "en": "🔎 Checking online… (up to 30 seconds)",
    },
    "web_title": {
        "tg": "🔎 <b>Санҷиш дар интернет</b>",
        "ru": "🔎 <b>Проверка в интернете</b>",
        "en": "🔎 <b>Online check</b>",
    },
    "web_raised": {
        "tg": "⬆️ Хатар баланд шуд: {icon} <b>{word}</b>",
        "ru": "⬆️ Риск повышен: {icon} <b>{word}</b>",
        "en": "⬆️ Risk raised: {icon} <b>{word}</b>",
    },
    "risk_word_high": {"tg": "БАЛАНД", "ru": "ВЫСОКИЙ", "en": "HIGH"},
    "risk_word_medium": {"tg": "МИЁНА", "ru": "СРЕДНИЙ", "en": "MEDIUM"},
    "web_searched": {"tg": "Санҷидам: {what}", "ru": "Проверил: {what}", "en": "Checked: {what}"},
    "web_where": {
        "tg": "🌐 <b>Дар куҷо ҷустам:</b> {where}",
        "ru": "🌐 <b>Где искал:</b> {where}",
        "en": "🌐 <b>Where I looked:</b> {where}",
    },
    "web_found_on": {"tg": "{name} — {n}", "ru": "{name} — {n}", "en": "{name} — {n}"},
    "web_found_title": {"tg": "📌 <b>Чӣ ёфтам:</b>", "ru": "📌 <b>Что нашёл:</b>", "en": "📌 <b>What I found:</b>"},
    "web_advice": {
        "tg": "💡 <b>Маслиҳат:</b> {text}",
        "ru": "💡 <b>Совет:</b> {text}",
        "en": "💡 <b>Advice:</b> {text}",
    },
    "web_reply": {
        "tg": "✍️ <b>Ба миёнарав чӣ нависед</b> (пахш кунед — нусха мешавад):",
        "ru": "✍️ <b>Что написать посреднику</b> (нажмите — скопируется):",
        "en": "✍️ <b>What to write to the recruiter</b> (tap to copy):",
    },
    "head_not_job": {
        "tg": "ℹ️ <b>ИН ЭЪЛОНИ КОР НЕСТ</b>",
        "ru": "ℹ️ <b>ЭТО НЕ ВАКАНСИЯ</b>",
        "en": "ℹ️ <b>THIS IS NOT A JOB OFFER</b>",
    },
    "not_job_tips": {
        "tg": "💡 Ба одамони ношинос пешакӣ пул нафиристед: аввал вохӯрӣ, ҳуҷҷатҳо ва шартнома.\n"
        "Агар ба Шумо кор пешниҳод кунанд — матн ё скриншоташро фиристед, месанҷам.",
        "ru": "💡 Не переводите деньги незнакомым людям заранее: сначала встреча, документы и договор.\n"
        "Если вам предлагают работу — пришлите её текст или скриншот, я проверю.",
        "en": "💡 Do not send money to strangers in advance: first meet, see documents, sign an agreement.\n"
        "If someone offers you a job, send me its text or a screenshot and I will check it.",
    },
    "why": {"tg": "⚠️ <b>Чаро:</b>", "ru": "⚠️ <b>Почему:</b>", "en": "⚠️ <b>Why:</b>"},
    "todo": {"tg": "✅ <b>Чӣ кор кунед:</b>", "ru": "✅ <b>Что делать:</b>", "en": "✅ <b>What to do:</b>"},
    "complaints": {
        "tg": "📞 {display} — {n} нафар шикоят кардаанд",
        "ru": "📞 {display} — жалоб от {n} чел.",
        "en": "📞 {display} — reported by {n} people",
    },
    "similar": {
        "tg": "📋 Ба эълонҳои қаллобии маълум монанд аст ({n})",
        "ru": "📋 Похоже на известные мошеннические объявления ({n})",
        "en": "📋 Looks like known scam ads ({n})",
    },
    "heard": {"tg": "🎤 <i>Шунидам:</i>", "ru": "🎤 <i>Я услышал:</i>", "en": "🎤 <i>I heard:</i>"},
    "offline_note": {
        "tg": "ℹ️ Санҷиш бе интернет-зеҳни сунъӣ гузашт (тахминӣ).",
        "ru": "ℹ️ Проверено без нейросети (упрощённо).",
        "en": "ℹ️ Checked without AI (simplified).",
    },
    # ---- buttons
    "btn_check": {"tg": "🔍 Санҷиши эълон", "ru": "🔍 Проверить объявление", "en": "🔍 Check an offer"},
    "btn_number": {"tg": "📞 Санҷиши рақам", "ru": "📞 Проверить номер", "en": "📞 Check a number"},
    "btn_help": {"tg": "🆘 Кӯмак", "ru": "🆘 Помощь", "en": "🆘 Help"},
    "btn_lang": {"tg": "🌐 Забон", "ru": "🌐 Язык", "en": "🌐 Language"},
    "btn_questions": {"tg": "❓ Чӣ пурсам?", "ru": "❓ Что спросить?", "en": "❓ What to ask?"},
    "btn_report": {"tg": "📢 Шикоят", "ru": "📢 Пожаловаться", "en": "📢 Report"},
    "btn_who_helps": {"tg": "🆘 Кӣ кӯмак мекунад?", "ru": "🆘 Кто поможет?", "en": "🆘 Who can help?"},
    "btn_other": {"tg": "Дигар", "ru": "Другое", "en": "Other"},
    # ---- questions
    "questions": {
        "tg": "❓ <b>Инҳоро аз миёнарав пурсед:</b>",
        "ru": "❓ <b>Спросите у посредника:</b>",
        "en": "❓ <b>Ask the recruiter:</b>",
    },
    "reply": {
        "tg": "✉️ <b>Ҷавоби тайёр</b> (ба матн пахш кунед — нусха мешавад):",
        "ru": "✉️ <b>Готовый ответ</b> (нажмите на текст — он скопируется):",
        "en": "✉️ <b>Ready reply</b> (tap the text to copy it):",
    },
    # ---- report
    "report_channel": {
        "tg": "📢 Эълон аз куҷо омад?",
        "ru": "📢 Откуда пришло объявление?",
        "en": "📢 Where did the offer come from?",
    },
    "report_done": {
        "tg": "Шумо дигаронро аз фиреб ҳимоя кардед. 🙏",
        "ru": "Вы защитили других от обмана. 🙏",
        "en": "You helped protect others from fraud. 🙏",
    },
    # ---- help
    "help_general": {
        "tg": "🆘 <b>Кӣ кӯмак мекунад:</b>\n"
        "• Вазорати меҳнат, муҳоҷират ва шуғли аҳолии ҶТ — маслиҳати ройгон пеш аз сафар.\n"
        "• Агентиҳои бокортаъминкунии дорои иҷозатнома.\n"
        "• Сафорат ё консулгарии ҶТ дар кишвари таъинот.\n\n"
        "❗ Агентии қонунӣ пулро ба корти шахсӣ намехоҳад.",
        "ru": "🆘 <b>Кто поможет:</b>\n"
        "• Министерство труда, миграции и занятости населения РТ — бесплатная консультация до выезда.\n"
        "• Лицензированные агентства по трудоустройству.\n"
        "• Посольство или консульство РТ в стране назначения.\n\n"
        "❗ Законное агентство не просит деньги на личную карту.",
        "en": "🆘 <b>Who can help:</b>\n"
        "• Ministry of Labour, Migration and Employment of Tajikistan — free advice before departure.\n"
        "• Licensed employment agencies.\n"
        "• Tajikistan's embassy or consulate in the destination country.\n\n"
        "❗ A legal agency never asks for money to a personal card.",
    },
    "help_country": {
        "tg": "🆘 <b>{flag} {name}: кӣ кӯмак мекунад</b>",
        "ru": "🆘 <b>{flag} {name}: кто поможет</b>",
        "en": "🆘 <b>{flag} {name}: who can help</b>",
    },
    "official_channel": {
        "tg": "🏛 <b>Роҳи расмӣ:</b>",
        "ru": "🏛 <b>Официальный путь:</b>",
        "en": "🏛 <b>Official way:</b>",
    },
    # ---- identifier check
    "id_high": {
        "tg": "🔴 <b>{display}</b> — {n} нафар шикоят кардаанд.",
        "ru": "🔴 <b>{display}</b> — жалоб от {n} чел.",
        "en": "🔴 <b>{display}</b> — reported by {n} people.",
    },
    "id_medium": {
        "tg": "🟡 <b>{display}</b> — {n} нафар шикоят кардааст.",
        "ru": "🟡 <b>{display}</b> — жалоб от {n} чел.",
        "en": "🟡 <b>{display}</b> — reported by {n} people.",
    },
    "id_unknown": {
        "tg": "⚪ <b>{display}</b> — ҳоло шикоят нест. Ин маънои бехатариро <b>надорад</b>: қаллобон рақамҳоро зуд-зуд иваз мекунанд.",
        "ru": "⚪ <b>{display}</b> — жалоб пока нет. Это <b>не значит</b>, что безопасно: мошенники часто меняют номера.",
        "en": "⚪ <b>{display}</b> — no reports yet. That does <b>not</b> mean it is safe: scammers change numbers often.",
    },
    # ---- pre-payment question (one question, two big buttons)
    "pay_question": {
        "tg": "❓ Аз шумо пулро <b>ба корти шахсӣ</b> ё нақд талаб мекунанд?",
        "ru": "❓ Вас просят перевести деньги <b>на личную карту</b> или отдать наличными?",
        "en": "❓ Are you asked to send money <b>to a personal card</b> or pay in cash?",
    },
    "pay_yes": {
        "tg": "Ҳа, ба корт / нақд",
        "ru": "Да, на карту / наличными",
        "en": "Yes, card / cash",
    },
    "pay_no": {
        "tg": "Не, ба ҳисоби ширкат",
        "ru": "Нет, на счёт компании",
        "en": "No, company account",
    },
    "pay_expired": {
        "tg": "Рақамро боз як бор фиристед — ман онро дигар дар хотир надорам.",
        "ru": "Пришлите номер ещё раз — я его уже не помню.",
        "en": "Send the number again — I no longer remember it.",
    },
    "pay_ad_tip": {
        "tg": "📎 Худи эълон ё скриншотро фиристед — матнро месанҷам: қаллобон кортро иваз мекунанд, аммо матнро не.",
        "ru": "📎 Пришлите само объявление или скриншот — проверю текст: мошенники меняют карты, но не тексты.",
        "en": "📎 Send the ad itself or a screenshot — I will check the text: scammers change cards, not texts.",
    },
    # ---- errors
    "rate_limited": {
        "tg": "⏳ Шумо зиёд фиристодед. Як дақиқа сабр кунед ва боз кӯшиш кунед.",
        "ru": "⏳ Слишком много сообщений. Подождите минуту и попробуйте снова.",
        "en": "⏳ Too many messages. Wait a minute and try again.",
    },
    "unavailable": {
        "tg": "🙏 Хизмат ҳоло кор намекунад. Баъдтар кӯшиш кунед.",
        "ru": "🙏 Сервис сейчас недоступен. Попробуйте позже.",
        "en": "🙏 The service is not available now. Please try later.",
    },
    "voice_unavailable": {
        "tg": "🎤 Паёми овозӣ ҳоло кор намекунад. Лутфан матн нависед ё акс фиристед.",
        "ru": "🎤 Голосовые сейчас не работают. Напишите текст или пришлите фото.",
        "en": "🎤 Voice messages do not work right now. Please type or send a photo.",
    },
    "too_large": {
        "tg": "Файл хеле калон аст. Акси хурдтар ё паёми кӯтоҳтар фиристед.",
        "ru": "Файл слишком большой. Пришлите фото поменьше или голосовое короче.",
        "en": "The file is too big. Send a smaller photo or a shorter voice message.",
    },
    "unsupported": {
        "tg": "Ман матн, акс ва паёми овозиро мефаҳмам. Лутфан яке аз инҳоро фиристед.",
        "ru": "Я понимаю текст, фото и голосовые сообщения. Пришлите одно из них.",
        "en": "I understand text, photos and voice messages. Please send one of them.",
    },
}

ACTIONS: dict[str, dict[str, list[str]]] = {
    "high": {
        "tg": [
            "Пул нафиристед, махсусан ба корти шахсӣ.",
            "Паспорт ва акси онро надиҳед.",
            "Шикоят кунед — дигаронро ҳимоя мекунед.",
        ],
        "ru": [
            "Не переводите деньги, особенно на личную карту.",
            "Не отдавайте паспорт и его фото.",
            "Пожалуйтесь — так вы защитите других.",
        ],
        "en": [
            "Do not send money, especially to a personal card.",
            "Do not give your passport or a photo of it.",
            "Report it — you will protect others.",
        ],
    },
    "medium": {
        "tg": [
            "Номи ширкат, иҷозатнома ва шартномаро пурсед.",
            "То имзои шартнома пул надиҳед.",
            "Тугмаи «❓ Чӣ пурсам?»-ро пахш кунед.",
        ],
        "ru": [
            "Спросите название компании, лицензию и договор.",
            "Не платите до подписания договора.",
            "Нажмите «❓ Что спросить?».",
        ],
        "en": [
            "Ask for the company name, licence and contract.",
            "Do not pay before you sign a contract.",
            "Tap «❓ What to ask?».",
        ],
    },
    "low": {
        "tg": [
            "Иҷозатномаи агентиро санҷед.",
            "Шартномаро пеш аз сафар имзо кунед.",
            "Ҳеҷ гоҳ ба корти шахсӣ пул нафиристед.",
        ],
        "ru": ["Проверьте лицензию агентства.", "Подпишите договор до выезда.", "Никогда не платите на личную карту."],
        "en": ["Check the agency's licence.", "Sign the contract before you leave.", "Never pay to a personal card."],
    },
    "unknown": {
        "tg": ["Матни пурраи эълонро фиристед.", "Ё акси (скриншот) онро фиристед.", "Ё бо овоз нақл кунед 🎤."],
        "ru": ["Пришлите полный текст объявления.", "Или его фото (скриншот).", "Или расскажите голосом 🎤."],
        "en": ["Send the full text of the offer.", "Or a photo (screenshot) of it.", "Or tell me by voice 🎤."],
    },
}

LANG_BUTTONS = (("tg", "🇹🇯 Тоҷикӣ"), ("ru", "🇷🇺 Русский"), ("en", "🇬🇧 English"))
CHANNELS = (("whatsapp", "WhatsApp"), ("telegram", "Telegram"), ("imo", "IMO"), ("sms", "SMS"))


def t(key: str, lang: str, **kw) -> str:
    s = T[key].get(lang) or T[key][DEFAULT_LANG]
    return s.format(**kw) if kw else s


def button_action(text: str) -> str | None:
    """Which main-menu button (in any language) this text is."""
    for key in ("btn_check", "btn_number", "btn_help", "btn_lang"):
        if text.strip() in T[key].values():
            return key
    return None
