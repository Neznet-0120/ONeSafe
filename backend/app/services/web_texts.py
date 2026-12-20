"""User-facing texts of the internet check (ru / tg / en)."""

T: dict[str, dict[str, str]] = {
    "domain_new": {
        "ru": "Сайт {domain} создан всего {days} дн. назад — мошенники часто делают сайты-однодневки.",
        "tg": "Сайти {domain} ҳамагӣ {days} рӯз пеш сохта шудааст — қаллобон аксар вақт сайтҳои якрӯза месозанд.",
        "en": "The site {domain} was created only {days} days ago — scammers often use throwaway sites.",
    },
    "domain_young": {
        "ru": "Сайт {domain} создан недавно: {date}. Проверьте компанию особенно внимательно.",
        "tg": "Сайти {domain} нав сохта шудааст: {date}. Ширкатро бодиққат санҷед.",
        "en": "The site {domain} is new: created {date}. Check the company with extra care.",
    },
    "domain_old": {
        "ru": "Сайт {domain} существует с {year} года. Это не гарантия: мошенники выдают себя за настоящие компании.",
        "tg": "Сайти {domain} аз соли {year} вуҷуд дорад. Ин кафолат нест: қаллобон худро ширкати воқеӣ нишон медиҳанд.",
        "en": "The site {domain} has existed since {year}. That is no guarantee: scammers pose as real companies.",
    },
    "safe_browsing": {
        "ru": "Google помечает ссылку {domain} как опасную (обман или вирус). Не открывайте её.",
        "tg": "Google истиноди {domain}-ро хатарнок (фиреб ё вирус) медонад. Онро накушоед.",
        "en": "Google flags the link {domain} as dangerous (scam or malware). Do not open it.",
    },
    "tg_missing": {
        "ru": "Аккаунт @{name} в Telegram не найден: его удалили или переименовали. Так часто делают мошенники.",
        "tg": "Ҳисоби @{name} дар Telegram ёфт нашуд: нест ё иваз карда шудааст. Қаллобон аксар ҳамин тавр мекунанд.",
        "en": "The Telegram account @{name} was not found: deleted or renamed. Scammers often do that.",
    },
    "tg_channel": {
        "ru": "@{name} — канал или группа в Telegram «{title}», {count}.",
        "tg": "@{name} — канал ё гурӯҳи Telegram «{title}», {count}.",
        "en": "@{name} is a Telegram channel or group “{title}”, {count}.",
    },
    "tg_user": {
        "ru": "@{name} — личный аккаунт в Telegram («{title}»), а не страница компании.",
        "tg": "@{name} — ҳисоби шахсӣ дар Telegram («{title}»), на саҳифаи ширкат.",
        "en": "@{name} is a personal Telegram account (“{title}”), not a company page.",
    },
    "tg_bot": {
        "ru": "@{name} — бот в Telegram («{title}»).",
        "tg": "@{name} — боти Telegram («{title}»).",
        "en": "@{name} is a Telegram bot (“{title}”).",
    },
    "summary_found": {
        "ru": "В интернете найдены тревожные сведения.",
        "tg": "Дар интернет маълумоти ташвишовар ёфт шуд.",
        "en": "Worrying information was found online.",
    },
    "summary_clean": {
        "ru": "В интернете жалоб не найдено. Это не значит, что предложение безопасно: новые номера и сайты ещё никто не успел проверить.",
        "tg": "Дар интернет шикоят ёфт нашуд. Ин маънои бехатариро надорад: рақам ва сайтҳои навро ҳанӯз касе насанҷидааст.",
        "en": "No complaints were found online. That does not make the offer safe: new numbers and sites have not been checked by anyone yet.",
    },
    "summary_partial": {
        "ru": "Поиск в интернете сейчас недоступен, показаны только быстрые проверки.",
        "tg": "Ҷустуҷӯ дар интернет ҳоло дастрас нест, танҳо санҷишҳои зуд нишон дода шуданд.",
        "en": "Internet search is unavailable right now; only quick checks are shown.",
    },
    "summary_nothing": {
        "ru": "В сообщении нет контактов, названия компании или сайта — в интернете проверять нечего.",
        "tg": "Дар паём тамос, номи ширкат ё сайт нест — дар интернет санҷидан чизе нест.",
        "en": "The message has no contacts, company name or website — nothing to look up online.",
    },
}

COUNT = {
    "subscribers": {"ru": "подписчиков: {n}", "tg": "обуначиён: {n}", "en": "{n} subscribers"},
    "members": {"ru": "участников: {n}", "tg": "аъзоён: {n}", "en": "{n} members"},
}


def t(key: str, lang: str, **kw) -> str:
    table = T[key]
    return (table.get(lang) or table["ru"]).format(**kw)


# Where we look. Proper names stay as they are; groups are translated.
PLATFORM_NAMES: dict[str, dict[str, str] | str] = {
    "instagram": "Instagram",
    "facebook": "Facebook",
    "vk": "VK",
    "ok": "Одноклассники",
    "telegram": "Telegram",
    "tiktok": "TikTok",
    "youtube": "YouTube",
    "reviews": {"ru": "отзывы о работодателях", "tg": "шарҳҳо дар бораи корфармоён", "en": "employer reviews"},
    "registry": {"ru": "реестры компаний", "tg": "феҳристи ширкатҳо", "en": "company registries"},
    "jobs": {"ru": "сайты вакансий", "tg": "сайтҳои ҷои кор", "en": "job sites"},
    "maps": {"ru": "карты и справочники", "tg": "харитаҳо ва маълумотномаҳо", "en": "maps and directories"},
    "web": {"ru": "другие сайты", "tg": "дигар сайтҳо", "en": "other websites"},
}


def platform_name(key: str, lang: str) -> str:
    v = PLATFORM_NAMES.get(key, key)
    return v if isinstance(v, str) else (v.get(lang) or v["ru"])
