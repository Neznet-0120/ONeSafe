"""Seed the database from data/seed_ads.json so matching and the IOM panel work from minute one.

- Scam ads (is_scam=true) become reports, with identifiers (phone/card/@username/link —
  from the explicit fields and from the text) and embeddings (if a Gemini key is set).
- Demo checks: every ad is run through the rule-based analysis (no API quota used) and
  stored as a check with source='seed', spread over the last 14 days, so the dashboard
  chart is not empty. Disable with --no-demo-checks.
- Demo number: +992 90 123 45 67 (ends in 4567, the frontend's mock) is in exactly
  DEMO_PHONE_REPORTS WhatsApp ads, each from a different reporter, so the
  "check before paying" demo shows 3 complaints / high risk.
Idempotent: re-running replaces only previously seeded rows.

Usage:  python scripts/seed.py [--no-embed] [--no-demo-checks]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.db import close_db, init_db, vec_to_blob
from app.services import analyzer
from app.services.extractor import extract, mask_cards
from app.services.hashing import keyed_hash, make_card, make_phone, make_username_or_url
from app.services.legal import legal_index
from app.services.llm import LLMError, llm
from app.services.matcher import identifier_info

DEMO_PHONE = "+992901234567"
DEMO_PHONE_REPORTS = 3


def ts(days_ago: float, rnd: random.Random) -> str:
    t = datetime.now(UTC) - timedelta(days=days_ago, hours=rnd.uniform(0, 10), minutes=rnd.uniform(0, 59))
    return t.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


async def main(embed: bool, demo_checks: bool) -> None:
    ads = json.loads((settings.DATA_DIR / "seed_ads.json").read_text(encoding="utf-8"))
    scams = [a for a in ads if a.get("is_scam")]
    rnd = random.Random(42)

    db = await init_db(settings.DB_PATH)
    await legal_index.load()

    old = [r["id"] for r in await (await db.execute("SELECT id FROM reports WHERE seeded = 1")).fetchall()]
    if old:
        await db.execute(f"DELETE FROM identifiers WHERE report_id IN ({','.join('?' * len(old))})", old)
        await db.execute("DELETE FROM reports WHERE seeded = 1")
    await db.execute("DELETE FROM checks WHERE source = 'seed'")
    await db.commit()

    vectors = [None] * len(scams)
    if embed and llm.enabled:
        print(f"Embedding {len(scams)} reports…")
        try:
            vectors = await llm.embed([mask_cards(a["text"]) for a in scams])
        except LLMError as exc:
            print(f"  ! embeddings failed ({exc}); seeding without them")
    elif embed:
        print("No GEMINI_API_KEY — seeding without embeddings (lexical matching still works).")

    n_ids = 0
    for n, (ad, vec) in enumerate(zip(scams, vectors, strict=True)):
        # Every seed report counts as a separate reporter (no ip_hash: not subject to the daily IP cap).
        cur = await db.execute(
            """INSERT INTO reports (created_at, check_id, scheme_type, country, channel, ad_text, embedding, lang,
                                    seeded, reporter_hash)
               VALUES (?, NULL, ?, ?, ?, ?, ?, ?, 1, ?)""",
            (
                ts(ad.get("days_ago", 0), rnd),
                ad.get("scheme_type") or "other",
                ad.get("country"),
                ad.get("channel") or "other",
                mask_cards(ad["text"]),
                vec_to_blob(vec),
                ad.get("lang"),
                keyed_hash("reporter", f"seed:{n}"),
            ),
        )
        rid = cur.lastrowid
        idents = {}
        for raw, maker in (
            (ad.get("phone"), make_phone),
            (ad.get("card"), make_card),
            (ad.get("username_or_url"), make_username_or_url),
        ):
            if raw and (i := maker(raw)):
                idents[i.value_hash] = i
        for i in extract(ad["text"]):
            idents.setdefault(i.value_hash, i)
        await db.executemany(
            "INSERT INTO identifiers (report_id, kind, value_hash, display) VALUES (?,?,?,?)",
            [(rid, i.kind, i.value_hash, i.display) for i in idents.values()],
        )
        n_ids += len(idents)
    await db.commit()
    print(f"Seeded {len(scams)} reports with {n_ids} identifiers.")
    count, _, _ = await identifier_info(make_phone(DEMO_PHONE))
    mark = "OK" if count == DEMO_PHONE_REPORTS else f"WARNING: expected {DEMO_PHONE_REPORTS}"
    print(f"Demo number {make_phone(DEMO_PHONE).display}: {count} complaints from distinct reporters ({mark}).")

    if demo_checks:
        for ad in ads:
            r = await analyzer.analyze(
                ad["text"], None, None, None, ad.get("lang", "ru"), use_matches=False, use_llm=False
            )
            created = ts(rnd.uniform(0, 13.5), rnd)
            cur = await db.execute(
                """INSERT INTO checks (created_at, source, lang, input_text, risk_level, result_json,
                                      identifiers_json, fallback)
                   VALUES (?, 'seed', ?, ?, ?, '{}', '[]', 1)""",
                (created, ad.get("lang", "ru"), mask_cards(ad["text"]), r.analysis.risk_level),
            )
            res = analyzer.build_result(cur.lastrowid, created, ad.get("lang", "ru"), r)
            await db.execute("UPDATE checks SET result_json = ? WHERE id = ?", (res.model_dump_json(), cur.lastrowid))
        await db.commit()
        print(f"Added {len(ads)} demo checks (source='seed').")
    await close_db()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-embed", action="store_true")
    ap.add_argument("--no-demo-checks", action="store_true")
    a = ap.parse_args()
    asyncio.run(main(embed=not a.no_embed, demo_checks=not a.no_demo_checks))
