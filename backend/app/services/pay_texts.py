"""Texts for the pre-payment check (/api/pay-check, /api/identifier): signals, summaries, next steps.

Placeholders: {n} count, {days} window, {display} masked identifier, {system} card system, {country} / {dest}
country names, {name} / {license} / {until} agency, {query} what the user typed.
"""

from __future__ import annotations

# code: {lang: (title, explanation)}
SIGNALS: dict[str, dict[str, tuple[str, str]]] = {
    "reported": {
        "ru": ("Жалобы от {n} разных людей", "На этот реквизит уже жаловались. Не переводите деньги."),
        "tg": ("Шикоят аз {n} нафари гуногун", "Ба ин реквизит аллакай шикоят кардаанд. Пул нафиристед."),
        "en": ("Reported by {n} different people", "This has already been reported. Do not send money."),
    },
    "reported_weak": {
        "ru": (
            "Жалобы от {n} чел.",
            "Это ещё не подтверждено, но будьте осторожны: не переводите предоплату на личную карту.",
        ),
        "tg": (
            "Шикоят аз {n} нафар",
            "Ин ҳоло тасдиқ нашудааст, аммо эҳтиёт шавед: пешпардохтро ба корти шахсӣ нафиристед.",
        ),
        "en": ("Reported by {n} people", "Not confirmed yet, but be careful: do not prepay to a personal card."),
    },
    "linked_scam": {
        "ru": (
            "Связан с известным мошенником",
            "Этот реквизит был в жалобе вместе с {display} — на него жалоб: {n}. "
            "Мошенники меняют карты и номера, но оставляют старые контакты.",
        ),
        "tg": (
            "Бо қаллоби маълум алоқаманд аст",
            "Ин реквизит дар шикоят якҷо бо {display} буд — ба он {n} шикоят ҳаст. "
            "Қаллобон корт ва рақамро иваз мекунанд, аммо тамосҳои кӯҳнаро нигоҳ медоранд.",
        ),
        "en": (
            "Linked to a known scammer",
            "This appeared in a report together with {display}, which has {n} reports. "
            "Scammers change cards and numbers but keep their old contacts.",
        ),
    },
    "linked": {
        "ru": (
            "Упоминался вместе с другими реквизитами из жалоб",
            "Был в жалобе вместе с {display} (жалоб: {n}).",
        ),
        "tg": ("Якҷо бо дигар реквизитҳои шикоятҳо омадааст", "Дар шикоят якҷо бо {display} буд (шикоят: {n})."),
        "en": (
            "Mentioned together with other reported details",
            "Appeared in a report together with {display} ({n} reports).",
        ),
    },
    "many_lookups": {
        "ru": (
            "Этот номер проверяли {n} человек за {days} дн.",
            "Мошенники рассылают одну карту многим людям сразу. Если вас просят платить сюда — будьте особенно осторожны.",
        ),
        "tg": (
            "Ин рақамро дар {days} рӯз {n} нафар санҷидаанд",
            "Қаллобон як кортро ба бисёр одамон якбора мефиристанд. Агар аз шумо ба ин ҷо пул талаб кунанд — хеле эҳтиёт шавед.",
        ),
        "en": (
            "{n} people checked this number in {days} days",
            "Scammers send one card to many people at once. If you are asked to pay here, be extra careful.",
        ),
    },
    "card_invalid": {
        "ru": (
            "В номере карты ошибка",
            "Такого номера карты не бывает — проверьте цифры. Если вам прислали именно так, это подозрительно.",
        ),
        "tg": (
            "Дар рақами корт хато ҳаст",
            "Чунин рақами корт вуҷуд надорад — рақамҳоро санҷед. Агар маҳз ҳамин тавр фиристода бошанд, ин шубҳанок аст.",
        ),
        "en": (
            "The card number has an error",
            "No real card has this number — check the digits. If it was sent like this, that is suspicious.",
        ),
    },
    "card_national": {
        "ru": ("Карта «{system}»", "Такие карты выпускают только банки страны: {country}."),
        "tg": ("Корти «{system}»", "Чунин кортҳоро танҳо бонкҳои ин кишвар мебароранд: {country}."),
        "en": ("{system} card", "Only banks in {country} issue these cards."),
    },
    "card_international": {
        "ru": ("Карта {system}", "Международная платёжная система: страну банка по номеру не определить."),
        "tg": ("Корти {system}", "Системаи пардохти байналмилалӣ: кишвари бонкро аз рақам муайян кардан мумкин нест."),
        "en": ("{system} card", "International payment system: the bank's country cannot be told from the number."),
    },
    "card_foreign": {
        "ru": (
            "Карта банка другой страны",
            "Карта «{system}» выпускается в стране {country}, а работа — в стране {dest}. "
            "Законное агентство принимает оплату на счёт своей организации, а не на чужую карту.",
        ),
        "tg": (
            "Корти бонки кишвари дигар",
            "Корти «{system}» дар кишвари {country} бароварда мешавад, аммо кор дар кишвари {dest} аст. "
            "Агентии қонунӣ пардохтро ба ҳисоби ташкилоти худ мегирад, на ба корти бегона.",
        ),
        "en": (
            "A card from another country's bank",
            "{system} cards are issued in {country}, but the job is in {dest}. "
            "A legitimate agency takes payment to its company account, not to someone's card.",
        ),
    },
    "personal_payment": {
        "ru": (
            "Деньги просят на личную карту",
            "Законное агентство берёт оплату только на счёт организации по договору и выдаёт чек. "
            "Перевод на личную карту почти невозможно вернуть.",
        ),
        "tg": (
            "Пулро ба корти шахсӣ талаб мекунанд",
            "Агентии қонунӣ пардохтро танҳо ба ҳисоби ташкилот тибқи шартнома мегирад ва чек медиҳад. "
            "Пули ба корти шахсӣ фиристодаро баргардондан қариб ғайриимкон аст.",
        ),
        "en": (
            "Money is asked to a personal card",
            "A legitimate agency takes payment only to its company account under a contract and gives a receipt. "
            "A transfer to a personal card is almost impossible to get back.",
        ),
    },
    "cash_payment": {
        "ru": (
            "Просят наличные из рук в руки",
            "Без договора и чека вы не докажете, что платили. Законное агентство принимает оплату на счёт и выдаёт чек.",
        ),
        "tg": (
            "Пули нақдро аз даст ба даст талаб мекунанд",
            "Бе шартнома ва чек шумо исбот карда наметавонед, ки пул додаед. Агентии қонунӣ пардохтро ба ҳисоб мегирад ва чек медиҳад.",
        ),
        "en": (
            "Cash in hand is requested",
            "Without a contract and receipt you cannot prove you paid. A legitimate agency takes payment to an account and gives a receipt.",
        ),
    },
    "job_fee": {
        "ru": (
            "Плата «за место» до выезда",
            "Требование заплатить «за место» или «за трудоустройство» до договора — самый частый признак обмана.",
        ),
        "tg": (
            "Пардохт «барои ҷой» то сафар",
            "Талаби пардохт «барои ҷой» ё «барои ба кор гузоштан» то шартнома — аломати маъмултарини қаллобист.",
        ),
        "en": (
            "A fee “for the job” before departure",
            "Being asked to pay “for a place” or “for placement” before a contract is the most common sign of a scam.",
        ),
    },
    "visa_fee": {
        "ru": (
            "Посредник «делает визу» за деньги",
            "Визу выдаёт консульство страны, а при организованном наборе документы оформляют через госорган. "
            "«Быстрая виза» через частное лицо — частая схема с фальшивой визой.",
        ),
        "tg": (
            "Миёнарав барои пул «виза мекунад»",
            "Визаро консулгарии кишвар медиҳад, ҳангоми ҷалби муташаккилона ҳуҷҷатҳо тавассути мақоми давлатӣ омода мешаванд. "
            "«Визаи тез» тавассути шахси хусусӣ — нақшаи маъмул бо визаи қалбакӣ.",
        ),
        "en": (
            "An intermediary “arranges a visa” for money",
            "Visas are issued by the country's consulate; in organized recruitment documents go through the state agency. "
            "A “fast visa” via a private person is a common fake-visa scheme.",
        ),
    },
    "agency_licensed": {
        "ru": (
            "Агентство есть в реестре лицензий",
            "{name}, лицензия {license}. Проверьте, что договор заключается именно с этой организацией и оплата идёт на её счёт.",
        ),
        "tg": (
            "Агентӣ дар феҳристи иҷозатномаҳо ҳаст",
            "{name}, иҷозатнома {license}. Санҷед, ки шартнома маҳз бо ҳамин ташкилот баста мешавад ва пул ба ҳисоби он меравад.",
        ),
        "en": (
            "The agency is in the licence registry",
            "{name}, licence {license}. Make sure the contract is with this very company and the payment goes to its account.",
        ),
    },
    "agency_expired": {
        "ru": (
            "Лицензия агентства истекла",
            "{name}: лицензия действовала до {until}. Без действующей лицензии трудоустраивать за рубежом нельзя.",
        ),
        "tg": (
            "Мӯҳлати иҷозатномаи агентӣ гузаштааст",
            "{name}: иҷозатнома то {until} эътибор дошт. Бе иҷозатномаи амалкунанда ба кор дар хориҷа гузоштан мумкин нест.",
        ),
        "en": (
            "The agency's licence has expired",
            "{name}: the licence was valid until {until}. Placing workers abroad requires a valid licence.",
        ),
    },
    "agency_not_found": {
        "ru": (
            "Агентства нет в реестре лицензий",
            "Не нашли «{query}» в официальном списке. Попросите точное название и номер лицензии — без лицензии трудоустраивать за рубежом нельзя.",
        ),
        "tg": (
            "Агентӣ дар феҳристи иҷозатномаҳо нест",
            "«{query}» дар рӯйхати расмӣ ёфт нашуд. Номи дақиқ ва рақами иҷозатномаро пурсед — бе иҷозатнома ба кор дар хориҷа гузоштан мумкин нест.",
        ),
        "en": (
            "The agency is not in the licence registry",
            "“{query}” is not on the official list. Ask for the exact name and licence number — placing workers abroad requires a licence.",
        ),
    },
    "agency_registry_unavailable": {
        "ru": (
            "Реестр лицензий ещё не подключён",
            "Попросите у агентства номер лицензии и проверьте его в госоргане по миграции — это бесплатно.",
        ),
        "tg": (
            "Феҳристи иҷозатномаҳо ҳоло пайваст нашудааст",
            "Аз агентӣ рақами иҷозатномаро пурсед ва онро дар мақоми давлатии муҳоҷират санҷед — ин ройгон аст.",
        ),
        "en": (
            "The licence registry is not connected yet",
            "Ask the agency for its licence number and check it with the state migration agency — it is free.",
        ),
    },
    "official_channel": {
        "ru": ("Есть официальный путь", "С этой страной есть соглашение: {channel}"),
        "tg": ("Роҳи расмӣ ҳаст", "Бо ин кишвар созишнома ҳаст: {channel}"),
        "en": ("There is an official route", "There is an agreement with this country: {channel}"),
    },
}

SUMMARY: dict[str, dict[str, str]] = {
    "high": {
        "ru": "Не переводите деньги.",
        "tg": "Пул нафиристед.",
        "en": "Do not send money.",
    },
    "medium": {
        "ru": "Не платите, пока не проверите.",
        "tg": "То насанҷед, пул надиҳед.",
        "en": "Do not pay until you have checked.",
    },
    "low": {
        "ru": "Явных признаков обмана нет. Платите только на счёт организации по договору и возьмите чек.",
        "tg": "Аломатҳои равшани қаллобӣ нестанд. Танҳо ба ҳисоби ташкилот тибқи шартнома пардохт кунед ва чек гиред.",
        "en": "No clear signs of a scam. Pay only to the company account under a contract and get a receipt.",
    },
    "unknown": {
        "ru": "Жалоб пока нет — это НЕ значит, что безопасно. Мошенники меняют номера каждый день.",
        "tg": "Ҳоло шикоят нест — ин маънои бехатариро НАДОРАД. Қаллобон ҳар рӯз рақамҳоро иваз мекунанд.",
        "en": "No reports yet — that does NOT mean it is safe. Scammers change numbers every day.",
    },
}

STEPS: dict[str, dict[str, list[str]]] = {
    "high": {
        "ru": [
            "Не переводите деньги.",
            "Сообщите о мошенничестве — это предупредит других.",
            "Бесплатная консультация — в госоргане по миграции.",
        ],
        "tg": [
            "Пул нафиристед.",
            "Дар бораи қаллобӣ хабар диҳед — ин дигаронро огоҳ мекунад.",
            "Машварати ройгон — дар мақоми давлатии муҳоҷират.",
        ],
        "en": [
            "Do not send money.",
            "Report the scam — it warns others.",
            "Free advice — at the state migration agency.",
        ],
    },
    "medium": {
        "ru": [
            "Не платите, пока не получите договор и номер лицензии агентства.",
            "Проверьте само объявление целиком — вставьте текст или скриншот.",
        ],
        "tg": [
            "То шартнома ва рақами иҷозатномаи агентиро нагиред, пул надиҳед.",
            "Худи эълонро пурра санҷед — матн ё скриншотро гузоред.",
        ],
        "en": [
            "Do not pay until you have a contract and the agency's licence number.",
            "Check the whole ad — paste the text or a screenshot.",
        ],
    },
    "unknown": {
        "ru": [
            "Ответьте на вопросы о ситуации — мы оценим риск.",
            "Проверьте само объявление целиком — вставьте текст или скриншот.",
            "Законное агентство не просит деньги на личную карту.",
        ],
        "tg": [
            "Ба саволҳо дар бораи вазъият ҷавоб диҳед — мо хатарро арзёбӣ мекунем.",
            "Худи эълонро пурра санҷед — матн ё скриншотро гузоред.",
            "Агентии қонунӣ пулро ба корти шахсӣ талаб намекунад.",
        ],
        "en": [
            "Answer the questions about the situation — we will assess the risk.",
            "Check the whole ad — paste the text or a screenshot.",
            "A legitimate agency never asks for money to a personal card.",
        ],
    },
    "low": {
        "ru": [
            "Платите только на счёт организации, указанный в договоре.",
            "Возьмите чек и сохраните копию договора.",
        ],
        "tg": [
            "Танҳо ба ҳисоби ташкилот, ки дар шартнома нишон дода шудааст, пардохт кунед.",
            "Чек гиред ва нусхаи шартномаро нигоҳ доред.",
        ],
        "en": [
            "Pay only to the company account stated in the contract.",
            "Get a receipt and keep a copy of the contract.",
        ],
    },
}
