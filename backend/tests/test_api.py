"""Contract and behaviour tests (LLM disabled → rule-based path, plus a mocked LLM path)."""

import asyncio
import io
import json
import re

import pytest

from app.schemas import Analysis, RedFlag
from app.services import texts

SCAM = (
    "Работа в Москве, 150 000 руб., оплата 3000 сомони за оформление на карту 8600 1234 5678 1234. "
    "Срочно, мест мало! Пишите в ватсап +992 90 777 66 55"
)


def assert_error(resp, status, code):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error"}, body
    assert body["error"]["code"] == code
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


# ---------------------------------------------------------------- system & errors


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    d = r.json()
    assert d["ok"] is True and d["llm_enabled"] is False  # contract fields
    assert d["db"] is True and d["legal_chunks"] > 200 and d["llm_state"] == "disabled"
    assert "HASH_SALT" not in r.text and "ADMIN" not in r.text  # config weaknesses are never exposed


def test_unknown_route_and_method_use_error_format(client):
    assert_error(client.get("/api/nope"), 404, "not_found")
    assert_error(client.delete("/api/health"), 405, "bad_request")


def test_validation_error_never_returns_detail(client):
    r = client.post("/api/reports", json={"scheme_type": "nonsense", "channel": "telegram"})
    assert_error(r, 400, "bad_request")
    assert "detail" not in r.text


# ---------------------------------------------------------------- /api/check


def test_check_contract_and_fallback(client):
    r = client.post("/api/check", data={"text": SCAM, "lang": "ru"})
    assert r.status_code == 200, r.text
    d = r.json()
    for key in (
        "check_id",
        "created_at",
        "lang",
        "risk_level",
        "summary",
        "red_flags",
        "matches",
        "questions",
        "suggested_reply",
        "scheme_type",
        "country",
        "identifiers",
        "legal_sources",
        "report_prefill",
        "fallback",
    ):
        assert key in d
    assert d["fallback"] is True
    assert d["risk_level"] == "high"
    assert d["country"] == "RU"
    assert 3 <= len(d["questions"]) <= 5
    codes = {f["code"] for f in d["red_flags"]}
    assert {"prepayment", "urgency"} <= codes
    assert set(d["matches"]) == {"similar_reports", "identifiers"}


def test_card_number_never_returned(client):
    r = client.post("/api/check", data={"text": SCAM, "lang": "ru"})
    raw = r.text.replace(" ", "")
    assert "8600123456781234" not in raw
    assert not re.search(r"1234\s?5678", r.text)
    card = [i for i in r.json()["identifiers"] if i["kind"] == "card"][0]
    assert card == {"kind": "card", "display": "•••• 1234", "value": None}


def test_check_empty_input(client):
    assert_error(client.post("/api/check", data={"text": "  ", "lang": "ru"}), 400, "bad_request")


def test_short_text_is_unknown(client):
    d = client.post("/api/check", data={"text": "привет", "lang": "ru"}).json()
    assert d["risk_level"] == "unknown"


def test_check_languages(client):
    for lang in ("tg", "ru", "en"):
        d = client.post("/api/check", data={"text": SCAM, "lang": lang}).json()
        assert d["lang"] == lang
    d = client.post("/api/check", data={"text": SCAM, "lang": "xx"}).json()
    assert d["lang"] == "tg"  # unknown language → default


def test_get_saved_check(client):
    created = client.post("/api/check", data={"text": SCAM, "lang": "en"}).json()
    got = client.get(f"/api/checks/{created['check_id']}")
    assert got.status_code == 200
    assert got.json() == created
    assert_error(client.get("/api/checks/999999"), 404, "not_found")


def test_image_too_large_and_wrong_type(client):
    big = b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024 + 10)
    r = client.post("/api/check", data={"lang": "ru"}, files={"image": ("a.jpg", io.BytesIO(big), "image/jpeg")})
    assert_error(r, 413, "too_large")
    r = client.post(
        "/api/check", data={"lang": "ru"}, files={"image": ("a.jpg", io.BytesIO(b"not an image"), "image/jpeg")}
    )
    assert_error(r, 400, "bad_request")


def test_image_without_llm_still_answers(client):
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    r = client.post("/api/check", data={"lang": "ru"}, files={"image": ("s.png", io.BytesIO(png), "image/png")})
    assert r.status_code == 200
    d = r.json()
    assert d["fallback"] is True and d["risk_level"] == "unknown"


def test_rate_limit(client):
    codes = [client.post("/api/check", data={"text": "привет", "lang": "ru"}).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20
    assert codes[20] == 429


# ---------------------------------------------------------------- reports & identifier


def _report(client, ip, **body):
    body = {"scheme_type": "prepayment", "channel": "whatsapp", **body}
    return client.post("/api/reports", json=body, headers={"X-Forwarded-For": ip})


def test_report_then_check_is_high_with_count(client):
    phone = "+992 93 111 22 33"
    clean = client.get("/api/identifier", params={"value": phone, "lang": "ru"}).json()
    assert clean["reports_count"] == 0 and clean["last_report_at"] is None and clean["schemes"] == []

    r = client.post(
        "/api/reports", json={"scheme_type": "prepayment", "channel": "whatsapp", "phone": phone, "country": "ru"}
    )
    assert r.status_code == 201, r.text
    assert r.json()["message"] == "Спасибо! Жалоба сохранена анонимно."
    assert r.json()["identifiers"][0]["reports_count"] == 1

    info = client.get("/api/identifier", params={"value": "931112233"}).json()  # 9 digits → +992
    assert info["reports_count"] == 1 and info["risk_level"] == "medium"  # 1 complaint: unconfirmed
    assert info["schemes"] == ["prepayment"] and info["last_report_at"]
    assert "1–2" in info["advice"]

    d = client.post("/api/check", data={"text": f"Кор дар Маскав, тамос {phone}", "lang": "tg"}).json()
    assert d["risk_level"] == "medium"
    assert d["matches"]["identifiers"][0]["reports_count"] == 1

    # The same person reporting again does not add up; 3 different reporters → high.
    assert (
        client.post(
            "/api/reports", json={"scheme_type": "prepayment", "channel": "whatsapp", "phone": phone}
        ).status_code
        == 201
    )
    assert client.get("/api/identifier", params={"value": phone}).json()["reports_count"] == 1
    _report(client, "10.0.0.2", phone=phone)
    _report(client, "10.0.0.3", phone=phone)
    info = client.get("/api/identifier", params={"value": phone}).json()
    assert info["reports_count"] == 3 and info["risk_level"] == "high"
    d = client.post("/api/check", data={"text": f"Кор дар Маскав, тамос {phone}", "lang": "tg"}).json()
    assert d["risk_level"] == "high" and d["matches"]["identifiers"][0]["reports_count"] == 3


def test_device_id_counts_as_separate_reporter(client):
    phone = "+992 93 222 33 44"
    for dev in ("device-aaaa-1111", "device-bbbb-2222", "device-bbbb-2222"):
        r = client.post(
            "/api/reports",
            json={"scheme_type": "prepayment", "channel": "sms", "phone": phone},
            headers={"X-Forwarded-For": "10.1.1.1", "X-Device-Id": dev},
        )
        assert r.status_code == 201
    assert client.get("/api/identifier", params={"value": phone}).json()["reports_count"] == 2


def test_daily_report_cap_per_ip(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "REPORTS_PER_IP_DAY", 2)
    for n in range(2):
        assert _report(client, "10.2.2.2", phone=f"+99293000000{n}").status_code == 201
    assert_error(_report(client, "10.2.2.2", phone="+992930000009"), 429, "rate_limited")
    assert _report(client, "10.2.2.3", phone="+992930000009").status_code == 201  # other IP is fine


def test_report_validation(client):
    assert_error(client.post("/api/reports", json={"scheme_type": "prepayment", "channel": "fax"}), 400, "bad_request")
    assert_error(client.post("/api/reports", json={"scheme_type": "prepayment", "channel": "sms"}), 400, "bad_request")
    assert_error(
        client.post("/api/reports", json={"scheme_type": "prepayment", "channel": "sms", "phone": "12"}),
        400,
        "bad_request",
    )
    assert_error(
        client.post(
            "/api/reports", json={"scheme_type": "other", "channel": "sms", "ad_text": "x", "check_id": 999999}
        ),
        404,
        "not_found",
    )


def test_report_from_check_carries_card(client):
    check = client.post(
        "/api/check",
        data={"text": "Оплата 2000 сомони на карту 5555 4444 3333 2222 за визу в Корею, срочно", "lang": "ru"},
    ).json()
    pre = check["report_prefill"]
    assert pre["card_display"] == "•••• 2222" and pre["check_id"] == check["check_id"]
    r = client.post(
        "/api/reports", json={"scheme_type": "fake_visa", "channel": "telegram", "check_id": check["check_id"]}
    )
    assert r.status_code == 201
    info = client.get("/api/identifier", params={"value": "5555-4444-3333-2222"}).json()
    assert info["kind"] == "card" and info["reports_count"] == 1 and info["display"] == "•••• 2222"


def test_similar_report_offline(client):
    text = "Склад в Новосибирске, грузчики, 190 000 руб. Договор на месте. Взнос за место в общежитии 2200 сомони."
    client.post("/api/reports", json={"scheme_type": "prepayment", "channel": "telegram", "ad_text": text})
    d = client.post("/api/check", data={"text": text.replace("2200", "2500"), "lang": "ru"}).json()
    assert d["matches"]["similar_reports"], d["matches"]
    assert d["matches"]["similar_reports"][0]["similarity"] >= 0.92
    assert d["risk_level"] == "high"


def test_identifier_invalid(client):
    assert_error(client.get("/api/identifier", params={"value": "123"}), 400, "bad_request")
    info = client.get("/api/identifier", params={"value": "https://t.me/Some_Channel"}).json()
    assert info["kind"] == "username" and info["display"] == "@some_channel"


# ---------------------------------------------------------------- share target


def test_share_target_redirects(client):
    r = client.post("/share-target", data={"title": "Вакансия", "text": SCAM, "url": ""}, follow_redirects=False)
    assert r.status_code == 303
    loc = r.headers["location"]
    m = re.fullmatch(r"/#/result/(\d+)", loc)
    assert m, loc
    assert client.get(f"/api/checks/{m.group(1)}").json()["lang"] == "tg"

    client.cookies.set("lang", "en")
    r = client.post("/share-target", data={"text": SCAM}, follow_redirects=False)
    cid = r.headers["location"].rsplit("/", 1)[1]
    assert client.get(f"/api/checks/{cid}").json()["lang"] == "en"
    client.cookies.clear()

    r = client.post("/share-target", data={"title": ""}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/#/check?error=1"


# ---------------------------------------------------------------- countries


def test_countries(client):
    lst = client.get("/api/countries", params={"lang": "ru"}).json()
    assert isinstance(lst, list)
    assert len(lst) == 16
    codes = {c["code"] for c in lst}
    assert {"RU", "KR", "AE", "KZ", "IR", "BE"} <= codes
    ru = client.get("/api/countries/ru", params={"lang": "tg"}).json()
    assert ru["code"] == "RU" and ru["rights"] and ru["checklist"] and ru["official_recruitment"] is True
    assert ru["name"] == "Русия" and ru["where_to_go"]
    assert all(isinstance(a, str) for a in ru["agreements"])
    kz = client.get("/api/countries/KZ").json()
    assert kz["where_to_go"] and kz["summary"] is None
    assert_error(client.get("/api/countries/XX"), 404, "not_found")


# ---------------------------------------------------------------- simulator


def test_simulator_flow(client):
    sc = client.get("/api/sim/scenarios", params={"lang": "ru"}).json()
    assert isinstance(sc, list) and len(sc) >= 3
    start = client.post("/api/sim/start", json={"scenario_id": "ru_prepayment", "lang": "ru"}).json()
    assert start["message"] and start["recruiter_name"] and start["suggestions"]
    sid = start["session_id"]

    t1 = client.post(f"/api/sim/{sid}/message", json={"text": "Как называется компания? Пришлите договор."}).json()
    assert not t1["finished"] and t1["reply"] and t1["fallback"] is True

    t2 = client.post(f"/api/sim/{sid}/message", json={"text": "Без договора и лицензии платить не буду."}).json()
    assert t2["finished"] and t2["reply"] is None
    res = t2["result"]
    assert 0 <= res["score"] <= 100 and res["lesson"]
    noticed = {f["code"] for f in res["noticed"]}
    assert {"prepayment", "no_contract"} <= noticed
    assert noticed.isdisjoint({f["code"] for f in res["missed"]})

    assert_error(client.post(f"/api/sim/{sid}/message", json={"text": "ещё"}), 400, "bad_request")
    assert_error(client.post("/api/sim/nope/message", json={"text": "x"}), 404, "not_found")
    assert_error(client.post("/api/sim/start", json={"scenario_id": "nope"}), 404, "not_found")


def test_simulator_agree_to_pay_caps_score(client):
    sid = client.post("/api/sim/start", json={"scenario_id": "kr_fake_visa", "lang": "en"}).json()["session_id"]
    t = client.post(f"/api/sim/{sid}/message", json={"text": "OK, I will send the money now"}).json()
    assert t["finished"] and t["result"]["score"] <= 30


def test_simulator_ends_after_max_turns(client):
    sid = client.post("/api/sim/start", json={"scenario_id": "ae_no_contract", "lang": "tg"}).json()["session_id"]
    last = None
    for _ in range(6):
        last = client.post(f"/api/sim/{sid}/message", json={"text": "Хм, фаҳмидам"}).json()
    assert last["finished"] and last["turn"] == 6


# ---------------------------------------------------------------- admin


def test_admin(client):
    assert_error(client.get("/api/admin/stats"), 401, "unauthorized")
    assert_error(client.post("/api/admin/login", json={"password": "wrong"}), 401, "unauthorized")
    tok = client.post("/api/admin/login", json={"password": "test-pass"}).json()["token"]
    h = {"Authorization": f"Bearer {tok}"}
    s = client.get("/api/admin/stats", headers=h).json()
    assert len(s["daily"]) == 14
    assert s["totals"]["checks"] > 0 and 0 <= s["totals"]["high_risk_share"] <= 1 and "reports_week" in s["totals"]
    assert s["recent_reports"] and len(s["top_identifiers"]) <= 10
    assert all("•" in t["display"] or t["display"].startswith("@") for t in s["top_identifiers"])

    csv = client.get("/api/admin/export.csv", params={"token": tok})
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    assert csv.content.startswith("\ufeff".encode())
    assert "report_id" in csv.text
    assert_error(client.get("/api/admin/export.csv", headers={"Authorization": "Bearer bad"}), 401, "unauthorized")


def test_voice_without_llm_is_503(client):
    ogg = b"OggS" + b"\x00" * 200
    r = client.post("/api/voice", data={"lang": "ru"}, files={"audio": ("v.ogg", io.BytesIO(ogg), "audio/ogg")})
    assert_error(r, 503, "ai_unavailable")


# ---------------------------------------------------------------- mocked LLM path


def test_llm_path_rules(client, monkeypatch):
    from app.services import analyzer
    from app.services.legal import legal_index

    good_ref = legal_index.law_label("17", "ru")

    async def fake_llm(text, lang, chunks, image, mime):
        return Analysis(
            risk_level="low",
            summary="Похоже на нормальную вакансию.",
            red_flags=[
                RedFlag(code="bypass_official_channel", title="t", explanation="e", legal_ref=good_ref),
                RedFlag(code="no_license", title="t", explanation="e", legal_ref="Закон РТ «О миграции», ст. 99"),
            ],
            questions=["Q1?"],
            suggested_reply="",
            scheme_type=None,
            country="ru",
        )

    monkeypatch.setattr(analyzer, "llm_analyze", fake_llm)
    phone = "+992 98 765 43 29"
    for ip in ("10.3.0.1", "10.3.0.2", "10.3.0.3"):
        _report(client, ip, channel="imo", phone=phone)
    d = client.post(
        "/api/check", data={"text": f"Работа в Москве, звоните {phone}, всё официально", "lang": "ru"}
    ).json()
    assert d["fallback"] is False
    refs = {f["code"]: f["legal_ref"] for f in d["red_flags"]}
    assert refs["bypass_official_channel"] == good_ref  # real fragment kept
    # invented "ст. 99" removed and replaced by the verified article for this flag
    assert refs["no_license"] == legal_index.law_label("1", "ru")
    assert d["risk_level"] == "high"  # 3 reporters → at least high
    assert d["summary"].startswith("На этот номер")
    assert 3 <= len(d["questions"]) <= 5  # padded
    assert d["suggested_reply"]  # filled from template
    assert d["country"] == "RU"
    assert any(s["ref"] == good_ref for s in d["legal_sources"])


def test_rule_flags_merged_into_llm_answer(client, monkeypatch):
    from app.services import analyzer

    async def fake_llm(text, lang, chunks, image, mime):  # the model missed everything
        return Analysis(
            risk_level="low",
            summary="Вакансия выглядит обычной.",
            red_flags=[],
            questions=["Q1?", "Q2?", "Q3?"],
            suggested_reply="Ок",
            scheme_type=None,
            country=None,
        )

    monkeypatch.setattr(analyzer, "llm_analyze", fake_llm)
    text = "Работа в Казани, склад. Для оформления нужна предоплата 2000 сомони, пришлите фото паспорта."
    d = client.post("/api/check", data={"text": text, "lang": "ru"}).json()
    codes = {f["code"] for f in d["red_flags"]}
    assert {"prepayment", "passport_request"} <= codes
    assert d["risk_level"] == "medium" and d["fallback"] is False
    assert all(f["title"] and f["explanation"] for f in d["red_flags"])


def test_prompt_examples_use_real_legal_labels(client):
    from app.services.analyzer import build_prompt
    from app.services.legal import legal_index

    p = build_prompt("текст", "ru", legal_index.core_chunks("ru"))
    for art in ("1", "17", "18"):
        label = legal_index.law_label(art, "ru")
        assert f'"legal_ref":"{label}"' in p
        assert f"[{label}]" in p or label in legal_index.format_for_prompt(legal_index.core_chunks("ru"), "ru")
    assert "{ref_" not in p


def test_readable_ad_is_low_not_unknown(client, monkeypatch):
    from app.services import analyzer

    async def hedging_llm(text, lang, chunks, image, mime):
        return Analysis(
            risk_level="unknown",
            summary="Нужно больше данных.",
            red_flags=[],
            questions=["a", "b", "c"],
            suggested_reply="r",
        )

    monkeypatch.setattr(analyzer, "llm_analyze", hedging_llm)
    ad = (
        "Оператор ЧПУ, Душанбе. Мебельная фабрика РОМСАР. Стаж от 1 года, полный день, зарплата договорная. "
        "Требуется знание раскроя ЛДСП и МДФ."
    )
    d = client.post("/api/check", data={"text": ad, "lang": "ru"}).json()
    assert d["risk_level"] == "low"
    d = client.post("/api/check", data={"text": "Работа есть, пиши в личку быстрее", "lang": "ru"}).json()
    assert d["risk_level"] in ("unknown", "low", "medium")  # short text: rule not applied blindly


def test_image_check_gets_longer_timeout(client, monkeypatch):
    from app.config import settings
    from app.services import analyzer
    from app.services.llm import llm

    seen = {}

    async def fake_generate_json(contents, schema, **kw):
        seen["timeout"] = kw.get("timeout")
        return Analysis(risk_level="low", summary="ok", red_flags=[], questions=["a", "b", "c"], suggested_reply="r")

    monkeypatch.setattr(llm, "generate_json", fake_generate_json)
    asyncio.run(analyzer.llm_analyze("t", "ru", [], b"\xff\xd8\xff", "image/jpeg"))
    assert seen["timeout"] == settings.LLM_IMAGE_TIMEOUT_S


def test_persian_script_in_tajik_output_is_replaced(client, monkeypatch):
    from app.services import analyzer

    async def mixed_llm(text, lang, chunks, image, mime):
        return Analysis(
            risk_level="medium",
            summary="Шартномаро бо دقت омӯзед.",
            red_flags=[
                RedFlag(code="prepayment", title="Пешпардохт", explanation="بسته намешавад", quote="3000 сомонӣ")
            ],
            questions=["Чаро шартнома بسته намешавад?", "Номи ширкат чист?", "Иҷозатнома ҳаст?", "Суроға куҷост?"],
            suggested_reply="Салом! Лутфан шартнома فرستید.",
        )

    monkeypatch.setattr(analyzer, "llm_analyze", mixed_llm)
    d = client.post(
        "/api/check", data={"text": "Кор дар Маскав, пешпардохт 3000 сомонӣ ба корт, тамос дар WhatsApp", "lang": "tg"}
    ).json()
    blob = json.dumps({k: d[k] for k in ("summary", "questions", "suggested_reply", "red_flags")}, ensure_ascii=False)
    assert not analyzer.ARABIC_SCRIPT.search(blob.replace("3000 сомонӣ", ""))
    assert d["summary"] and d["suggested_reply"] and 3 <= len(d["questions"]) <= 5
    assert d["red_flags"][0]["explanation"] == texts.flag_text("prepayment", "tg")[1]


def test_failed_save_leaves_no_half_written_check(client, monkeypatch):
    from app.db import get_db
    from app.services import analyzer

    async def count():
        return (await (await get_db().execute("SELECT COUNT(*) AS n FROM checks")).fetchone())["n"]

    before = client.portal.call(count)

    def boom(*a, **kw):
        raise RuntimeError("disk full")

    monkeypatch.setattr(analyzer, "build_result", boom)
    with pytest.raises(RuntimeError):
        client.post("/api/check", data={"text": "Работа в Москве, предоплата 3000 сомони на карту", "lang": "ru"})
    assert client.portal.call(count) == before  # the INSERT was rolled back
    monkeypatch.undo()
    assert (
        client.post("/api/check", data={"text": "Работа в Москве, предоплата 3000 сомони", "lang": "ru"}).status_code
        == 200
    )


RENT = (
    "2-комн. квартира, 5 этаж, 47м², 46 мкр. Душанбе. 3 000 с. в месяц. Новый ремонт. "
    "Предоплата: 1 месяц. Залог: есть. Животные: запрещены."
)


def test_rent_listing_from_model_is_not_a_job(client, monkeypatch):
    from app.services import analyzer

    async def fake_llm(text, lang, chunks, image, mime):
        return Analysis(
            risk_level="unknown",
            summary="Это объявление об аренде квартиры, а не предложение работы.",
            red_flags=[],
            questions=[],
            suggested_reply="",
            topic="not_job",
            extracted_text=RENT,
        )

    monkeypatch.setattr(analyzer, "llm_analyze", fake_llm)
    d = client.post(
        "/api/check",
        data={"text": "что это?", "lang": "ru"},
        files={"image": ("p.jpg", b"\xff\xd8\xff" + bytes(99), "image/jpeg")},
    ).json()
    assert d["topic"] == "not_job" and d["risk_level"] == "unknown"
    assert d["red_flags"] == []  # «Предоплата: 1 месяц» in a rent listing is not a job-scam flag
    assert d["summary"].startswith("Это объявление об аренде") and d["questions"] == [] and d["scheme_type"] is None


def test_rent_listing_without_llm_is_not_a_job(client):
    d = client.post("/api/check", data={"text": RENT, "lang": "ru"}).json()
    assert d["topic"] == "not_job" and d["risk_level"] == "unknown" and d["red_flags"] == []
    from app.services import texts

    assert d["summary"] == texts.NOT_JOB_SUMMARY["ru"]


def test_job_with_housing_words_is_still_a_job(client):
    text = "Работа в Москве на стройке, жильё (комната) бесплатно, предоплата 3000 сомони на карту за оформление."
    d = client.post("/api/check", data={"text": text, "lang": "ru"}).json()
    assert d["topic"] == "job" and d["risk_level"] in ("medium", "high")


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("Работа на складе в Казани, без предоплаты, договор до выезда.", False),
        ("Работа на складе в Казани. Предоплата: нет. Договор до выезда.", False),
        ("Работа на складе в Казани, нужна предоплата за оформление.", True),
    ],
)
def test_prepayment_negation(text, flagged):
    from app.services.fallback import detect_flags

    found, _ = detect_flags(text)
    assert ("prepayment" in {c for c, _ in found}) is flagged
