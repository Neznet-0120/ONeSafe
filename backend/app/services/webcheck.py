"""Internet check of a saved check: Google Search (through Gemini), domain age, Telegram page, Safe Browsing.

Rules:
- Only the recruiter's contacts and names from the offer are looked up. Card numbers never leave the server.
- A finding is shown only with the page it came from (Google grounding); unsupported model lines are dropped.
- What is found can raise the risk (complaints, phishing, throwaway site), never lower it: scammers pose as
  real companies, so "the company exists" is not a reason to trust the offer.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import UTC, datetime
from functools import lru_cache
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from app.config import settings
from app.db import get_db, transaction, utcnow
from app.schemas import WebCheck, WebFinding, WebSource
from app.services import texts, web_texts
from app.services.extractor import CARD_RE, extract, mask_cards
from app.services.llm import LLMError, llm

log = logging.getLogger("onesafe.web")

RISK_ORDER = {"unknown": 0, "low": 1, "medium": 2, "high": 3}
UA = {"User-Agent": "Mozilla/5.0 (compatible; ONeSafe/1.0; +https://onesafe.oneads.me)"}
NEW_DOMAIN_DAYS = 31
YOUNG_DOMAIN_DAYS = 365
MAX_TEXT = 3000
MAX_DOMAINS = 3
MAX_USERNAMES = 3

DOMAIN_RE = re.compile(
    r"(?<![@\w.-])(?:https?://)?(?:www\.)?((?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,12})(?![\w-])", re.I
)
TG_RE = re.compile(r"(?:(?<![\w@.])@|(?:https?://)?(?:t|telegram)\.me/)([A-Za-z][A-Za-z0-9_]{3,31})\b")
NOT_TLD = {"jpg", "jpeg", "png", "gif", "pdf", "doc", "docx", "txt", "mp4", "mp3", "ogg", "zip", "html", "php"}
# Platforms: their age says nothing about the offer (the account on them is checked separately).
PLATFORMS = {
    "t.me", "telegram.me", "telegram.org", "wa.me", "whatsapp.com", "instagram.com", "facebook.com", "fb.com",
    "vk.com", "ok.ru", "youtube.com", "youtu.be", "tiktok.com", "google.com", "gmail.com", "mail.ru", "yandex.ru",
    "bk.ru", "inbox.ru", "list.ru", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com", "somon.tj", "avito.ru",
    "hh.ru", "olx.uz", "olx.kz", "imo.im", "viber.com",
}  # fmt: skip
TG_SKIP = {"joinchat", "addstickers", "share", "proxy", "socks", "iv", "s", "c", "boost"}


@lru_cache(maxsize=1)
def _prompt() -> str:
    return (settings.PROMPTS_DIR / "web_search.txt").read_text(encoding="utf-8")


class _Queries(BaseModel):
    queries: list[str] = Field(default_factory=list)


class _Found(BaseModel):
    level: Literal["high", "medium", "info"]
    text: str
    sources: list[int] = Field(default_factory=list)


class _Summary(BaseModel):
    findings: list[_Found] = Field(default_factory=list)


MAX_QUERIES = 3
RESULTS_PER_QUERY = 5

LINE_RE = re.compile(r"^\s*(?:[-*•]\s*)?\[(HIGH|MEDIUM|INFO|NONE)\]\s*(.*)$", re.I)


# ---------------------------------------------------------------- what to look up


def domains_in(text: str) -> list[str]:
    out: list[str] = []
    for m in DOMAIN_RE.finditer(text):
        d = m.group(1).lower().rstrip(".")
        tld = d.rsplit(".", 1)[-1]
        base = ".".join(d.split(".")[-2:])
        if tld in NOT_TLD or d in PLATFORMS or base in PLATFORMS or d in out:
            continue
        out.append(d)
    return out[:MAX_DOMAINS]


def usernames_in(text: str) -> list[str]:
    out: list[str] = []
    for m in TG_RE.finditer(text):
        name = m.group(1)
        if name.lower() in TG_SKIP or name.lower() in (u.lower() for u in out):
            continue
        out.append(name)
    return out[:MAX_USERNAMES]


# ---------------------------------------------------------------- free checks


def _parse_date(s: str) -> datetime | None:
    s = s.strip()
    for fmt, n in (("%Y-%m-%d", 10), ("%d.%m.%Y", 10), ("%Y.%m.%d", 10), ("%d-%b-%Y", 11)):
        try:
            return datetime.strptime(s[:n], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


async def _whois(server: str, query: str) -> str:
    reader, writer = await asyncio.wait_for(asyncio.open_connection(server, 43), 6)
    try:
        writer.write(f"{query}\r\n".encode())
        await writer.drain()
        data = await asyncio.wait_for(reader.read(65536), 6)
    finally:
        writer.close()
    return data.decode("utf-8", "replace")


_whois_servers: dict[str, str | None] = {
    "ru": "whois.tcinet.ru",
    "su": "whois.tcinet.ru",
    "xn--p1ai": "whois.tcinet.ru",
}


async def domain_created(domain: str, http: httpx.AsyncClient) -> datetime | None:
    """Registration date: RDAP first (most gTLDs), then port-43 WHOIS (.ru and others)."""
    try:
        r = await http.get(f"https://rdap.org/domain/{domain}", follow_redirects=True, timeout=8)
        if r.status_code == 200:
            for e in r.json().get("events", []):
                if e.get("eventAction") == "registration" and (d := _parse_date(e.get("eventDate", ""))):
                    return d
    except (httpx.HTTPError, ValueError):
        pass
    tld = domain.rsplit(".", 1)[-1]
    try:
        if tld not in _whois_servers:
            iana = await _whois("whois.iana.org", tld)
            m = re.search(r"^whois:\s*(\S+)", iana, re.M)
            _whois_servers[tld] = m.group(1) if m else None
        server = _whois_servers[tld]
        if not server:
            return None
        raw = await _whois(server, ".".join(domain.split(".")[-2:]))
    except (OSError, TimeoutError):
        return None
    m = re.search(
        r"^\s*(?:created|creation date|registered on|registration date|registered)\s*:\s*(.+)$", raw, re.I | re.M
    )
    return _parse_date(m.group(1)) if m else None


async def check_domain(domain: str, lang: str, http: httpx.AsyncClient) -> WebFinding | None:
    created = await domain_created(domain, http)
    if not created:
        return None
    days = max(0, (datetime.now(UTC) - created).days)
    if days < NEW_DOMAIN_DAYS:
        return WebFinding(kind="domain", level="medium", text=web_texts.t("domain_new", lang, domain=domain, days=days))
    if days < YOUNG_DOMAIN_DAYS:
        date = created.strftime("%d.%m.%Y")
        return WebFinding(kind="domain", level="info", text=web_texts.t("domain_young", lang, domain=domain, date=date))
    return WebFinding(
        kind="domain", level="info", text=web_texts.t("domain_old", lang, domain=domain, year=created.year)
    )


def _meta(html: str, prop: str) -> str:
    m = re.search(rf'<meta property="{prop}" content="([^"]*)"', html)
    return _unescape(m.group(1)) if m else ""


def _unescape(s: str) -> str:
    import html

    return html.unescape(s).strip()


async def check_telegram(name: str, lang: str, http: httpx.AsyncClient) -> WebFinding | None:
    """Public t.me page: does the account exist; channel/group (with size), bot or a person."""
    try:
        r = await http.get(f"https://t.me/{name}", headers=UA, timeout=8)
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    page = r.text
    title = _meta(page, "og:title")
    url = f"https://t.me/{name}"
    src = [WebSource(title="t.me", url=url)]
    if title.startswith("Telegram: Contact @") and "tgme_page_title" not in page:
        return WebFinding(kind="telegram", level="medium", text=web_texts.t("tg_missing", lang, name=name), sources=src)
    title = title[:80]
    extra_m = re.search(r'tgme_page_extra">\s*([^<]*)', page)
    extra = _unescape(extra_m.group(1)) if extra_m else ""
    if "Start Bot" in page:
        return WebFinding(
            kind="telegram", level="info", text=web_texts.t("tg_bot", lang, name=name, title=title), sources=src
        )
    m = re.search(r"([\d\s  ]+)\s+(subscribers|members)", extra)
    if m:
        n = re.sub(r"\D", "", m.group(1))
        count = web_texts.COUNT[m.group(2)][lang if lang in ("ru", "tg", "en") else "ru"].format(
            n=f"{int(n):,}".replace(",", " ")
        )
        return WebFinding(
            kind="telegram",
            level="info",
            text=web_texts.t("tg_channel", lang, name=name, title=title, count=count),
            sources=src,
        )
    return WebFinding(
        kind="telegram", level="info", text=web_texts.t("tg_user", lang, name=name, title=title), sources=src
    )


async def check_safe_browsing(domains: list[str], lang: str, http: httpx.AsyncClient) -> list[WebFinding]:
    if not settings.SAFE_BROWSING_KEY or not domains:
        return []
    body = {
        "client": {"clientId": "onesafe", "clientVersion": "1.0"},
        "threatInfo": {
            "threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"],
            "platformTypes": ["ANY_PLATFORM"],
            "threatEntryTypes": ["URL"],
            "threatEntries": [{"url": f"http://{d}/"} for d in domains] + [{"url": f"https://{d}/"} for d in domains],
        },
    }
    try:
        r = await http.post(
            "https://safebrowsing.googleapis.com/v4/threatMatches:find",
            params={"key": settings.SAFE_BROWSING_KEY},
            json=body,
            timeout=8,
        )
        matches = r.json().get("matches", []) if r.status_code == 200 else []
    except (httpx.HTTPError, ValueError):
        return []
    bad = {re.sub(r"^https?://|/$", "", m["threat"]["url"]) for m in matches}
    return [
        WebFinding(kind="safe_browsing", level="high", text=web_texts.t("safe_browsing", lang, domain=d))
        for d in sorted(bad)
    ]


# ---------------------------------------------------------------- Google search through Gemini


async def _real_url(uri: str, http: httpx.AsyncClient) -> str:
    """Grounding links are Google redirects; show the page they point to."""
    try:
        r = await http.head(uri, follow_redirects=False, timeout=4)
        loc = r.headers.get("location")
        return loc if loc and loc.startswith("http") else uri
    except httpx.HTTPError:
        return uri


async def web_search(text: str, lang: str, http: httpx.AsyncClient) -> tuple[list[WebFinding], list[str], str | None]:
    """(findings with sources, queries, search entry point html). Raises LLMError when search is unavailable."""
    prompt = _prompt().replace("{lang_name}", texts.LANG_NAMES[lang]).replace("{text}", text[:MAX_TEXT])
    resp = await llm.search(prompt, timeout=settings.WEB_CHECK_TIMEOUT_S - 5)
    cand = (resp.candidates or [None])[0]
    gm = getattr(cand, "grounding_metadata", None)
    chunks = list(getattr(gm, "grounding_chunks", None) or [])
    supports = list(getattr(gm, "grounding_supports", None) or [])
    queries = [q for q in (getattr(gm, "web_search_queries", None) or []) if q][:8]
    sep = getattr(gm, "search_entry_point", None)
    entry_html = getattr(sep, "rendered_content", None) if sep else None

    findings: list[tuple[str, str, set[int]]] = []
    for line in (resp.text or "").splitlines():
        m = LINE_RE.match(line)
        if not m or m.group(1).upper() == "NONE" or not m.group(2).strip():
            continue
        findings.append((m.group(1).lower(), m.group(2).strip(), set()))
    for sup in supports:
        seg = (getattr(sup.segment, "text", None) or "").strip()
        if len(seg) < 8:
            continue
        for _, body, idx in findings:
            if seg in body or body in seg:
                idx.update(sup.grounding_chunk_indices or [])

    used = sorted({i for _, _, idx in findings for i in idx if i < len(chunks)})
    urls = await asyncio.gather(*(_real_url(chunks[i].web.uri, http) for i in used))
    by_index = {
        i: WebSource(title=(chunks[i].web.title or "")[:80] or "web", url=u) for i, u in zip(used, urls, strict=True)
    }
    out: list[WebFinding] = []
    for level, body, idx in findings:
        sources = [by_index[i] for i in sorted(idx) if i in by_index][:3]
        if not sources:  # not backed by a found page → not shown (the model must not have the last word)
            continue
        out.append(WebFinding(kind="web", level=level, text=mask_cards(body)[:400], sources=sources))
    return out[:5], queries, entry_html


# ---------------------------------------------------------------- Tavily search + Gemini reading the results


@lru_cache(maxsize=4)
def _load(name: str) -> str:
    return (settings.PROMPTS_DIR / name).read_text(encoding="utf-8")


def fallback_queries(text: str) -> list[str]:
    """Without the model: the phone numbers, sites and @names as they are."""
    phones = [f'"{i.value}"' for i in extract(text) if i.kind == "phone"]
    return (phones + domains_in(text) + [f"@{n}" for n in usernames_in(text)])[:MAX_QUERIES]


async def tavily(query: str, http: httpx.AsyncClient) -> list[dict]:
    r = await http.post(
        "https://api.tavily.com/search",
        headers={"Authorization": f"Bearer {settings.TAVILY_API_KEY}"},
        json={"query": query, "search_depth": "basic", "max_results": RESULTS_PER_QUERY, "include_answer": False},
        timeout=15,
    )
    if r.status_code >= 400:
        raise LLMError(f"tavily {r.status_code}")
    return [x for x in r.json().get("results", []) if x.get("url", "").startswith("http")]


async def search_tavily(text: str, lang: str, http: httpx.AsyncClient) -> tuple[list[WebFinding], list[str], None]:
    try:
        q = await llm.generate_json([_load("web_queries.txt").replace("{text}", text[:MAX_TEXT])], _Queries, timeout=15)
        queries = [x.strip()[:200] for x in q.queries if x and x.strip() and not CARD_RE.search(x)][:MAX_QUERIES]
    except LLMError:
        queries = fallback_queries(text)
    if not queries:
        return [], [], None
    batches = await asyncio.gather(*(tavily(x, http) for x in queries), return_exceptions=True)
    if all(isinstance(b, Exception) for b in batches):
        raise LLMError("search failed")
    results: list[dict] = []
    for b in batches:
        for x in b if isinstance(b, list) else []:
            if x["url"] not in {r["url"] for r in results}:
                results.append(x)
    if not results:
        return [], queries, None
    listing = "\n\n".join(
        f"[{n}] {r.get('title', '')[:150]}\n{r['url']}\n{(r.get('content') or '')[:600]}"
        for n, r in enumerate(results, 1)
    )
    prompt = (
        _load("web_summary.txt")
        .replace("{lang_name}", texts.LANG_NAMES[lang])
        .replace("{text}", text[:MAX_TEXT])
        .replace("{results}", listing)
    )
    summary = await llm.generate_json([prompt], _Summary, timeout=25)
    out: list[WebFinding] = []
    for f in summary.findings[:5]:
        idx = [i for i in dict.fromkeys(f.sources) if 1 <= i <= len(results)][:3]
        body = (mask_cards(f.text.strip()) or "")[:400]
        if not idx or not body:  # no page behind it → not shown
            continue
        sources = [WebSource(title=_site(results[i - 1]["url"]), url=results[i - 1]["url"]) for i in idx]
        out.append(WebFinding(kind="web", level=f.level, text=body, sources=sources))
    return out, queries, None


def _site(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/:]+)", url)
    return m.group(1) if m else "web"


# ---------------------------------------------------------------- the check


def _raise(risk: str, findings: list[WebFinding]) -> str:
    levels = {f.level for f in findings}
    if "high" in levels:
        return "high"
    if "medium" in levels and RISK_ORDER[risk] < RISK_ORDER["medium"]:
        return "medium"
    return risk


async def build(check_id: int, lang: str, text: str, risk: str, topic: str) -> WebCheck:
    text = mask_cards(text or "") or ""
    domains, names = domains_in(text), usernames_in(text)
    phones = [i.display for i in extract(text) if i.kind == "phone"]
    searched = domains + [f"@{n}" for n in names] + phones

    def result(status, findings, queries=(), entry=None) -> WebCheck:
        new_risk = _raise(risk, findings)
        if any(f.level in ("high", "medium") for f in findings):
            summary = web_texts.t("summary_found", lang)
        else:
            summary = web_texts.t(
                {"done": "summary_clean", "partial": "summary_partial"}.get(status, "summary_nothing"), lang
            )
        order = {"high": 0, "medium": 1, "info": 2}
        return WebCheck(
            check_id=check_id,
            created_at=utcnow(),
            status=status,
            risk_level=new_risk,
            raised=RISK_ORDER[new_risk] > RISK_ORDER[risk],
            summary=summary,
            findings=sorted(findings, key=lambda f: order[f.level]),
            searched=searched,
            search_queries=list(queries),
            search_entry_point_html=entry,
        )

    if topic == "not_job" or (not searched and len(text.strip()) < 60):
        return result("nothing_to_check", [])

    searcher = search_tavily if settings.TAVILY_API_KEY else web_search
    async with httpx.AsyncClient(headers=UA) as http:
        free = asyncio.gather(
            *(check_domain(d, lang, http) for d in domains),
            *(check_telegram(n, lang, http) for n in names),
            check_safe_browsing(domains, lang, http),
            return_exceptions=True,
        )
        search = (
            asyncio.ensure_future(asyncio.wait_for(searcher(text, lang, http), settings.WEB_CHECK_TIMEOUT_S))
            if llm.available
            else None
        )
        free_res = await free
        status, queries, entry, found = "partial", [], None, []
        if search is not None:
            try:
                found, queries, entry = await search
                status = "done"
            except (LLMError, TimeoutError) as exc:
                log.info("web search unavailable: %s", exc)
            except Exception:
                log.exception("web search failed")
    findings: list[WebFinding] = []
    for r in free_res:
        if isinstance(r, WebFinding):
            findings.append(r)
        elif isinstance(r, list):
            findings.extend(r)
        elif isinstance(r, Exception):
            log.info("free web check failed: %s", type(r).__name__)
    log.info("web check: %d domains, %d names, %d phones, %d findings, %s", len(domains), len(names), len(phones),
             len(findings) + len(found), status)  # fmt: skip
    return result(status, findings + found, queries, entry)


_locks: dict[tuple[int, str], asyncio.Lock] = {}


async def get_or_run(check_id: int, lang: str) -> WebCheck | None:
    """Cached per check and language. None if the check does not exist."""
    db = get_db()
    row = await (
        await db.execute("SELECT result_json FROM web_checks WHERE check_id = ? AND lang = ?", (check_id, lang))
    ).fetchone()
    if row:
        return WebCheck.model_validate_json(row[0])
    lock = _locks.setdefault((check_id, lang), asyncio.Lock())
    async with lock:
        row = await (
            await db.execute("SELECT result_json FROM web_checks WHERE check_id = ? AND lang = ?", (check_id, lang))
        ).fetchone()
        if row:
            return WebCheck.model_validate_json(row[0])
        chk = await (
            await db.execute("SELECT input_text, extracted_text, result_json FROM checks WHERE id = ?", (check_id,))
        ).fetchone()
        if not chk:
            return None
        res = json.loads(chk[2] or "{}")
        text = "\n".join(p for p in (chk[0], chk[1]) if p)
        out = await build(check_id, lang, text, res.get("risk_level") or "unknown", res.get("topic") or "job")
        if out.status != "partial":  # a partial result is retried next time (search may be back)
            async with transaction() as tx:
                await tx.execute(
                    "INSERT OR REPLACE INTO web_checks (check_id, lang, created_at, result_json) VALUES (?,?,?,?)",
                    (check_id, lang, out.created_at, out.model_dump_json()),
                )
    _locks.pop((check_id, lang), None)
    return out
