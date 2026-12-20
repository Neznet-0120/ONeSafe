"""User-facing texts in three languages (tg / ru / en).

Used by the rule-based fallback, by post-processing of LLM answers and by the
simulator. NOTE: Tajik texts must be reviewed by a native speaker before the demo.
"""

from __future__ import annotations

FLAG_TEXTS: dict[str, dict[str, tuple[str, str]]] = {
    # code: {lang: (title, explanation)}
    "prepayment": {
        "ru": (
            "Требуют предоплату",
            "Законные агентства не берут деньги за трудоустройство на личную карту. После перевода такие «посредники» часто пропадают.",
        ),
        "tg": (
            "Пешпардохт талаб мекунанд",
            "Агентиҳои қонунӣ барои кор пулро ба корти шахсӣ намегиранд. Пас аз интиқоли пул чунин «миёнаравҳо» аксар вақт гум мешаванд.",
        ),
        "en": (
            "Asking for prepayment",
            "Legitimate agencies do not take job-placement money to a personal card. After the transfer such “intermediaries” often disappear.",
        ),
    },
    "no_company": {
        "ru": (
            "Не назван работодатель",
            "Нет названия компании, адреса или контактов работодателя — проверить предложение невозможно.",
        ),
        "tg": (
            "Корфармо номбар нашудааст",
            "Номи ширкат, суроға ё тамоси корфармо нест — санҷидани пешниҳод ғайриимкон аст.",
        ),
        "en": (
            "Employer not named",
            "There is no company name, address or employer contact, so the offer cannot be verified.",
        ),
    },
    "no_contract": {
        "ru": (
            "Нет письменного договора",
            "Без трудового договора вы не сможете доказать условия работы и зарплату. Договор нужно получить до выезда.",
        ),
        "tg": (
            "Шартномаи хаттӣ нест",
            "Бе шартномаи меҳнатӣ шумо шартҳои кор ва музди меҳнатро исбот карда наметавонед. Шартномаро пеш аз сафар гиред.",
        ),
        "en": (
            "No written contract",
            "Without an employment contract you cannot prove the job terms or salary. Get the contract before you leave.",
        ),
    },
    "high_salary": {
        "ru": (
            "Слишком высокая зарплата",
            "Обещанная зарплата намного выше обычной для такой работы. Так заманивают людей.",
        ),
        "tg": (
            "Музди аз ҳад баланд",
            "Музди ваъдашуда аз музди муқаррарии чунин кор хеле баланд аст. Бо ҳамин одамонро фиреб медиҳанд.",
        ),
        "en": (
            "Salary too good to be true",
            "The promised salary is far above normal for this kind of job. This is a common lure.",
        ),
    },
    "urgency": {
        "ru": (
            "Давят срочностью",
            "«Срочно», «мест мало», «только сегодня» — так торопят, чтобы вы не успели проверить.",
        ),
        "tg": (
            "Шитоб мекунонанд",
            "«Зуд», «ҷой кам аст», «танҳо имрӯз» — ин тавр шитоб мекунонанд, то шумо санҷида натавонед.",
        ),
        "en": (
            "Pressure to hurry",
            "“Urgent”, “few places left”, “today only” — pressure so that you do not have time to check.",
        ),
    },
    "passport_request": {
        "ru": (
            "Просят паспорт",
            "Никому не отдавайте паспорт и не присылайте его фото незнакомым людям. Паспорт могут удержать или использовать для обмана.",
        ),
        "tg": (
            "Шиносномаро талаб мекунанд",
            "Шиносномаро ба касе надиҳед ва акси онро ба шахсони ношинос нафиристед. Онро нигоҳ дошта ё барои фиреб истифода бурда метавонанд.",
        ),
        "en": (
            "Asking for your passport",
            "Never hand over your passport or send photos of it to strangers. It can be withheld or misused.",
        ),
    },
    "messenger_only": {
        "ru": (
            "Общение только в мессенджере",
            "Нет офиса, сайта или официального телефона — только WhatsApp или Telegram. Такого человека потом не найти.",
        ),
        "tg": (
            "Танҳо дар мессенҷер",
            "Офис, сомона ё телефони расмӣ нест — танҳо WhatsApp ё Telegram. Баъдан чунин шахсро ёфтан ғайриимкон аст.",
        ),
        "en": (
            "Messenger-only contact",
            "No office, website or official phone — only WhatsApp or Telegram. Such a person cannot be found later.",
        ),
    },
    "refund_promise": {
        "ru": (
            "«Вернём с первой зарплаты»",
            "Обещание вернуть деньги или вычесть их из зарплаты — частая уловка. Часто зарплаты нет вовсе.",
        ),
        "tg": (
            "«Аз музди аввал бармегардонем»",
            "Ваъдаи баргардонидани пул ё аз музд гирифтани он — найранги маъмул аст. Аксар вақт тамоман музд намедиҳанд.",
        ),
        "en": (
            "“We'll refund from your first salary”",
            "Promises to return the money or deduct it from wages are a common trick. Often there is no salary at all.",
        ),
    },
    "no_license": {
        "ru": (
            "Нет лицензии агентства",
            "По закону трудоустройством за рубежом занимаются только агентства с лицензией. Попросите название агентства и номер лицензии.",
        ),
        "tg": (
            "Иҷозатномаи агентӣ нест",
            "Тибқи қонун бо кор таъмин кардан дар хориҷа танҳо агентиҳои дорои иҷозатнома машғуланд. Ном ва рақами иҷозатномаро пурсед.",
        ),
        "en": (
            "No agency licence",
            "By law, only licensed agencies may place people in jobs abroad. Ask for the agency name and licence number.",
        ),
    },
    "bypass_official_channel": {
        "ru": (
            "Есть официальный путь",
            "С этой страной у Таджикистана есть межгосударственное соглашение. Безопаснее ехать через официальный (организованный) набор, а не через частное лицо.",
        ),
        "tg": (
            "Роҳи расмӣ вуҷуд дорад",
            "Тоҷикистон бо ин кишвар созишномаи байнидавлатӣ дорад. Тавассути ҷалби расмӣ (муташаккилона) рафтан бехатартар аст, на тавассути шахси хусусӣ.",
        ),
        "en": (
            "An official route exists",
            "Tajikistan has an intergovernmental agreement with this country. Going through official (organized) recruitment is safer than through a private person.",
        ),
    },
    "paid_info": {
        "ru": (
            "Платная «информация» или «консультация»",
            "Госорган по миграции обязан бесплатно давать информацию о вакансиях и юридические консультации перед выездом.",
        ),
        "tg": (
            "«Маълумот» ё «машварат» барои пул",
            "Мақоми давлатии муҳоҷират вазифадор аст маълумот дар бораи ҷойҳои корӣ ва машварати ҳуқуқиро пеш аз сафар ройгон диҳад.",
        ),
        "en": (
            "Paid “information” or “consultation”",
            "The state migration authority must provide vacancy information and legal advice before departure free of charge.",
        ),
    },
    "other": {
        "ru": ("Подозрительная деталь", "В сообщении есть деталь, которая часто встречается у мошенников."),
        "tg": ("Ҷузъиёти шубҳанок", "Дар паём ҷузъиёте ҳаст, ки аксар вақт дар қаллобон дида мешавад."),
        "en": ("Suspicious detail", "The message contains a detail that is common in scams."),
    },
}

# Law articles each flag is grounded in (verified against the law text).
FLAG_LAW_ARTICLE: dict[str, str] = {
    "no_license": "1",
    "bypass_official_channel": "17",
    "paid_info": "18",
}

NOT_JOB_SUMMARY = {
    "ru": "Это не предложение работы. Я проверяю вакансии и сообщения посредников о работе за рубежом.",
    "tg": "Ин пешниҳоди кор нест. Ман эълонҳои кор ва паёмҳои миёнаравҳоро дар бораи кор дар хориҷа месанҷам.",
    "en": "This is not a job offer. I check job ads and recruiter messages about work abroad.",
}

SUMMARIES: dict[str, dict[str, str]] = {
    "high": {
        "ru": "Высокий риск: в сообщении несколько признаков мошенничества. Не переводите деньги, пока не проверите работодателя и не получите договор.",
        "tg": "Хатари баланд: дар паём якчанд нишонаи қаллобӣ ҳаст. То санҷидани корфармо ва гирифтани шартнома пул нафиристед.",
        "en": "High risk: the message shows several signs of fraud. Do not send money until you have checked the employer and received a contract.",
    },
    "medium": {
        "ru": "Есть тревожный признак. Задайте посреднику вопросы ниже и не платите, пока не получите ответы.",
        "tg": "Нишонаи ташвишовар ҳаст. Ба миёнарав саволҳои зеринро диҳед ва то гирифтани ҷавоб пул напардозед.",
        "en": "There is a warning sign. Ask the intermediary the questions below and do not pay until you get answers.",
    },
    "low": {
        "ru": "Явных признаков обмана не найдено, но это не гарантия. Проверьте компанию и получите договор до выезда.",
        "tg": "Нишонаҳои возеҳи фиреб ёфт нашуд, аммо ин кафолат нест. Ширкатро санҷед ва пеш аз сафар шартнома гиред.",
        "en": "No clear signs of fraud were found, but this is not a guarantee. Check the company and get a contract before leaving.",
    },
    "unknown": {
        "ru": "Мало данных для проверки — будьте осторожны. Пришлите полный текст объявления или скриншот.",
        "tg": "Барои санҷиш маълумот кам аст — эҳтиёт бошед. Матни пурраи эълон ё скриншотро фиристед.",
        "en": "Not enough information to check — be careful. Send the full text of the offer or a screenshot.",
    },
}

MATCH_NOTE: dict[str, str] = {
    "ru": "На этот номер, карту или похожее объявление уже есть жалобы в базе.",
    "tg": "Ба ин рақам, корт ё эълони монанд аллакай шикоятҳо дар база ҳастанд.",
    "en": "This number, card or a similar ad has already been reported.",
}

MATCH_NOTE_WEAK: dict[str, str] = {
    "ru": "На этот номер, карту или похожее объявление уже жаловались (пока 1–2 человека) — будьте осторожны.",
    "tg": "Ба ин рақам, корт ё эълони монанд аллакай шикоят кардаанд (ҳоло 1–2 нафар) — эҳтиёт шавед.",
    "en": "This number, card or a similar ad has been reported by 1–2 people so far — be careful.",
}

MATCH_ADVICE: dict[str, str] = {
    "ru": "Не переводите деньги и не отправляйте документы.",
    "tg": "Пул нафиристед ва ҳуҷҷатҳоро нафиристед.",
    "en": "Do not send money or documents.",
}

QUESTIONS: dict[str, dict[str, str]] = {
    "company": {
        "ru": "Как называется компания-работодатель и где её адрес?",
        "tg": "Номи ширкати корфармо чист ва суроғаи он куҷост?",
        "en": "What is the name of the employer company and its address?",
    },
    "contract": {
        "ru": "Можете прислать трудовой договор до оплаты и до выезда?",
        "tg": "Шартномаи меҳнатиро пеш аз пардохт ва пеш аз сафар фиристода метавонед?",
        "en": "Can you send the employment contract before any payment and before departure?",
    },
    "license": {
        "ru": "Покажите лицензию агентства: название и номер лицензии.",
        "tg": "Иҷозатномаи агентиро нишон диҳед: ном ва рақами иҷозатнома.",
        "en": "Please show the agency licence: name and licence number.",
    },
    "payment": {
        "ru": "За что именно нужно платить и почему на личную карту, а не на счёт компании?",
        "tg": "Маҳз барои чӣ пардохт кардан лозим аст ва чаро ба корти шахсӣ, на ба ҳисоби ширкат?",
        "en": "What exactly is the payment for, and why to a personal card instead of a company account?",
    },
    "salary": {
        "ru": "Какая зарплата указана в договоре и как её будут выплачивать?",
        "tg": "Дар шартнома кадом музд навишта шудааст ва онро чӣ тавр пардохт мекунанд?",
        "en": "What salary is written in the contract and how will it be paid?",
    },
    "visa": {
        "ru": "Какую визу или разрешение на работу я получу и кто его оформляет официально?",
        "tg": "Кадом раводид ё иҷозати корӣ мегирам ва онро кӣ расман омода мекунад?",
        "en": "Which visa or work permit will I get, and who issues it officially?",
    },
    "passport": {
        "ru": "Зачем вам мой паспорт? Я оставлю его у себя.",
        "tg": "Шиносномаи ман ба шумо барои чӣ лозим аст? Ман онро дар худам нигоҳ медорам.",
        "en": "Why do you need my passport? I will keep it with me.",
    },
    "official": {
        "ru": "Идёт ли набор через официальную программу или агентство при Министерстве труда?",
        "tg": "Оё ҷалб тавассути барномаи расмӣ ё агентии назди Вазорати меҳнат сурат мегирад?",
        "en": "Is recruitment done through an official programme or the agency under the Ministry of Labour?",
    },
    "housing": {
        "ru": "Где я буду жить и кто оплачивает жильё и дорогу?",
        "tg": "Ман дар куҷо зиндагӣ мекунам ва манзил ва роҳро кӣ пардохт мекунад?",
        "en": "Where will I live, and who pays for housing and travel?",
    },
}

FLAG_QUESTION: dict[str, str] = {
    "prepayment": "payment",
    "no_company": "company",
    "no_contract": "contract",
    "high_salary": "salary",
    "urgency": "contract",
    "passport_request": "passport",
    "messenger_only": "company",
    "refund_promise": "contract",
    "no_license": "license",
    "bypass_official_channel": "official",
    "paid_info": "official",
    "other": "company",
}
DEFAULT_QUESTION_ORDER = ("company", "contract", "license", "salary", "housing")

SUGGESTED_REPLY: dict[str, str] = {
    "ru": "Здравствуйте! Прежде чем что-то оплачивать, пришлите, пожалуйста, название компании-работодателя, номер лицензии агентства и трудовой договор. Без договора я платить не буду.",
    "tg": "Ассалому алейкум! Пеш аз ҳар гуна пардохт, лутфан номи ширкати корфармо, рақами иҷозатномаи агентӣ ва шартномаи меҳнатиро фиристед. Бе шартнома ман пул намепардозам.",
    "en": "Hello! Before I pay anything, please send me the employer's company name, the agency licence number and the employment contract. I will not pay without a contract.",
}

REPORT_THANKS: dict[str, str] = {
    "ru": "Спасибо! Жалоба сохранена анонимно.",
    "tg": "Ташаккур! Шикоят беном сабт шуд.",
    "en": "Thank you! Your report was saved anonymously.",
}

IDENTIFIER_ADVICE: dict[str, dict[str, str]] = {
    "reported": {
        "ru": "Осторожно: на этот реквизит уже есть жалобы. Не переводите деньги. Законное агентство не просит переводить деньги на личную карту.",
        "tg": "Эҳтиёт: ба ин реквизит аллакай шикоят ҳаст. Пул нафиристед. Агентии қонунӣ интиқоли пулро ба корти шахсӣ талаб намекунад.",
        "en": "Careful: this has already been reported. Do not send money. A legitimate agency never asks for transfers to a personal card.",
    },
    "unconfirmed": {
        "ru": "На этот реквизит уже пожаловались 1–2 человека. Это ещё не подтверждено, но будьте осторожны: не переводите предоплату на личную карту.",
        "tg": "Ба ин реквизит аллакай 1–2 нафар шикоят кардаанд. Ин ҳоло тасдиқ нашудааст, аммо эҳтиёт шавед: пешпардохтро ба корти шахсӣ нафиристед.",
        "en": "1–2 people have already reported this. It is not confirmed yet, but be careful: do not send prepayment to a personal card.",
    },
    "clean": {
        "ru": "Жалоб на этот реквизит пока нет, но это не гарантия. Законное агентство не просит переводить деньги на личную карту.",
        "tg": "Ҳоло ба ин реквизит шикоят нест, аммо ин кафолат нест. Агентии қонунӣ интиқоли пулро ба корти шахсӣ талаб намекунад.",
        "en": "No reports yet, but that is not a guarantee. A legitimate agency never asks for transfers to a personal card.",
    },
}

LANG_NAMES = {"ru": "русский", "tg": "таджикский (кириллица)", "en": "английский"}


def flag_text(code: str, lang: str) -> tuple[str, str]:
    table = FLAG_TEXTS.get(code) or FLAG_TEXTS["other"]
    return table.get(lang) or table["ru"]


def question(key: str, lang: str) -> str:
    return QUESTIONS[key].get(lang) or QUESTIONS[key]["ru"]
