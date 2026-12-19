"""Load test: many simultaneous users against a running API.

Each virtual user has its own IP (X-Forwarded-For) so per-IP rate limits behave as with
real people. Without --llm the check texts are long enough for the rule pipeline but the
server should run with LLM_DISABLED=1 (or the Gemini quota is spent). Use a test database:
checks and (with --reports) complaints are written.

Usage:  python scripts/loadtest.py --base http://localhost:8766 --users 30 --seconds 30 [--reports]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

import httpx

DEMO = json.loads((Path(__file__).resolve().parent.parent / "data" / "demo.json").read_text(encoding="utf-8"))


async def user(n: int, base: str, until: float, reports: bool, lat: dict[str, list[float]], codes: Counter) -> None:
    headers = {"X-Forwarded-For": f"10.{n // 250}.{n % 250}.{random.randint(1, 250)}"}
    async with httpx.AsyncClient(base_url=base, timeout=60, headers=headers) as c:
        while time.monotonic() < until:
            item = random.choice(DEMO["checks"])
            kind = random.choices(["check", "identifier", "health", "report"], [5, 3, 1, 1 if reports else 0])[0]
            t0 = time.monotonic()
            try:
                if kind == "check":
                    r = await c.post("/api/check", data={"text": item["text"], "lang": item["lang"]})
                elif kind == "identifier":
                    r = await c.get("/api/identifier", params={"value": DEMO["demo_phone"]})
                elif kind == "health":
                    r = await c.get("/api/health")
                else:
                    phone = f"+99293{random.randint(1000000, 9999999)}"
                    body = {"scheme_type": "prepayment", "channel": "whatsapp", "phone": phone}
                    r = await c.post("/api/reports", json=body)
                codes[f"{kind} {r.status_code}"] += 1
            except httpx.HTTPError as exc:
                codes[f"{kind} {type(exc).__name__}"] += 1
            lat.setdefault(kind, []).append(time.monotonic() - t0)
            await asyncio.sleep(random.uniform(0.05, 0.3))


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8766")
    ap.add_argument("--users", type=int, default=30)
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--reports", action="store_true", help="also create complaints (writes to the DB)")
    a = ap.parse_args()

    lat: dict[str, list[float]] = {}
    codes: Counter = Counter()
    until = time.monotonic() + a.seconds
    await asyncio.gather(*(user(i, a.base, until, a.reports, lat, codes) for i in range(a.users)))

    total = sum(codes.values())
    print(f"{a.users} users × {a.seconds}s → {total} requests ({total / a.seconds:.1f}/s)")
    for kind, xs in sorted(lat.items()):
        xs.sort()
        p95 = xs[int(len(xs) * 0.95) - 1] if len(xs) > 1 else xs[0]
        print(f"  {kind:<10} n={len(xs):<5} p50={statistics.median(xs) * 1000:6.0f} ms  p95={p95 * 1000:6.0f} ms")
    print("  status:", dict(sorted(codes.items())))
    bad = sum(v for k, v in codes.items() if not k.split()[-1].startswith(("2", "429")))
    print("RESULT:", "OK — no errors" if not bad else f"{bad} failed requests")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
