"""Unit tests: extraction, hashing, fallback rules, legal splitting, schema inlining."""

from app.schemas import Analysis
from app.services import fallback
from app.services.extractor import extract, mask_cards
from app.services.hashing import classify, make_phone, make_url
from app.services.llm import inline_schema


def test_extract_mixed_text():
    t = (
        "Звоните +992 90 123 45 67 или 8 (916) 555-12-34, карта 8600-1234-5678-1234, "
        "@Work_Moscow, t.me/rabota_rf, email a.b@mail.ru, сайт https://www.korea-jobs.site/apply/ 150 000 руб"
    )
    got = {(i.kind, i.display) for i in extract(t)}
    assert ("phone", "+992 ••• 45 67") in got
    assert ("phone", "+7 ••• 12 34") in got
    assert ("card", "•••• 1234") in got
    assert ("username", "@work_moscow") in got
    assert ("username", "@rabota_rf") in got  # t.me link == @username
    assert ("url", "korea-jobs.site/apply") in got
    assert not any("mail.ru" in d for _, d in got)  # e-mail is not a link
    assert len([k for k, _ in got if k == "phone"]) == 2  # "150 000" is not a phone


def test_mask_cards():
    assert mask_cards("карта 8600 1234 5678 1234!") == "карта •••• 1234!"


def test_phone_normalization_same_hash():
    a, b, c = make_phone("+992 90 123 45 67"), make_phone("901234567"), make_phone("992901234567")
    assert a.value_hash == b.value_hash == c.value_hash
    assert make_phone("89161234567").value == "+79161234567"


def test_classify():
    assert classify("8600 1234 5678 1234").kind == "card"
    assert classify("+992901234567").kind == "phone"
    assert classify("@Ivan").kind == "username"
    assert classify("https://www.Example.com/").value == "example.com"
    assert classify("12345") is None
    assert make_url("https://telegram.me/s/Job_Channel").kind == "username"


def test_fallback_levels():
    assert fallback.analyze("Работа в Москве, предоплата 3000 сомони на карту, срочно!", "ru").risk_level == "high"
    assert fallback.analyze("Работа в Казани, срочно нужны грузчики на склад, звоните", "ru").risk_level == "medium"
    legit = (
        "ООО «СтройИнвест» (ИНН 7701234567) приглашает монтажников. Зарплата 85 000 руб., "
        "трудовой договор до выезда, агентство с лицензией № 0123."
    )
    assert fallback.analyze(legit, "ru").risk_level == "low"
    assert fallback.analyze("привет", "ru").risk_level == "unknown"


def test_fallback_tajik_and_english():
    tg = fallback.analyze("Барои раводиди Корея 5000 сомонӣ пешпардохт ба корт гузаронед. Шиносномаро фиристед.", "tg")
    codes = {f.code for f in tg.red_flags}
    assert {"prepayment", "passport_request", "bypass_official_channel"} <= codes
    assert tg.country == "KR" and tg.scheme_type == "fake_visa"
    assert tg.red_flags[0].title == "Пешпардохт талаб мекунанд"
    en = fallback.analyze("URGENT! Dubai hotel, $3000. No contract needed. Pay visa fee upfront.", "en")
    assert {"urgency", "no_contract", "prepayment", "high_salary"} <= {f.code for f in en.red_flags}


def test_fallback_legal_refs_only_for_grounded_flags():
    a = fallback.analyze(
        "Работа в Москве, предоплата на карту, без лицензии, через знакомых",
        "ru",
        legal_label=lambda art, lang: f"ст. {art}",
    )
    refs = {f.code: f.legal_ref for f in a.red_flags}
    assert refs["no_license"] == "ст. 1"
    assert refs["prepayment"] is None


def test_split_articles_sequential_only():
    from scripts.load_legal import split_articles

    text = "Моддаи 1. Мафҳумҳо матн. Моддаи 2. Ҳуқуқ тибқи моддаи 17-и Қонун ва Моддаи 17. дар матн. Моддаи 3. Охир."
    arts = [a for a, _ in split_articles(text)]
    assert arts == ["1", "2", "3"]


def test_inline_schema_has_no_refs():
    s = inline_schema(Analysis)
    assert "$defs" not in s and "$ref" not in str(s)
    assert s["properties"]["red_flags"]["items"]["properties"]["code"]["enum"]


def test_inline_schema_keeps_fields_named_title():
    """Regression: a field called 'title' was stripped as metadata → Gemini 400."""
    from app.services.simulator import GradeOut, RecruiterOut

    def check(node):
        if isinstance(node, dict):
            if "required" in node:
                assert set(node["required"]) <= set(node.get("properties", {})), node
            for v in node.values():
                check(v)
        elif isinstance(node, list):
            for v in node:
                check(v)

    for model in (Analysis, GradeOut, RecruiterOut):
        s = inline_schema(model)
        check(s)
        assert "title" not in s  # metadata title removed at top level
    flag = inline_schema(Analysis)["properties"]["red_flags"]["items"]
    assert "title" in flag["properties"]


def test_backup_is_consistent_and_rotated(tmp_path):
    import sqlite3

    from scripts.backup_db import backup

    src = tmp_path / "onesafe.db"
    with sqlite3.connect(src) as c:
        c.execute("CREATE TABLE t (x INTEGER)")
        c.executemany("INSERT INTO t VALUES (?)", [(i,) for i in range(100)])
    out = tmp_path / "backups"
    made = []
    for _ in range(3):
        made.append(backup(src, out, keep=2))
        import time

        time.sleep(1.1)  # file names have one-second resolution
    assert len(list(out.glob("onesafe-*.db"))) == 2 and not made[0].exists()
    with sqlite3.connect(made[-1]) as c:
        assert c.execute("SELECT COUNT(*) FROM t").fetchone()[0] == 100
