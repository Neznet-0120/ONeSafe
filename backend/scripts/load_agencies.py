"""Load the OFFICIAL list of licensed recruitment agencies into data/agencies.json.

CSV (UTF-8, header row): name,license_no,valid_until,phone,address,aliases
  valid_until — YYYY-MM-DD or DD.MM.YYYY (empty = no expiry date); aliases — other names separated by ';'.

Usage:  python scripts/load_agencies.py list.csv --source "Министерство труда РТ, письмо №… от …"
Then restart the API. Only load lists received from the authorities — never names taken from ads.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings
from app.services.agencies import load


def parse_date(raw: str) -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            pass
    raise ValueError(f"bad date {raw!r}: use YYYY-MM-DD or DD.MM.YYYY")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", type=Path)
    ap.add_argument("--source", required=True, help="where the list came from (shown to users)")
    ap.add_argument("--out", type=Path, default=settings.AGENCIES_PATH)
    a = ap.parse_args()

    agencies = []
    with a.csv.open(encoding="utf-8-sig", newline="") as f:
        for n, row in enumerate(csv.DictReader(f), start=2):
            name = (row.get("name") or "").strip()
            if not name:
                print(f"line {n}: no name, skipped")
                continue
            try:
                until = parse_date(row.get("valid_until", ""))
            except ValueError as exc:
                print(f"line {n}: {exc}")
                return 1
            agencies.append(
                {
                    "name": name,
                    "license_no": (row.get("license_no") or "").strip() or None,
                    "valid_until": until,
                    "phone": (row.get("phone") or "").strip() or None,
                    "address": (row.get("address") or "").strip() or None,
                    "aliases": [x.strip() for x in (row.get("aliases") or "").split(";") if x.strip()],
                }
            )
    doc = {
        "_comment": "Official list of licensed agencies, loaded by scripts/load_agencies.py. Do not edit by hand.",
        "source": a.source,
        "updated": date.today().isoformat(),
        "agencies": agencies,
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    reg = load(a.out)
    print(f"Saved {len(reg.agencies)} agencies to {a.out}. Restart the API to use them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
