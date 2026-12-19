"""Accuracy of the analyzer on data/seed_ads.json (number for the pitch slide).

Runs every ad through the analysis WITHOUT database matching (otherwise the seeded
reports would make the result look better than it is) and counts:
  scam  → correct if risk is high or medium
  legit → correct if risk is low
Writes eval_result.json.

Usage:
  python scripts/eval.py                  # LLM (falls back to rules per ad if the API fails)
  python scripts/eval.py --fallback-only  # rule-based analysis only
  python scripts/eval.py --rpm 8          # pace LLM calls for the free tier
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import BASE_DIR, settings
from app.db import close_db, init_db
from app.services import analyzer
from app.services.legal import legal_index
from app.services.llm import llm


def pct(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 0.0


async def main(fallback_only: bool, rpm: float, limit: int | None, out: Path) -> None:
    ads = json.loads((settings.DATA_DIR / "seed_ads.json").read_text(encoding="utf-8"))[:limit]
    await init_db(settings.DB_PATH)
    await legal_index.load()
    analyzer.clear_cache()
    use_llm = not fallback_only and llm.enabled
    if not fallback_only and not llm.enabled:
        print("No GEMINI_API_KEY — evaluating the rule-based fallback only.\n")
    delay = 60.0 / rpm if use_llm and rpm > 0 else 0.0

    rows = []
    confusion = Counter()
    by_lang: dict[str, Counter] = defaultdict(Counter)
    modes = Counter()
    for i, ad in enumerate(ads, 1):
        t0 = time.perf_counter()
        r = await analyzer.analyze(
            ad["text"], None, None, None, ad.get("lang", "ru"), use_matches=False, use_llm=use_llm
        )
        risk = r.analysis.risk_level
        scam = bool(ad["is_scam"])
        correct = risk in ("high", "medium") if scam else risk == "low"
        key = ("scam" if scam else "legit") + "→" + risk
        confusion[key] += 1
        by_lang[ad.get("lang", "?")]["total"] += 1
        by_lang[ad.get("lang", "?")]["correct"] += int(correct)
        mode = "fallback" if r.fallback else "llm"
        modes[mode] += 1
        rows.append(
            {
                "i": i,
                "lang": ad.get("lang"),
                "is_scam": scam,
                "risk": risk,
                "correct": correct,
                "mode": mode,
                "flags": [f.code for f in r.analysis.red_flags],
                "text": ad["text"][:80],
            }
        )
        mark = "✓" if correct else "✗"
        print(
            f"{mark} {i:2d} [{ad.get('lang')}] {'SCAM ' if scam else 'legit'} → {risk:7s} ({mode}, "
            f"{time.perf_counter() - t0:.1f}s)  {ad['text'][:60]}"
        )
        if delay and i < len(ads):
            await asyncio.sleep(delay)

    scams = [r for r in rows if r["is_scam"]]
    legit = [r for r in rows if not r["is_scam"]]
    tp = sum(r["correct"] for r in scams)
    tn = sum(r["correct"] for r in legit)
    fp = sum(1 for r in legit if r["risk"] in ("high", "medium"))
    result = {
        "total": len(rows),
        "accuracy_pct": pct(tp + tn, len(rows)),
        "scam_detected_pct": pct(tp, len(scams)),
        "legit_low_pct": pct(tn, len(legit)),
        "precision_pct": pct(tp, tp + fp),
        "scams": len(scams),
        "legit": len(legit),
        "confusion": dict(confusion),
        "by_lang": {
            k: {"total": v["total"], "accuracy_pct": pct(v["correct"], v["total"])} for k, v in by_lang.items()
        },
        "modes": dict(modes),
        "model": settings.LLM_MODEL if use_llm else "rule-based fallback",
        "rows": rows,
    }
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + "=" * 60)
    print(f"Mode: {result['model']}   ({dict(modes)})")
    print(f"Accuracy:           {result['accuracy_pct']}%  ({tp + tn}/{len(rows)})")
    print(f"Scams detected:     {result['scam_detected_pct']}%  ({tp}/{len(scams)} rated high/medium)")
    print(f"Legit rated low:    {result['legit_low_pct']}%  ({tn}/{len(legit)})")
    print(f"Precision:          {result['precision_pct']}%")
    print(f"By language:        {result['by_lang']}")
    print(f"Saved to {out}")
    await close_db()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fallback-only", action="store_true")
    ap.add_argument("--rpm", type=float, default=8.0, help="max LLM requests per minute (free tier ≈ 10)")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", type=Path, default=BASE_DIR / "eval_result.json")
    a = ap.parse_args()
    asyncio.run(main(a.fallback_only, a.rpm, a.limit, a.out))
