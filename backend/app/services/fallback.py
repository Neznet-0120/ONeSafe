"""Rule-based analysis used whenever the LLM is unavailable (spec 5.5).

Keyword/regex dictionaries per flag in Russian, Tajik (Cyrillic) and English,
plus common Latin transliterations. Risk: 2+ flags or a DB match → high; 1 → medium;
0 flags and text > 30 chars → low; otherwise unknown.
"""

from __future__ import annotations

import re

from app.schemas import Analysis, RedFlag
from app.services import texts

RX_FLAGS = re.IGNORECASE | re.UNICODE


def _rx(*patterns: str) -> list[re.Pattern]:
    return [re.compile(p, RX_FLAGS) for p in patterns]


MONEY = r"(?:\d[\d\s.,]*\s*(?:сомон|сом\b|смн|руб|р\.|₽|\$|usd|долл|доллар|евро|€|тенге|дирхам|aed|вон|won))"

FLAG_PATTERNS: dict[str, list[re.Pattern]] = {
    "prepayment": _rx(
        r"(?<!без )(?<!нет )(?<!no )предоплат(?!\w*\s*[:\-–—]?\s*(?:нет|не (?:нужн|требу)))",
        r"оплат\w* (?:за|сразу|вперед|вперёд)",
        r"плат\w* за (?:оформлени|визу|билет|документ|приглашени|мест|работу|трудоустройств|патент)",
        r"(?:перевед|перевод|скин|отправ)\w*.{0,30}на (?:карт|номер|счёт|счет|кошел)",
        r"на (?:карту|карта) .{0,25}" + MONEY,
        MONEY + r".{0,40}(?:за оформлен|за визу|за документ|на карт|предоплат|вперед|вперёд|сразу)",
        r"деньги вперед|деньги вперёд|аванс(?:ом)? за|взнос|залог за|сбор за оформление|депозит",
        r"пардохти пешак|пешпардохт|пули пеша|пул барои (?:ҳуҷҷат|виза|раводид|чипта|ҷой|кор)|ба корт (?:гузарон|равон|фирист)",
        r"пулро ба корт|пардохт барои (?:ҳуҷҷат|виза|раводид|даъватнома)",
        r"prepay|upfront|up-front|advance (?:payment|fee)|processing fee|registration fee|visa fee|deposit|pay (?:first|before)",
        r"transfer.{0,20}(?:card|account)",
        r"predoplat|na kartu|pul ba kart",
    ),
    "no_contract": _rx(
        r"без (?:договора|контракта|оформления|документов)",
        r"договор (?:не нужен|не обязателен|потом|на месте|по приезд)",
        r"контракт (?:не нужен|потом|на месте)",
        r"неофициальн|в ч[её]рную|без официального",
        r"бе шартнома|шартнома (?:лозим нест|баъд|дар ҷой)",
        r"no contract|without (?:a )?contract|contract (?:on arrival|later|not needed)",
        r"bez dogovora",
    ),
    "high_salary": _rx(
        r"(?:высок|больш)\w* (?:зарплат|заработ|доход)",
        r"л[её]гкие деньги|легкий заработок|заработ\w* до",
        r"музди (?:баланд|калон)|пули зиёд",
        r"high (?:salary|pay|income)|easy money|earn up to",
    ),
    "urgency": _rx(
        r"срочно|мест\w* (?:мало|ограничен)|осталось \d+ мест|только сегодня|успей|последн\w* мест|до завтра|торопит|быстрее",
        r"\bзуд\b|фавран|ҷой(?:ҳо)? кам|ҷойҳо маҳдуд|танҳо имрӯз|шитоб",
        r"urgent|hurry|limited (?:places|seats|spots)|today only|last chance|asap",
        r"srochno",
    ),
    "passport_request": _rx(
        r"паспорт.{0,40}(?:отда|оставит|оставь|сдат|сдай|у нас|забер|пришл|отправ|фото|скан|оригинал)",
        r"(?:отда|сда|пришл|отправ|оставь)\w*.{0,20}паспорт",
        r"оригинал паспорта",
        r"шиноснома.{0,40}(?:диҳ|супор|фирист|гузор|акс)",
        r"(?:диҳ|супор|фирист)\w*.{0,20}шиноснома",
        r"passport.{0,30}(?:send|hand|give|leave|photo|scan|original)|(?:send|hand over|give)\w*.{0,20}passport",
    ),
    "messenger_only": _rx(
        r"только (?:в|по|через) (?:whatsapp|ватсап|вотсап|телеграм|telegram|imo|имо|личк|лс)",
        r"пиш\w* (?:в|на) (?:лс|личку|директ|whatsapp|ватсап|вотсап|телеграм|telegram|imo|имо)",
        r"звонить не надо|не звоните|только переписка",
        r"фақат (?:дар|тавассути) (?:whatsapp|telegram|imo|ватсап|телеграм)",
        r"only (?:on |via |through )?(?:whatsapp|telegram|imo|dm)|dm me|message me on (?:whatsapp|telegram)",
    ),
    "refund_promise": _rx(
        r"верн\w* (?:с|из|после) (?:перв\w* )?зарплат",
        r"вычт\w* из зарплат|удерж\w* из зарплат|отработа\w*",
        r"деньги верн|вернем деньги|вернём деньги|возврат (?:денег|средств) гарантир",
        r"аз музди (?:аввал|якум)|пулро бармегардон|бармегардонем",
        r"refund|deduct\w* from (?:your )?salary|pay (?:it )?back from (?:your )?(?:first )?salary|money back",
    ),
    "no_license": _rx(
        r"без лиценз|лицензи\w* (?:не нужн|не требу|нет)|частн\w* (?:набор|лицо|оформлени)",
        r"через знаком|свой человек|знаком\w* в (?:консульств|посольств|миграц)|сам\w* (?:оформлю|отправлю)",
        r"бе иҷозатнома|иҷозатнома лозим нест|шиносҳо",
        r"no licen[cs]e|licen[cs]e (?:not needed|not required)",
    ),
    "paid_info": _rx(
        r"платн\w* (?:консультац|информац)|(?:оплат|плат)\w* за (?:консультац|информац|список|базу|контакт)",
        r"(?:купи|продам|продаю|продаём|продаем)\w* (?:вакансии|базу|контакты работодател)|доступ к (?:вакансиям|базе) за",
        r"маълумот барои пул|машварат(?:и)? пулак|барои машварат пул",
        r"pay\w* for (?:consultation|information|job list|contacts)|paid consultation",
    ),
}

COUNTRY_PATTERNS: dict[str, re.Pattern] = {
    code: re.compile(p, RX_FLAGS)
    for code, p in {
        "RU": r"росси|москв|\bмск\b|петербург|\bспб\b|питер|екатеринбург|новосибирск|казан[ьи]|самар|сургут|якутск|russia|moscow|русия|маскав",
        "KR": r"коре[яюие]|сеул|пусан|korea|seoul|busan|куриё",
        "AE": r"\bоаэ\b|дуба[йея]|абу-?даби|шарджа|эмират|\buae\b|dubai|abu dhabi|sharjah|\bама\b|аморат",
        "KZ": r"казахстан|алмат|астан[аеы]|шымкент|қазоқистон|kazakhstan|almaty|astana",
        "KG": r"кыргыз|киргиз|бишкек|қирғиз|kyrgyz|bishkek",
        "BY": r"беларус|белорус|минск|belarus|minsk",
        "AZ": r"азербайджан|баку|озарбойҷон|azerbaijan|baku",
        "JP": r"япони|токио|осака|ҷопон|japan|tokyo|osaka",
        "CN": r"китай|кита[ея]|пекин|урумчи|шанха|\bчин\b|china|beijing|shanghai|urumqi",
        "TR": r"турци|турке|стамбул|анкар|анталь|туркия|turkey|turkiye|türkiye|istanbul",
        "QA": r"катар|доха|қатар|qatar|doha",
        "KW": r"кувейт|қувайт|kuwait",
        "DE": r"германи|бавари|мюнхен|берлин|олмон|germany|bavaria|munich|berlin",
        "BE": r"бельги|брюссел|белгия|belgium|brussels",
        "IN": r"инди[яюи]\b|ҳиндустон|india\b",
        "IR": r"\bиран|тегеран|эрон|\biran\b|tehran",
        "PL": r"польш|варшав|poland|warsaw|лаҳистон",
        "GB": r"великобритан|англи[яюи]|лондон|\buk\b|britain|england|london",
        "US": r"\bсша\b|америк|\busa\b|america",
        "LT": r"литв|вильнюс|lithuania",
        "CZ": r"чехи|прага|czech|prague",
    }.items()
}
AGREEMENT_COUNTRIES = {"RU", "KZ", "KG", "BY", "AZ", "KR", "JP", "CN", "TR", "AE", "QA", "KW", "DE", "BE", "IN", "IR"}

OFFICIAL_RX = re.compile(
    r"оргнабор|организованн\w* набор|министерств|минтруд|агентств\w* (?:по )?(?:трудоустройств|занятост)\w* за (?:границ|рубеж)|"
    r"\beps\b|hrd korea|eps-topik|вазорати меҳнат|ҷалби муташаккил|агентии шуғли хориҷ|ministry of labo|official programme|"
    r"лиценз\w* №|номер лицензии|иҷозатномаи №|licen[cs]e no",
    RX_FLAGS,
)
COMPANY_RX = re.compile(
    r"\b(?:ооо|оао|зао|ао|ип|llc|ltd|inc|gmbh|co\.)\b|компани\w* «|«[^»]{3,40}»|\"[^\"]{3,40}\"|ширкати|\bинн\b|"
    r"адрес:|суроға|address:|www\.|https?://|\.(?:ru|com|tj|kr|ae)\b",
    RX_FLAGS,
)
INTERMEDIARY_RX = re.compile(
    r"оформ\w*|отправ\w* (?:вас|на работу)|помог\w* (?:уехать|устроиться|с работой)|посредник|вербов|"
    r"мефирист|ҳуҷҷат омода|кор меёбам|we (?:arrange|send|process)|i will (?:send|arrange)",
    RX_FLAGS,
)
VISA_RX = re.compile(
    r"\bвиз[ауые]|приглашени|раводид|даъватнома|\bvisa\b|\be-?9\b|патент|разрешени\w* на работу|work permit", RX_FLAGS
)
AGENCY_RX = re.compile(
    r"агентств|агентӣ|agency|центр трудоустройств|кадров\w* (?:центр|агент)|recruitment (?:centre|center|company)",
    RX_FLAGS,
)
SALARY_RX = re.compile(
    r"(\d{1,3}(?:[ .,]?\d{3})+|\d+)\s*(тыс\.?|к\b|000)?\s*(руб|₽|р\b|\$|usd|долл|доллар|евро|€|дирхам|aed)", RX_FLAGS
)


def detect_country(text: str) -> str | None:
    for code, rx in COUNTRY_PATTERNS.items():
        if rx.search(text):
            return code
    return None


def _quote(text: str, m: re.Match, width: int = 20) -> str:
    start, end = max(0, m.start() - width), min(len(text), m.end() + width)
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    q = re.sub(r"\s+", " ", text[start:end]).strip(" ,.;:")
    return q if len(q) <= 110 else q[:107] + "…"


SALARY_PREFIX_RX = re.compile(r"(\$|€|£|usd|eur)\s?(\d{1,3}(?:[ ,.]?\d{3})+|\d+)", RX_FLAGS)


def _salary_too_high(text: str) -> re.Match | None:
    found = [(m, m.group(1), m.group(2), m.group(3)) for m in SALARY_RX.finditer(text)]
    found += [(m, m.group(2), None, m.group(1)) for m in SALARY_PREFIX_RX.finditer(text)]
    for m, number, mult, currency in found:
        num = int(re.sub(r"\D", "", number) or 0)
        if mult and mult.lower().startswith(("тыс", "к")):
            num *= 1000
        cur = {"£": "$", "eur": "€"}.get(currency.lower(), currency.lower())
        if cur in ("руб", "₽", "р") and num >= 180_000:
            return m
        if cur in ("$", "usd", "долл", "доллар", "евро", "€") and 2_500 <= num <= 100_000:
            return m
        if cur in ("дирхам", "aed") and num >= 9_000:
            return m
    return None


def detect_flags(text: str, *, has_identifiers: bool = False) -> tuple[list[tuple[str, str | None]], str | None]:
    """[(flag_code, quote)], detected country."""
    found: list[tuple[str, str | None]] = []
    for code, patterns in FLAG_PATTERNS.items():
        for rx in patterns:
            m = rx.search(text)
            if m:
                found.append((code, _quote(text, m)))
                break
    codes = {c for c, _ in found}

    if "high_salary" not in codes:
        m = _salary_too_high(text)
        if m:
            found.append(("high_salary", _quote(text, m)))
            codes.add("high_salary")

    long_enough = len(text.strip()) > 60
    has_official = bool(OFFICIAL_RX.search(text))
    if long_enough and not COMPANY_RX.search(text) and not has_official and (codes or has_identifiers):
        found.append(("no_company", None))
        codes.add("no_company")

    if (
        "no_license" not in codes
        and not has_official
        and not re.search(r"лиценз|иҷозатнома|licen[cs]e", text, RX_FLAGS)
    ):
        m = INTERMEDIARY_RX.search(text)
        if m and ("prepayment" in codes or "no_company" in codes):
            found.append(("no_license", _quote(text, m)))
            codes.add("no_license")

    country = detect_country(text)
    money_flags = codes & {"prepayment", "no_license", "paid_info", "refund_promise"}
    exclusive_channel = country == "KR"  # EPS: only the state AEA may send workers (Korea MoU, para. 3)
    if (
        country in AGREEMENT_COUNTRIES
        and not has_official
        and (money_flags or (exclusive_channel and (has_identifiers or codes)))
    ):
        found.append(("bypass_official_channel", None))
    return found, country


def guess_scheme(codes: set[str], text: str) -> str | None:
    if not codes:
        return None
    if VISA_RX.search(text):
        return "fake_visa"
    if AGENCY_RX.search(text):
        return "fake_agency"
    if "prepayment" in codes or "refund_promise" in codes:
        return "prepayment"
    if "no_contract" in codes:
        return "no_contract"
    return "other"


def build_questions(codes: list[str], lang: str, n: int = 4) -> list[str]:
    keys: list[str] = []
    for c in codes:
        k = texts.FLAG_QUESTION.get(c)
        if k and k not in keys:
            keys.append(k)
    for k in texts.DEFAULT_QUESTION_ORDER:
        if len(keys) >= n:
            break
        if k not in keys:
            keys.append(k)
    return [texts.question(k, lang) for k in keys[: max(3, min(n, 5))]]


# Not a job offer: housing, sales, services. Only used when there is no word about work at all.
NOT_JOB_RX = re.compile(
    r"квартир|комнат|\d[\s-]*комн|сда[её]тся|сдаю|сниму|аренд|посуточн|ипотек|новостро|недвижимост|"
    r"продаю|прода[её]тся|продам|куплю|б/у|в рассрочку|автомобил|пробег|"
    r"хона(?:и)? иҷора|иҷора|ба иҷора|фурӯш|мефурӯшам|мехарам|ҳуҷра|"
    r"for rent|for sale|apartment|bedroom|flat to let",
    re.IGNORECASE | re.UNICODE,
)
JOB_RX = re.compile(
    r"ваканс|работ|рабоч|зарплат|оклад|трудоустр|вахт|смен[аы]|разнорабоч|грузчик|"
    r"\bкор(?:и|ҳо|ро|ӣ|ёб\w*)?\b|маош|музд|корфармо|"
    r"\bjob|\bwork|salary|hiring|vacanc|employ",
    re.IGNORECASE | re.UNICODE,
)


def detect_topic(text: str) -> str:
    """'not_job' for a rent / sale listing that says nothing about work, else 'job'."""
    t = text or ""
    return "not_job" if NOT_JOB_RX.search(t) and not JOB_RX.search(t) else "job"


def analyze(text: str, lang: str, *, has_identifiers: bool = False, legal_label=None) -> Analysis:
    """Analysis without any network call. `legal_label(article, lang)` builds law citations."""
    text = text or ""
    found, country = detect_flags(text, has_identifiers=has_identifiers)
    codes = [c for c, _ in found]

    if len(found) >= 2:
        risk = "high"
    elif len(found) == 1:
        risk = "medium"
    elif len(text.strip()) > 30:
        risk = "low"
    else:
        risk = "unknown"

    red_flags = []
    for code, quote in found:
        title, expl = texts.flag_text(code, lang)
        ref = None
        if legal_label and code in texts.FLAG_LAW_ARTICLE:
            ref = legal_label(texts.FLAG_LAW_ARTICLE[code], lang)
        red_flags.append(RedFlag(code=code, title=title, explanation=expl, quote=quote, legal_ref=ref))

    return Analysis(
        risk_level=risk,
        summary=texts.SUMMARIES[risk][lang],
        red_flags=red_flags,
        questions=build_questions(codes, lang),
        suggested_reply=texts.SUGGESTED_REPLY[lang],
        scheme_type=guess_scheme(set(codes), text),
        country=country,
    )
