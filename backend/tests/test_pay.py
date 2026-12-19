"""Pre-payment check: a new number is never "safe"; the situation, links and lookups decide."""

import json

import pytest

from app.db import get_db
from app.services import agencies
from app.services.cards import card_facts, luhn_ok


def pay(client, device="dev-pay-0001", **body):
    body.setdefault("lang", "ru")
    return client.post("/api/pay-check", json=body, headers={"X-Device-Id": device})


def codes(res):
    return [s["code"] for s in res["signals"]]


def report(client, device, **body):
    body.setdefault("scheme_type", "prepayment")
    body.setdefault("channel", "telegram")
    r = client.post("/api/reports", json=body, headers={"X-Device-Id": device})
    assert r.status_code == 201, r.text


# ------------------------------------------------------------------------------------------ verdicts


def test_new_number_is_unknown_never_safe(client):
    r = pay(client, value="+992 93 700 00 01")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["risk_level"] == "unknown"
    assert "НЕ значит" in d["summary"]
    assert d["identifier"]["reports_count"] == 0
    assert any("объявление" in s for s in d["steps"])  # nudges to check the whole ad


def test_personal_card_is_high_even_for_a_fresh_number(client):
    d = pay(client, value="+992 93 700 00 02", pay_to="personal_card").json()
    assert d["risk_level"] == "high"
    assert codes(d)[0] == "personal_payment"


@pytest.mark.parametrize(
    ("answers", "risk", "code"),
    [
        ({"pay_to": "cash"}, "high", "cash_payment"),
        ({"purpose": "job_place"}, "high", "job_fee"),
        ({"purpose": "visa"}, "medium", "visa_fee"),
        ({"contract": "no"}, "high", "no_contract"),
        ({"license": "no"}, "medium", "no_license"),
    ],
)
def test_situation_answers(client, answers, risk, code):
    d = pay(client, **answers).json()
    assert d["risk_level"] == risk and code in codes(d)


def test_no_license_cites_the_law(client):
    d = pay(client, license="no").json()
    sig = next(s for s in d["signals"] if s["code"] == "no_license")
    assert sig["legal_ref"] and "1" in sig["legal_ref"]


def test_lawful_answers_are_low_in_every_language(client):
    for lang in ("ru", "tg", "en"):
        d = pay(client, pay_to="company_account", contract="yes", license="yes", purpose="ticket", lang=lang).json()
        assert d["risk_level"] == "low" and d["summary"] and d["steps"]


def test_partly_lawful_is_not_low(client):
    d = pay(client, pay_to="company_account", contract="yes").json()  # licence not confirmed
    assert d["risk_level"] == "unknown"


def test_official_route_is_info_only(client):
    d = pay(client, country="KR", pay_to="company_account", contract="yes", license="yes").json()
    assert "official_channel" in codes(d) and d["risk_level"] == "low"


def test_signals_sorted_most_serious_first(client):
    d = pay(client, value="2200000000000004", country="KR", pay_to="personal_card", purpose="visa").json()
    levels = [s["level"] for s in d["signals"]]
    order = {"high": 0, "medium": 1, "info": 2}
    assert levels == sorted(levels, key=order.get)


def test_empty_and_invalid_requests(client):
    r = pay(client)
    assert r.status_code == 400 and "вопрос" in r.json()["error"]["message"]
    r = pay(client, value="12")
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    assert pay(client, pay_to="bitcoin").status_code == 400  # validation errors are 400 per the contract


# ------------------------------------------------------------------------------------------ number signals


def test_complaints_drive_the_number_signal(client):
    phone = "+992 93 700 00 03"
    report(client, "dev-rep-a001", phone=phone)
    d = pay(client, value=phone).json()
    assert d["risk_level"] == "medium" and "reported_weak" in codes(d)
    report(client, "dev-rep-a002", phone=phone)
    report(client, "dev-rep-a003", phone=phone)
    d = pay(client, value=phone).json()
    assert d["risk_level"] == "high" and "reported" in codes(d)


def test_new_card_linked_to_a_known_scammer_is_high(client):
    """Scammer switched cards: the new card was reported once, together with an old account (3 reports)."""
    old = "@old_scam_recruiter"
    for n in range(3):
        report(client, f"dev-link-{n:04d}", username_or_url=old)
    new_card = "5555555555554444"
    report(client, "dev-link-9999", card=new_card, username_or_url=old)

    d = pay(client, value=new_card).json()
    assert d["risk_level"] == "high"
    assert codes(d)[0] == "linked_scam"
    linked = d["identifier"]["linked"]
    assert linked[0]["display"] == old and linked[0]["reports_count"] == 4
    assert "•••• 4444" not in json.dumps(linked)  # never links to itself


def test_many_people_checking_one_number_warns(client):
    card = "4111111111111111"
    for n in range(3):  # LOOKUPS_ALERT=3 in tests
        assert pay(client, device=f"dev-look-{n:04d}", value=card).json()["identifier"]["lookups_recent"] == n
    d = pay(client, device="dev-look-9999", value=card).json()
    assert d["identifier"]["reports_count"] == 0
    assert d["risk_level"] == "medium" and "many_lookups" in codes(d)


def test_same_person_checking_again_does_not_count(client):
    card = "4000000000000002"  # Luhn-valid test number
    for _ in range(4):
        d = pay(client, device="dev-same-0001", value=card).json()
    assert d["identifier"]["lookups_recent"] == 0
    d = pay(client, device="dev-same-0002", value=card).json()
    assert d["identifier"]["lookups_recent"] == 1  # one OTHER person


def test_old_lookups_are_purged(client):
    async def old_row():
        db = get_db()
        await db.execute(
            "INSERT INTO identifier_lookups (created_at, value_hash, reporter_hash) VALUES (?, ?, ?)",
            ("2000-01-01T00:00:00Z", "old-hash", "old-reporter"),
        )
        await db.commit()

    async def count_old():
        return (
            await (
                await get_db().execute("SELECT COUNT(*) AS n FROM identifier_lookups WHERE value_hash='old-hash'")
            ).fetchone()
        )["n"]

    client.portal.call(old_row)
    assert client.portal.call(count_old) == 1
    pay(client, value="+992 93 700 00 04")
    assert client.portal.call(count_old) == 0


# ------------------------------------------------------------------------------------------ cards


def test_luhn_and_card_systems():
    assert luhn_ok("4111111111111111") and not luhn_ok("4111111111111112")
    assert card_facts("2200000000000004").country == "RU"
    assert card_facts("8600123456781234").system == "uzcard"
    assert card_facts("5555555555554444").system == "mastercard" and card_facts("5555555555554444").country is None
    assert card_facts("2221000000000009").system == "mastercard"
    assert card_facts("9999000000000000").system is None


def test_card_signals(client):
    d = pay(client, value="4111 1111 1111 1112").json()
    assert "card_invalid" in codes(d) and d["identifier"]["card"]["valid"] is False

    d = pay(client, value="2200000000000004", country="KR").json()
    assert "card_foreign" in codes(d) and d["risk_level"] == "medium"
    assert "Россия" in next(s for s in d["signals"] if s["code"] == "card_foreign")["explanation"]

    d = pay(client, value="2200000000000004", country="RU").json()
    assert "card_foreign" not in codes(d) and "card_national" in codes(d)


def test_card_number_is_never_returned(client):
    raw = pay(client, value="2200 0000 0000 0004").text
    assert "2200000000000004" not in raw and "2200 0000 0000 0004" not in raw


# ------------------------------------------------------------------------------------------ agencies


@pytest.fixture
def registry(tmp_path, monkeypatch):
    path = tmp_path / "agencies.json"
    path.write_text(
        json.dumps(
            {
                "source": "test list",
                "updated": "2026-12-01",
                "agencies": [
                    {"name": "ООО «Кор Сервис Плюс»", "license_no": "№ 0123", "valid_until": "2099-01-01"},
                    {"name": "Old Work Agency LLC", "license_no": "0456", "valid_until": "2020-01-01"},
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(agencies, "registry", agencies.load(path))
    yield


def test_agency_registry_not_connected(client):
    d = client.get("/api/agencies/check", params={"q": "Кор Сервис"}).json()
    assert d["status"] == "registry_unavailable"
    d = pay(client, agency="Кор Сервис", pay_to="company_account", contract="yes", license="yes").json()
    assert "agency_registry_unavailable" in codes(d) and d["risk_level"] == "low"  # never "unlicensed" without a list


def test_agency_found_by_name_or_licence(client, registry):
    for q in ("кор сервис", "КОР СЕРВИС ПЛЮС", "0123", "лицензия №0123"):
        d = client.get("/api/agencies/check", params={"q": q}).json()
        assert d["status"] == "licensed", q
        assert d["matches"][0]["name"] == "ООО «Кор Сервис Плюс»" and d["source"] == "test list"


def test_agency_expired_and_unknown(client, registry):
    assert client.get("/api/agencies/check", params={"q": "Old Work"}).json()["status"] == "expired"
    assert client.get("/api/agencies/check", params={"q": "Global Jobs"}).json()["status"] == "not_found"
    assert client.get("/api/agencies/check", params={"q": "ООО"}).json()["status"] == "not_found"  # stop word only

    d = pay(client, agency="Old Work", pay_to="company_account", contract="yes", license="yes").json()
    assert d["risk_level"] == "high" and "agency_expired" in codes(d)
    d = pay(client, agency="Global Jobs", pay_to="company_account", contract="yes", license="yes").json()
    assert d["risk_level"] == "medium" and "agency_not_found" in codes(d)


# ------------------------------------------------------------------------------------------ partner API


def test_partner_api_needs_a_key(client):
    url = "/api/partner/identifier"
    assert client.get(url, params={"value": "+992937000001"}).status_code == 401
    r = client.get(url, params={"value": "+992937000001"}, headers={"X-Partner-Key": "wrong-key-0123456789"})
    assert r.status_code == 401


def test_partner_lookups_are_not_recorded(client):
    phone = "+992 93 700 00 05"
    for n in range(3):
        report(client, f"dev-part-{n:04d}", phone=phone)
    for _ in range(5):
        r = client.get(
            "/api/partner/identifier", params={"value": phone}, headers={"X-Partner-Key": "partner-key-0123456789"}
        )
        assert r.status_code == 200 and r.json()["risk_level"] == "high"
    d = pay(client, device="dev-part-9999", value=phone).json()
    assert d["identifier"]["lookups_recent"] == 0  # bank checks are not "people who were asked to pay"


# ------------------------------------------------------------------------------------------ old endpoint


def test_identifier_endpoint_keeps_contract_and_adds_signals(client):
    d = client.get("/api/identifier", params={"value": "+992 93 700 00 06", "lang": "tg"}).json()
    for key in ("kind", "display", "reports_count", "last_report_at", "schemes", "risk_level", "advice"):
        assert key in d
    assert d["risk_level"] == "unknown" and "кафолат" in d["advice"]  # "not a guarantee"
    assert d["signals"] == [] and d["linked"] == [] and d["card"] is None
