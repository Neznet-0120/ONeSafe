"""Consistent copy of the database, safe while the server is running (SQLite online backup).

Usage (from backend/):  python scripts/backup_db.py [--keep 10]
Writes backups/onesafe-YYYYmmdd-HHMMSS.db and keeps the newest --keep copies.
Restore: stop the server, copy a backup over DB_PATH (e.g. onesafe.db), start the server.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app.config import settings


def backup(src: Path, dest_dir: Path, keep: int) -> Path:
    if not src.exists():
        raise SystemExit(f"No database at {src}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{src.stem}-{time.strftime('%Y%m%d-%H%M%S')}.db"
    with sqlite3.connect(src) as source, sqlite3.connect(dest) as target:
        source.backup(target)  # consistent snapshot even with concurrent writers (WAL)
    with sqlite3.connect(dest) as check:
        if check.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SystemExit(f"Backup {dest} failed the integrity check")
    for old in sorted(dest_dir.glob(f"{src.stem}-*.db"))[:-keep]:
        old.unlink()
    return dest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", type=int, default=10, help="how many newest backups to keep")
    ap.add_argument("--dir", type=Path, default=BACKEND / "backups")
    a = ap.parse_args()
    dest = backup(settings.DB_PATH, a.dir, max(1, a.keep))
    print(f"Backup OK: {dest} ({dest.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
