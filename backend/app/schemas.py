"""Pydantic models for every request and response (API contract, see API_CONTRACT.md).

Every endpoint declares response_model with one of these, so FastAPI validates
outgoing data and /docs shows the exact contract.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Lang = Literal["tg", "ru", "en"]
RiskLevel = Literal["low", "medium", "high", "unknown"]
FlagCode = Literal[
    "prepayment",
    "no_company",
    "no_contract",
    "high_salary",
    "urgency",
    "passport_request",
    "messenger_only",
    "refund_promise",
    "no_license",
    "bypass_official_channel",
    "paid_info",
    "other",
]
SchemeType = Literal["prepayment", "fake_visa", "fake_agency", "no_contract", "other"]
# not_job: rent, sale, news, chat… — nothing to judge as a job offer (risk_level stays "unknown").
Topic = Literal["job", "not_job"]
Channel = Literal["telegram", "whatsapp", "imo", "sms", "email", "other"]
IdentifierKind = Literal["phone", "card", "username", "url"]

FLAG_CODES: tuple[str, ...] = FlagCode.__args__  # type: ignore[attr-defined]
SCHEME_TYPES: tuple[str, ...] = SchemeType.__args__  # type: ignore[attr-defined]
CHANNELS: tuple[str, ...] = Channel.__args__  # type: ignore[attr-defined]


# ---------------------------------------------------------------- LLM output (5.2)


class RedFlag(BaseModel):
    code: FlagCode
    title: str
    explanation: str
    quote: str | None = None
    legal_ref: str | None = None


class Analysis(BaseModel):
    """What the model must return (structured output). Not exposed directly."""

    risk_level: RiskLevel
    summary: str
    red_flags: list[RedFlag]
    questions: list[str]
    suggested_reply: str
    scheme_type: SchemeType | None = None
    country: str | None = None
    extracted_text: str | None = None
    topic: Topic = "job"


# ---------------------------------------------------------------- 4.1 check


class SimilarReport(BaseModel):
    report_id: int
    similarity: float = Field(description="0..1, cosine similarity")
    scheme_type: SchemeType | None = None
    country: str | None = None
    ad_text_preview: str | None = None
    created_at: str


class IdentifierMatch(BaseModel):
    kind: IdentifierKind
    display: str = Field(examples=["+992 ••• 45 67"])
    reports_count: int
    last_reported_at: str | None = None


class Matches(BaseModel):
    similar_reports: list[SimilarReport] = []
    identifiers: list[IdentifierMatch] = []


class ExtractedIdentifier(BaseModel):
    kind: IdentifierKind
    display: str
    value: str | None = Field(
        default=None,
        description="Normalized value for prefilling the report form (phone/username/url). "
        "Always null for cards: card numbers are never returned or stored.",
    )


class LegalSource(BaseModel):
    ref: str = Field(examples=["Закон РТ «О миграции», ст. 17"])
    doc_title: str
    article: str | None = None
    country: str | None = None
    snippet: str


class ReportPrefill(BaseModel):
    """Everything the 'Report fraud' form can be prefilled with from this check."""

    check_id: int
    scheme_type: SchemeType | None = None
    country: str | None = None
    phone: str | None = None
    username_or_url: str | None = None
    card_display: str | None = None
    ad_text: str | None = None


class CheckResult(BaseModel):
    check_id: int
    created_at: str
    lang: Lang
    risk_level: RiskLevel
    summary: str
    red_flags: list[RedFlag]
    matches: Matches
    questions: list[str]
    suggested_reply: str
    scheme_type: SchemeType | None = None
    country: str | None = None
    extracted_text: str | None = None
    identifiers: list[ExtractedIdentifier] = []
    legal_sources: list[LegalSource] = []
    report_prefill: ReportPrefill
    fallback: bool
    topic: Topic = "job"


# ---------------------------------------------------------------- 4.4 reports


class ReportCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    scheme_type: SchemeType
    channel: Channel
    country: str | None = Field(default=None, max_length=8, description="ISO code: RU, KR, AE…")
    phone: str | None = Field(default=None, max_length=40)
    card: str | None = Field(default=None, max_length=40)
    username_or_url: str | None = Field(default=None, max_length=300)
    ad_text: str | None = Field(default=None, max_length=5000)
    check_id: int | None = None
    lang: Lang | None = None


class ReportCreated(BaseModel):
    report_id: int
    message: str = Field(examples=["Спасибо! Жалоба сохранена анонимно."])
    # extensions (not in the base contract):
    created_at: str
    identifiers: list[IdentifierMatch]


# ---------------------------------------------------------------- 4.5 identifier


SignalLevel = Literal["high", "medium", "info"]
PaySignalCode = Literal[
    "reported",
    "reported_weak",
    "linked_scam",
    "linked",
    "many_lookups",
    "card_invalid",
    "card_national",
    "card_international",
    "card_foreign",
    "personal_payment",
    "cash_payment",
    "no_contract",
    "job_fee",
    "visa_fee",
    "no_license",
    "agency_licensed",
    "agency_expired",
    "agency_not_found",
    "agency_registry_unavailable",
    "official_channel",
]


class PaySignal(BaseModel):
    code: PaySignalCode
    level: SignalLevel = Field(description="high / medium raise the verdict; info only explains")
    title: str
    explanation: str
    legal_ref: str | None = None


class LinkedIdentifier(BaseModel):
    kind: IdentifierKind
    display: str
    reports_count: int


class CardInfo(BaseModel):
    valid: bool = Field(description="Luhn checksum passes")
    system: str | None = Field(default=None, examples=["mir"])
    system_name: str | None = Field(default=None, examples=["Мир"])
    country: str | None = Field(default=None, description="ISO code for national card systems, else null")


class IdentifierInfo(BaseModel):
    kind: IdentifierKind
    display: str
    reports_count: int
    last_report_at: str | None = None
    schemes: list[SchemeType]
    # extensions:
    risk_level: RiskLevel
    advice: str
    linked: list[LinkedIdentifier] = Field(
        default=[], description="Other reported details that appeared in the same complaints (top 3)"
    )
    lookups_recent: int = Field(default=0, description="Distinct OTHER people who checked it in the last days")
    card: CardInfo | None = None
    signals: list[PaySignal] = []


PayTo = Literal["personal_card", "company_account", "cash", "unknown"]
Purpose = Literal["job_place", "visa", "ticket", "medical", "documents", "other", "unknown"]
YesNo = Literal["yes", "no", "unknown"]


class PayCheckIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    value: str | None = Field(default=None, max_length=300, description="Card / phone / @username / link (optional)")
    pay_to: PayTo = "unknown"
    purpose: Purpose = "unknown"
    contract: YesNo = Field(default="unknown", description="Signed written contract")
    license: YesNo = Field(default="unknown", description="Saw the agency's licence")
    country: str | None = Field(default=None, max_length=8, description="Destination, ISO code")
    agency: str | None = Field(default=None, max_length=200, description="Agency name or licence number")
    lang: Lang | None = None


class AgencyMatch(BaseModel):
    name: str
    license_no: str | None = None
    valid_until: str | None = None
    phone: str | None = None
    address: str | None = None
    expired: bool = False


class AgencyCheck(BaseModel):
    query: str
    status: Literal["licensed", "expired", "not_found", "registry_unavailable"]
    matches: list[AgencyMatch] = []
    source: str | None = None
    updated: str | None = None


class PayCheckResult(BaseModel):
    risk_level: RiskLevel
    summary: str
    signals: list[PaySignal] = Field(description="Most serious first")
    steps: list[str]
    identifier: IdentifierInfo | None = None
    agency: AgencyCheck | None = None


# ---------------------------------------------------------------- 4.6–4.8 simulator


class SimScenario(BaseModel):
    id: str
    country: str
    difficulty: Literal["easy", "medium", "hard"]
    emoji: str
    title: str
    description: str
    recruiter_name: str


class SimStartOut(BaseModel):
    session_id: str
    recruiter_name: str
    message: str = Field(description="Recruiter's first message")
    # extensions:
    scenario_id: str
    suggestions: list[str] = []
    turn: int = 0
    max_turns: int


class SimStart(BaseModel):
    scenario_id: str
    lang: Lang = "tg"


class SimMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class SimFlag(BaseModel):
    code: FlagCode
    title: str


class SimResult(BaseModel):
    score: int = Field(ge=0, le=100)
    noticed: list[SimFlag]
    missed: list[SimFlag]
    lesson: str


class SimTurn(BaseModel):
    session_id: str
    scenario_id: str
    recruiter_name: str
    reply: str | None = Field(description="Recruiter's message; null when the session just finished")
    suggestions: list[str] = Field(default=[], description="Quick-reply options for the user")
    turn: int = Field(description="User messages so far")
    max_turns: int
    finished: bool
    result: SimResult | None = None
    fallback: bool = False


# ---------------------------------------------------------------- 4.9 countries


class CountrySummary(BaseModel):
    code: str
    name: str
    flag: str
    has_agreement: bool
    official_recruitment: bool | None = Field(
        description="true = organized/official recruitment confirmed by the agreement; null = not specified"
    )
    agreements: list[str]
    has_details: bool


class Contact(BaseModel):
    name: str
    phone: str | None = None
    url: str | None = None
    note: str | None = None


class CountryDetail(BaseModel):
    code: str
    name: str
    flag: str
    has_agreement: bool
    official_recruitment: bool | None
    agreements: list[str]
    summary: str | None = None
    rights: list[str] = []
    checklist: list[str] = []
    where_to_go: str
    # extensions:
    official_channel: str | None = None
    warnings: list[str] = []
    contacts: list[Contact] = []
    sources: list[str] = []
    disclaimer: str


# ---------------------------------------------------------------- 4.10 admin


class AdminLogin(BaseModel):
    password: str = Field(min_length=1, max_length=200)


class AdminToken(BaseModel):
    token: str
    expires_in: int = Field(description="Seconds")


class StatsTotals(BaseModel):
    checks: int
    high_risk_share: float = Field(description="0..1, share of checks with risk_level=high")
    reports_week: int
    reports_total: int


class DailyPoint(BaseModel):
    date: str = Field(examples=["2026-12-19"])
    checks: int
    reports: int


class CountryCount(BaseModel):
    country: str | None
    count: int


class SchemeCount(BaseModel):
    scheme_type: str
    count: int


class RecentReport(BaseModel):
    report_id: int
    created_at: str
    scheme_type: str
    country: str | None
    channel: str
    ad_text_preview: str | None


class AdminStats(BaseModel):
    totals: StatsTotals
    daily: list[DailyPoint]
    by_country: list[CountryCount]
    by_scheme: list[SchemeCount]
    top_identifiers: list[IdentifierMatch]
    recent_reports: list[RecentReport]


class Health(BaseModel):
    ok: bool  # database answers and the legal base is loaded
    llm_enabled: bool
    db: bool = True
    legal_chunks: int = 0
    reports_indexed: int = 0
    llm_state: Literal["ok", "cooling_down", "disabled"] = "disabled"
    llm_models: list[str] = []
    last_llm_ok_at: str | None = None


# ---------------------------------------------------------------- chat (Telegram bot conversation)


class ChatTurn(BaseModel):
    role: Literal["user", "bot"]
    text: str = Field("", max_length=4000)
    # A bot turn that showed a check result: the server puts that verdict into the context by itself.
    check_id: int | None = None

    @model_validator(mode="after")
    def _not_empty(self):
        if not self.text.strip() and self.check_id is None:
            raise ValueError("text or check_id is required")
        return self


class ChatIn(BaseModel):
    messages: list[ChatTurn] = Field(min_length=1, max_length=12)  # oldest first, last one is the user's
    lang: Lang = "tg"
    # true (the app): when the message is a job offer or a number, run the check here and return it.
    run_check: bool = False


class ChatOut(BaseModel):
    intent: Literal["chat", "check", "number"]
    reply: str
    reply_lang: Lang
    ad_text: str | None = None  # intent=check: the job offer to analyse
    value: str | None = None  # intent=number: the phone / card / @name / link to look up
    check: CheckResult | None = None  # run_check and intent=check
    number: IdentifierInfo | None = None  # run_check and intent=number
    fallback: bool = False


# ---------------------------------------------------------------- internet check


class WebSource(BaseModel):
    title: str  # usually the site's domain
    url: str
    platform: str = (
        "web"  # instagram / facebook / vk / ok / telegram / tiktok / youtube / reviews / registry / jobs / maps / web
    )
    platform_name: str = ""  # localized, e.g. "Instagram", "отзывы о работодателях"


class WebPlatform(BaseModel):
    platform: str
    name: str  # localized
    found: int  # how many found pages about this offer (0 = searched, nothing relevant)


class WebFinding(BaseModel):
    kind: Literal["web", "domain", "telegram", "safe_browsing"]
    level: Literal["high", "medium", "info"]
    text: str
    sources: list[WebSource] = []


class WebCheck(BaseModel):
    check_id: int
    created_at: str
    # done: searched; partial: Google search was unavailable, only the free checks ran;
    # nothing_to_check: no contacts, company or site in the text (or not a job offer).
    status: Literal["done", "partial", "nothing_to_check"]
    risk_level: RiskLevel  # the check's risk, raised by what was found (never lowered)
    raised: bool  # risk_level is higher than the check's own
    summary: str
    findings: list[WebFinding]
    searched: list[str] = []  # what was looked up: sites, @names, phones (cards never)
    search_queries: list[str] = []  # Google queries; show them as links (Google Search grounding terms)
    search_entry_point_html: str | None = None  # Google's search-suggestions chip, to render as is in the app
    platforms: list[WebPlatform] = []  # where we looked and what was found there
    conclusion: str | None = None  # the model's conclusion from the found pages
    advice: str | None = None  # what to do next
    suggested_reply: str | None = None  # what to write to the recruiter, taking the findings into account
