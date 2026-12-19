"""Warm up the running server before a demo.

Sends every text from data/demo.json to POST /api/check so the Gemini answers land in
the analysis cache (LLM_CACHE_TTL_MIN, default 30 min; set e.g. 240 on demo day). Then
pasting the same text on stage answers instantly with the same result. A check that came
back with fallback=true is retried (fallback answers are not cached). Finally it checks
the demo number via GET /api/identifier.

Note: each warm-up check is saved like a normal check (it appears in admin stats).

Usage:  python scripts/warmup.py [--base http://localhost:8000] [--retries 2] [--only whatsapp_ru]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

DEMO = Path(__file__).resolve().parent.parent / "data" / "demo.json"


def run_check(client: httpx.Client, base: str, item: dict) -> dict:
    t0 = time.monotonic()
    r = client.post(f"{base}/api/check", data={"text": item["text"], "lang": item["lang"]})
    r.raise_for_status()
    out = r.json()
    out["_ms"] = int((time.monotonic() - t0) * 1000)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    ap.add_argument("--retries", type=int, default=2, help="extra attempts for a check that fell back to rules")
    ap.add_argument("--only", help="id of one demo text")
    a = ap.parse_args()
    base = a.base.rstrip("/")
    demo = json.loads(DEMO.read_text(encoding="utf-8"))

    problems = 0
    with httpx.Client(timeout=60) as client:
        try:
            health = client.get(f"{base}/api/health").json()
        except httpx.HTTPError as exc:
            print(f"Server not reachable at {base}: {exc}")
            return 2
        print(f"Server {base}: llm_enabled={health.get('llm_enabled')}")

        for item in demo["checks"]:
            if a.only and item["id"] != a.only:
                continue
            for attempt in range(a.retries + 1):
                res = run_check(client, base, item)
                if not res["fallback"] or not health.get("llm_enabled"):
                    break
                print(f"  {item['id']}: fallback on attempt {attempt + 1}, retrying in 3 s…")
                time.sleep(3)
            ok = res["risk_level"] == item["expect"]
            ids = ", ".join(f"{m['display']}×{m['reports_count']}" for m in res["matches"]["identifiers"]) or "-"
            flags = ",".join(f["code"] for f in res["red_flags"]) or "-"
            print(
                f"{'OK ' if ok and not res['fallback'] else '!! '}{item['id']:<16} risk={res['risk_level']:<7} "
                f"(expected {item['expect']}) fallback={res['fallback']} {res['_ms']} ms  "
                f"flags={flags}  complaints={ids}"
            )
            problems += (not ok) or res["fallback"]

        r = client.get(f"{base}/api/identifier", params={"value": demo["demo_phone"], "lang": "ru"})
        info = r.json()
        print(
            f"Demo number {info.get('display')}: reports_count={info.get('reports_count')} "
            f"risk={info.get('risk_level')}"
        )
        problems += info.get("risk_level") != "high"

    print("All set." if not problems else f"{problems} item(s) need attention (re-run, or check .env / seed).")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
