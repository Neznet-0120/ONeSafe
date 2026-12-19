"""IOM panel: login, 14-day statistics, CSV export."""

from __future__ import annotations

import csv
import io
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.config import settings
from app.db import get_db, transaction, utcnow
from app.deps import rate_limit, require_admin
from app.errors import ApiError
from app.schemas import (
    AdminLogin,
    AdminStats,
    AdminToken,
    CountryCount,
    DailyPoint,
    IdentifierMatch,
    RecentReport,
    SchemeCount,
    StatsTotals,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])
DAYS = 14


@router.post(
    "/login",
    response_model=AdminToken,
    dependencies=[Depends(rate_limit("admin_login", 10))],
    summary="Exchange the admin password for a Bearer token",
)
async def login(body: AdminLogin):
    if not secrets.compare_digest(body.password.encode(), settings.ADMIN_PASSWORD.encode()):
        raise ApiError(401, "unauthorized", message_key="wrong_password")
    token = secrets.token_urlsafe(32)
    cutoff = (datetime.now(UTC) - timedelta(hours=settings.ADMIN_TOKEN_TTL_H)).strftime("%Y-%m-%dT%H:%M:%SZ")
    async with transaction() as db:
        await db.execute("DELETE FROM admin_tokens WHERE created_at < ?", (cutoff,))
        await db.execute("INSERT INTO admin_tokens (token, created_at) VALUES (?, ?)", (token, utcnow()))
    return AdminToken(token=token, expires_in=settings.ADMIN_TOKEN_TTL_H * 3600)


def _local(col: str) -> str:
    """SQLite expression: local (Dushanbe) date of a UTC ISO column."""
    return f"date({col}, '{settings.TZ_OFFSET_HOURS:+d} hours')"


@router.get(
    "/stats",
    response_model=AdminStats,
    dependencies=[Depends(require_admin)],
    summary="Aggregates for the last 14 days",
)
async def stats():
    db = get_db()
    now_local = datetime.now(UTC) + timedelta(hours=settings.TZ_OFFSET_HOURS)
    days = [(now_local - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(DAYS - 1, -1, -1)]
    start, week_start = days[0], days[-7]

    async def one(sql: str, *args):
        return await (await db.execute(sql, args)).fetchone()

    async def many(sql: str, *args):
        return await (await db.execute(sql, args)).fetchall()

    t = await one(
        f"""SELECT COUNT(*) AS n, SUM(risk_level = 'high') AS high FROM checks
                      WHERE {_local("created_at")} >= ?""",
        start,
    )
    r7 = await one(f"SELECT COUNT(*) AS n FROM reports WHERE {_local('created_at')} >= ?", week_start)
    rall = await one("SELECT COUNT(*) AS n FROM reports")
    checks_n = t["n"] or 0
    totals = StatsTotals(
        checks=checks_n,
        high_risk_share=round((t["high"] or 0) / checks_n, 3) if checks_n else 0.0,
        reports_week=r7["n"] or 0,
        reports_total=rall["n"] or 0,
    )

    c_by_day = {
        r["d"]: r["n"]
        for r in await many(
            f"SELECT {_local('created_at')} AS d, COUNT(*) AS n FROM checks "
            f"WHERE {_local('created_at')} >= ? GROUP BY d",
            start,
        )
    }
    r_by_day = {
        r["d"]: r["n"]
        for r in await many(
            f"SELECT {_local('created_at')} AS d, COUNT(*) AS n FROM reports "
            f"WHERE {_local('created_at')} >= ? GROUP BY d",
            start,
        )
    }
    daily = [DailyPoint(date=d, checks=c_by_day.get(d, 0), reports=r_by_day.get(d, 0)) for d in days]

    by_country = [
        CountryCount(country=r["country"], count=r["n"])
        for r in await many(
            f"""SELECT country, COUNT(*) AS n FROM reports WHERE {_local("created_at")} >= ?
            GROUP BY country ORDER BY n DESC""",
            start,
        )
    ]
    by_scheme = [
        SchemeCount(scheme_type=r["scheme_type"], count=r["n"])
        for r in await many(
            f"""SELECT scheme_type, COUNT(*) AS n FROM reports WHERE {_local("created_at")} >= ?
            GROUP BY scheme_type ORDER BY n DESC""",
            start,
        )
    ]
    top = [
        IdentifierMatch(kind=r["kind"], display=r["display"], reports_count=r["n"], last_reported_at=r["last"])
        for r in await many(
            """SELECT i.kind, MAX(i.display) AS display,
                      COUNT(DISTINCT COALESCE(r.reporter_hash, 'r' || r.id)) AS n, MAX(r.created_at) AS last
                  FROM identifiers i JOIN reports r ON r.id = i.report_id
                  GROUP BY i.value_hash, i.kind ORDER BY n DESC, last DESC LIMIT 10"""
        )
    ]
    recent = [
        RecentReport(
            report_id=r["id"],
            created_at=r["created_at"],
            scheme_type=r["scheme_type"],
            country=r["country"],
            channel=r["channel"],
            ad_text_preview=(r["ad_text"][:80] + ("…" if len(r["ad_text"]) > 80 else "")) if r["ad_text"] else None,
        )
        for r in await many("SELECT * FROM reports ORDER BY created_at DESC, id DESC LIMIT 10")
    ]
    return AdminStats(
        totals=totals,
        daily=daily,
        by_country=by_country,
        by_scheme=by_scheme,
        top_identifiers=top,
        recent_reports=recent,
    )


@router.get(
    "/export.csv",
    dependencies=[Depends(require_admin)],
    summary="All reports as CSV (UTF-8 with BOM). Auth: Bearer header or ?token=",
    response_class=StreamingResponse,
)
async def export_csv():
    rows = await (
        await get_db().execute(
            """SELECT r.id, r.created_at, r.scheme_type, r.country, r.channel, r.check_id, r.ad_text,
                  GROUP_CONCAT(i.kind || ': ' || i.display, '; ') AS identifiers
           FROM reports r LEFT JOIN identifiers i ON i.report_id = r.id
           GROUP BY r.id ORDER BY r.created_at DESC"""
        )
    ).fetchall()

    def generate():
        buf = io.StringIO()
        w = csv.writer(buf)
        yield "\ufeff"
        w.writerow(
            ["report_id", "created_at", "scheme_type", "country", "channel", "identifiers", "check_id", "ad_text"]
        )
        for r in rows:
            w.writerow(
                [
                    r["id"],
                    r["created_at"],
                    r["scheme_type"],
                    r["country"] or "",
                    r["channel"],
                    r["identifiers"] or "",
                    r["check_id"] or "",
                    (r["ad_text"] or "").replace("\r", " "),
                ]
            )
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)

    filename = f"onesafe_reports_{datetime.now(UTC):%Y%m%d}.csv"
    return StreamingResponse(
        generate(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
