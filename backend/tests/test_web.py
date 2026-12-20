"""Internet check: target extraction, free checks (mocked network), grounded search parsing, endpoint + cache."""

import asyncio
from types import SimpleNamespace as NS

import httpx
import pytest

from app.schemas import WebFinding
from app.services import webcheck
from app.services.webcheck import domains_in, usernames_in

SCAM = (
    "Работа в Москве, склад. Оформление 3000 сомони на карту. "
    "Пишите @hr_moskva_job или +992 93 555 66 70, сайт rabota-moskva24.ru"
)


def test_targets():
    text = (
        "Пишите ivan@mail.ru, @hr_job, t.me/joinchat/xx, t.me/real_agency, сайт www.Rabota-24.ru/vac, "
        "photo.jpg, wa.me/992935556670, 1.5 тыс"
    )
    assert domains_in(text) == ["rabota-24.ru"]  # e-mail, platforms and files are not sites to check
    assert usernames_in(text) == ["hr_job", "real_agency"]


def run(coro):
    return asyncio.run(coro)


def client_with(handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


TG_PAGES = {
    "/gone_user": '<meta property="og:title" content="Telegram: Contact @gone_user">'
    '<div class="tgme_page_description"></div>',
    "/jobs_tj": '<meta property="og:title" content="Кор дар Русия"><div class="tgme_page_title"><span>Кор</span></div>'
    '<div class="tgme_page_extra">1 234 subscribers</div>',
    "/ivan_hr": '<meta property="og:title" content="Ivan HR"><div class="tgme_page_title"><span>Ivan</span></div>'
    '<div class="tgme_page_extra">@ivan_hr</div>',
    "/some_bot": '<meta property="og:title" content="Bot"><div class="tgme_page_title"></div><a>Start Bot</a>',
}


@pytest.mark.parametrize(
    ("name", "level", "needle"),
    [
        ("gone_user", "medium", "не найден"),
        ("jobs_tj", "info", "1 234"),
        ("ivan_hr", "info", "личный"),
        ("some_bot", "info", "бот"),
    ],
)
def test_telegram_page(name, level, needle):
    async def go():
        async with client_with(lambda r: httpx.Response(200, text=TG_PAGES[r.url.path])) as http:
            return await webcheck.check_telegram(name, "ru", http)

    f = run(go())
    assert f.level == level and needle in f.text and f.sources[0].url == f"https://t.me/{name}"


def test_domain_age_from_rdap():
    from datetime import UTC, datetime, timedelta

    fresh = (datetime.now(UTC) - timedelta(days=5)).strftime("%Y-%m-%dT00:00:00Z")

    def handler(r):
        date = fresh if "new-site" in r.url.path else "2001-04-02T00:00:00Z"
        return httpx.Response(200, json={"events": [{"eventAction": "registration", "eventDate": date}]})

    async def go(d):
        async with client_with(handler) as http:
            return await webcheck.check_domain(d, "ru", http)

    new, old = run(go("new-site.com")), run(go("old-site.com"))
    assert new.level == "medium" and "5 дн" in new.text
    assert old.level == "info" and "2001" in old.text


def fake_response(text, chunks, supports, queries=("q1",)):
    return NS(
        text=text,
        candidates=[
            NS(
                grounding_metadata=NS(
                    grounding_chunks=[NS(web=NS(uri=u, title=t)) for t, u in chunks],
                    grounding_supports=[NS(segment=NS(text=s), grounding_chunk_indices=i) for s, i in supports],
                    web_search_queries=list(queries),
                    search_entry_point=NS(rendered_content="<div>chip</div>"),
                )
            )
        ],
    )


def test_search_keeps_only_grounded_lines(monkeypatch):
    text = (
        "[HIGH] Номер +992 93 555 66 70 указан в предупреждении о мошенниках на сайте форума.\n"
        "[INFO] Компания ООО Ромашка зарегистрирована в 2015 году.\n"
        "[MEDIUM] Выдуманная строка без источника."
    )
    resp = fake_response(
        text,
        [("forum.example", "https://grounding.example/r/1"), ("egrul.example", "https://grounding.example/r/2")],
        [("указан в предупреждении о мошенниках", [0]), ("зарегистрирована в 2015 году", [1])],
    )

    async def search(prompt, timeout=None):
        assert "+992 93 555 66 70" in prompt and "4111" not in prompt
        return resp

    monkeypatch.setattr(webcheck.llm, "search", search)

    def handler(r):  # grounding redirect → real page
        return httpx.Response(302, headers={"location": f"https://real.example{r.url.path}"})

    async def go():
        async with client_with(handler) as http:
            return await webcheck.web_search("Пишите +992 93 555 66 70, карта [скрыто]", "ru", http)

    out = run(go())
    findings = out.findings
    assert [f.level for f in findings] == ["high", "info"]  # the unsupported MEDIUM line is dropped
    assert findings[0].sources[0].url == "https://real.example/r/1" and findings[0].sources[0].title == "real.example"
    assert out.queries == ["q1"] and out.entry_html == "<div>chip</div>"


@pytest.fixture
def no_network(monkeypatch):
    async def none(*a, **kw):
        return None

    async def empty(*a, **kw):
        return []

    monkeypatch.setattr(webcheck, "check_domain", none)
    monkeypatch.setattr(webcheck, "check_safe_browsing", empty)

    async def tg(name, lang, http):
        return WebFinding(kind="telegram", level="medium", text=f"@{name} не найден")

    monkeypatch.setattr(webcheck, "check_telegram", tg)


def test_endpoint_partial_without_search_is_not_cached(client, no_network):
    cid = client.post("/api/check", data={"text": SCAM, "lang": "ru"}).json()["check_id"]
    d = client.post(f"/api/checks/{cid}/web?lang=ru").json()
    assert d["status"] == "partial" and d["check_id"] == cid
    assert "@hr_moskva_job" in d["searched"] and "rabota-moskva24.ru" in d["searched"]
    assert not any("4111" in s for s in d["searched"])
    assert d["findings"][0]["kind"] == "telegram"


def test_endpoint_search_raises_risk_and_caches(client, no_network, monkeypatch):
    text = "Склад в Казани, 90 000 руб, договор до выезда, без оплаты. Звоните +992 93 555 66 99, компания ООО Ромашка."
    check = client.post("/api/check", data={"text": text, "lang": "ru"}).json()
    calls = []

    async def fake_web_search(t, lang, http):
        calls.append(1)
        src = [webcheck.WebSource(title="forum.example", url="https://forum.example/1")]
        f = WebFinding(kind="web", level="high", text="Жалобы на этот номер", sources=src)
        return webcheck.SearchOut([f], ["q"], None, ("web",), "Есть жалобы.", "Не платите.", "Пришлите договор.")

    monkeypatch.setattr(webcheck, "web_search", fake_web_search)
    monkeypatch.setattr(type(webcheck.llm), "available", property(lambda self: True))
    d = client.post(f"/api/checks/{check['check_id']}/web?lang=ru").json()
    assert d["status"] == "done" and d["risk_level"] == "high" and d["raised"] is (check["risk_level"] != "high")
    assert d["findings"][0]["level"] == "high"
    assert d["conclusion"] == "Есть жалобы." and d["advice"] == "Не платите." and d["suggested_reply"]
    assert d["platforms"][0] == {"platform": "web", "name": "другие сайты", "found": 1}
    again = client.post(f"/api/checks/{check['check_id']}/web?lang=ru").json()
    assert again == d and len(calls) == 1  # cached


def test_endpoint_not_job_and_missing(client, no_network):
    rent = "2-комн. квартира в Душанбе, 3 000 с. в месяц, предоплата 1 месяц, звоните +992 93 555 66 98"
    cid = client.post("/api/check", data={"text": rent, "lang": "ru"}).json()["check_id"]
    assert client.post(f"/api/checks/{cid}/web").json()["status"] == "nothing_to_check"
    assert client.post("/api/checks/999999/web").status_code == 404


def test_search_plan_covers_platforms_within_budget():
    plan = webcheck.plan_searches(
        "Звоните +992 93 555 66 70, карта 4111 1111 1111 1111", ["ООО «Стройинвест»"], "Москва"
    )
    assert plan[:3] == [
        ("web", '"Стройинвест" Москва отзывы мошенники'),
        ("social", '"Стройинвест"'),
        ("directories", '"Стройинвест"'),
    ]
    assert ("web", '"+992935556670"') in plan and len(plan) <= webcheck.settings.WEB_MAX_SEARCHES
    assert not any("4111" in q for _, q in plan)  # cards are never searched
    assert webcheck.plan_searches("Пишите в личку", [], None) == []


def test_platform_of():
    assert webcheck.platform_of("https://www.instagram.com/stroy_invest/") == "instagram"
    assert webcheck.platform_of("https://m.vk.com/club1") == "vk"
    assert webcheck.platform_of("https://antijob.net/x") == "reviews"
    assert webcheck.platform_of("https://www.rusprofile.ru/id/1") == "registry"
    assert webcheck.platform_of("https://example.org/") == "web"


def test_tavily_search_reports_platforms_conclusion_and_reply(monkeypatch):
    import json

    from app.services.webcheck import _Entities, _Read

    monkeypatch.setattr(webcheck.settings, "TAVILY_API_KEY", "tvly-test")
    asked = []

    async def fake_json(contents, schema, **kw):
        if schema is _Entities:
            return _Entities(companies=["Стройинвест"], place="Москва")
        listing = contents[0]
        assert "[1] (Instagram)" in listing and "[2] (отзывы о работодателях)" in listing
        return _Read(
            findings=[
                {
                    "level": "high",
                    "text": "На antijob пишут, что Стройинвест не платит и берёт деньги.",
                    "sources": [2],
                },
                {"level": "info", "text": "У компании есть страница в Instagram.", "sources": [1]},
                {"level": "medium", "text": "Без источника.", "sources": []},
            ],
            conclusion="Есть жалобы сотрудников. Подробнее: https://evil.example",
            advice="Не платите до договора.",
            suggested_reply="Здравствуйте, я видел отзывы о невыплатах. Пришлите договор и лицензию.",
        )

    def handler(r):
        body = json.loads(r.content)
        asked.append((body["query"], tuple(body.get("include_domains") or ())))
        if "instagram.com" in body.get("include_domains", []):
            results = [{"title": "stroyinvest", "url": "https://www.instagram.com/stroyinvest/", "content": "..."}]
        elif "antijob.net" in body.get("include_domains", []):
            results = [{"title": "Отзывы", "url": "https://antijob.net/stroyinvest", "content": "..."}]
        else:
            results = []
        return httpx.Response(200, json={"results": results})

    monkeypatch.setattr(webcheck.llm, "generate_json", fake_json)

    async def go():
        async with client_with(handler) as http:
            return await webcheck.search_tavily("Стройинвест, Москва, склад. Пишите в WhatsApp", "ru", http)

    out = run(go())
    assert [q for q, _ in asked] == ['"Стройинвест" Москва отзывы мошенники', '"Стройинвест"', '"Стройинвест"']
    assert asked[0][1] == () and "instagram.com" in asked[1][1] and "antijob.net" in asked[2][1]
    assert [f.level for f in out.findings] == ["high", "info"]  # the unsourced one is dropped
    assert out.findings[0].sources[0].platform == "reviews"
    assert out.findings[0].sources[0].platform_name == "отзывы о работодателях"
    assert "https://" not in out.conclusion and out.advice and "договор" in out.reply
    assert "instagram" in out.searched_platforms and "registry" in out.searched_platforms

    plats = webcheck._platforms(out, out.findings, "ru")  # found ones first, the rest searched with 0
    assert plats[0].found == 1 and {p.platform for p in plats} >= {"web", "instagram", "facebook", "reviews"}


def test_tavily_without_model_searches_numbers_only(monkeypatch):
    monkeypatch.setattr(webcheck.settings, "TAVILY_API_KEY", "tvly-test")

    async def down(*a, **kw):
        raise webcheck.LLMError("quota")

    monkeypatch.setattr(webcheck.llm, "generate_json", down)

    async def go():
        async with client_with(lambda r: httpx.Response(200, json={"results": []})) as http:
            return await webcheck.search_tavily("Пишите +992 93 555 66 70", "ru", http)

    out = run(go())
    assert out.queries[0] == '"+992935556670"' and out.findings == []
