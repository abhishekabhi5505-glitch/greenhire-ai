"""External providers: honest configuration status, admin switches, usage against quotas, and live checks.

Secrets only ever come from environment variables. Nothing here stores or returns them. "Configured" means the
variables are set, not that the key works; a check makes one cheap, real call where the provider offers one.

Usage is counted from GreenHire's own records, so it only covers calls this app made:
* job and search providers: the HTTP requests each discovery run logged,
* Anthropic: the tokens agent runs recorded,
* email: the emails GreenHire tried to send.
"""
import smtplib
from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.catalog import SOURCES
from app.models import AgentRun, ApiIntegration, JobSource, Notification
from app.models.enums import NotificationChannel

SERPAPI_ACCOUNT_URL = "https://serpapi.com/account.json"
PERIODS = ("day", "month")
# Models the admin may pick. Each is checked against the Anthropic API before it is saved.
AI_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5")


@dataclass(frozen=True)
class Provider:
    key: str
    name: str
    category: str  # ai | search | jobs | email | auth
    env_vars: tuple[str, ...]
    used_for: str
    unit: str | None  # requests | tokens | emails | None (not metered)
    live_check: bool = False
    optional: bool = False


PROVIDERS: tuple[Provider, ...] = (
    Provider("anthropic", "Anthropic Claude", "ai", ("ANTHROPIC_API_KEY",),
             "CV parsing, AI drafts and the career assistant", "tokens", live_check=True),
    Provider("voyage", "Voyage AI embeddings", "ai", ("VOYAGE_API_KEY",),
             "Semantic matching, only when EMBEDDING_PROVIDER=voyage", None, optional=True),
    Provider("serpapi", "SerpAPI", "search", ("SERPAPI_API_KEY",),
             "Google Jobs listings, including those LinkedIn and Naukri syndicate to Google", "requests",
             live_check=True),
    Provider("tavily", "Tavily", "search", ("TAVILY_API_KEY",),
             "Searching climate job boards and career pages", "requests"),
    Provider("adzuna", "Adzuna", "jobs", ("ADZUNA_APP_ID", "ADZUNA_APP_KEY"), "Adzuna and Adzuna India listings",
             "requests"),
    Provider("reliefweb", "ReliefWeb", "jobs", ("RELIEFWEB_APPNAME",), "ReliefWeb climate and development jobs",
             "requests"),
    Provider("himalayas", "Himalayas", "jobs", ("HIMALAYAS_API_KEY",),
             "Himalayas remote jobs (works without a key, at a lower rate limit)", "requests", optional=True),
    Provider("email", "Email (Resend or SMTP)", "email", ("SMTP_FROM", "RESEND_API_KEY or SMTP_HOST"),
             "Alert emails to the account holder", "emails", live_check=True),
    Provider("supabase", "Supabase Auth", "auth", ("SUPABASE_URL", "SUPABASE_JWT_SECRET"),
             "Optional sign-in provider; built-in sign-in is used without it", None, optional=True),
)
BY_KEY = {p.key: p for p in PROVIDERS}


def _set(value) -> bool:
    if value is None:
        return False
    if hasattr(value, "get_secret_value"):
        return bool(value.get_secret_value())
    return bool(value)


def configured(key: str) -> bool:
    s = get_settings()
    return {
        "anthropic": _set(s.anthropic_api_key),
        "voyage": _set(s.voyage_api_key),
        "serpapi": _set(s.serpapi_api_key),
        "tavily": _set(s.tavily_api_key),
        "adzuna": _set(s.adzuna_app_id) and _set(s.adzuna_app_key),
        "reliefweb": _set(s.reliefweb_appname),
        "himalayas": _set(s.himalayas_api_key),
        "email": _set(s.smtp_from) and (_set(s.resend_api_key) or _set(s.smtp_host)),
        "supabase": _set(s.supabase_url) and _set(s.supabase_jwt_secret),
    }.get(key, False)


def sources_for(key: str) -> list[str]:
    """Job sources whose requests go to this provider."""
    p = BY_KEY.get(key)
    if p is None or p.unit != "requests":
        return []
    return [s.key for s in SOURCES if s.connector and p.env_vars[0] in s.credential_env_vars]


def provider_for_source(source_key: str) -> str | None:
    for p in PROVIDERS:
        if source_key in sources_for(p.key):
            return p.key
    return None


def period_start(period: str | None, now: datetime) -> datetime:
    day = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    return day.replace(day=1) if period == "month" else day


def get_row(db: Session, key: str) -> ApiIntegration:
    p = BY_KEY[key]
    row = db.scalar(select(ApiIntegration).where(ApiIntegration.key == key))
    if row is None:
        row = ApiIntegration(key=key, name=p.name, category=p.category, enabled=True, config={}, quota_used=0,
                             status="not_configured")
        db.add(row)
    row.configured = configured(key)
    if not row.configured:
        row.status = "not_configured"
    elif row.status == "not_configured":
        row.status = "unchecked"
    db.flush()
    return row


def usage(db: Session, key: str, since: datetime) -> int:
    p = BY_KEY[key]
    if p.unit == "requests":
        keys = sources_for(key)
        if not keys:
            return 0
        runs = db.scalars(select(AgentRun.output_summary).where(
            AgentRun.agent == "discovery", AgentRun.started_at >= since,
            AgentRun.input["source"].astext.in_(keys))).all()
        return sum(int((o or {}).get("requests") or 0) for o in runs)
    if p.unit == "tokens":
        return int(db.scalar(select(func.coalesce(func.sum(AgentRun.tokens_used), 0))
                             .where(AgentRun.started_at >= since)) or 0)
    if p.unit == "emails":
        return int(db.scalar(select(func.count()).select_from(Notification).where(
            Notification.channel == NotificationChannel.email, Notification.created_at >= since,
            Notification.delivery_status != "suppressed")) or 0)
    return 0


def quota(db: Session, row: ApiIntegration, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    p = BY_KEY[row.key]
    period = row.quota_period or "month"
    used = usage(db, row.key, period_start(period, now)) if p.unit else 0
    limit = row.quota_limit
    return {"unit": p.unit, "period": period, "used": used, "limit": limit,
            "remaining": None if limit is None else max(0, limit - used),
            "exceeded": limit is not None and used >= limit}


def blocked(db: Session, key: str) -> str | None:
    """Why GreenHire must not call this provider right now, or None. Only admin switches and quotas count here;
    a missing key is handled where the provider is used."""
    row = db.scalar(select(ApiIntegration).where(ApiIntegration.key == key))
    if row is None:
        return None
    name = BY_KEY[key].name
    if not row.enabled:
        return f"{name} is turned off by an admin"
    if row.quota_limit is not None:
        q = quota(db, row)
        if q["exceeded"]:
            return f"{name} reached its {'daily' if q['period'] == 'day' else 'monthly'} limit ({q['used']} of {q['limit']} {q['unit']})"
    return None


def blocked_for_source(db: Session, source_key: str) -> str | None:
    key = provider_for_source(source_key)
    return blocked(db, key) if key else None


def describe(db: Session, row: ApiIntegration) -> dict:
    p = BY_KEY[row.key]
    out = {"key": row.key, "name": p.name, "category": p.category, "env_vars": list(p.env_vars),
           "used_for": p.used_for, "optional": p.optional, "configured": row.configured, "enabled": row.enabled,
           "status": row.status, "last_checked_at": row.last_checked_at, "last_error": row.last_error,
           "live_check": p.live_check, "quota": quota(db, row) if p.unit else None,
           "provider_reported": (row.config or {}).get("provider_reported"), "sources": []}
    if row.key == "anthropic":
        out["model"] = (row.config or {}).get("model") or get_settings().anthropic_model
        out["models"] = list(AI_MODELS)
    keys = sources_for(row.key)
    if keys:
        out["sources"] = [{"key": s.key, "name": s.name, "enabled": s.enabled, "status": s.status.value,
                           "last_success_at": s.last_success_at, "last_error": s.last_error}
                          for s in db.scalars(select(JobSource).where(JobSource.key.in_(keys))
                                              .order_by(JobSource.name)).all()]
    return out


def list_all(db: Session) -> list[dict]:
    return [describe(db, get_row(db, p.key)) for p in PROVIDERS]


# ---------------------------------------------------------------- live checks

def _check_anthropic(row: ApiIntegration) -> tuple[bool, str | None, dict | None]:
    import anthropic
    s = get_settings()
    model = (row.config or {}).get("model") or s.anthropic_model
    client = anthropic.Anthropic(api_key=s.anthropic_api_key.get_secret_value(), timeout=20.0, max_retries=0)
    try:
        client.models.retrieve(model)
    except anthropic.AuthenticationError:
        return False, "The API key was rejected", None
    except anthropic.NotFoundError:
        return False, f"The model {model} is not available to this key", None
    except anthropic.APIStatusError as exc:
        return False, f"Anthropic returned HTTP {exc.status_code}", None
    except anthropic.APIConnectionError:
        return False, "Could not reach the Anthropic API", None
    return True, None, {"model": model}


def _check_serpapi() -> tuple[bool, str | None, dict | None]:
    key = get_settings().serpapi_api_key.get_secret_value()
    try:
        res = httpx.get(SERPAPI_ACCOUNT_URL, params={"api_key": key}, timeout=20.0)
    except httpx.HTTPError:
        return False, "Could not reach SerpAPI", None
    if res.status_code != 200:
        return False, f"SerpAPI returned HTTP {res.status_code}", None
    data = res.json()
    # The account call is free. These numbers cover every app that uses this key, not only GreenHire.
    reported = {k: data.get(k) for k in ("plan_name", "searches_per_month", "this_month_usage",
                                         "plan_searches_left", "total_searches_left") if k in data}
    return True, None, reported


def _check_email() -> tuple[bool, str | None, dict | None]:
    from app.services.notify import email_provider
    s = get_settings()
    if email_provider() == "resend":
        return True, None, {"note": "Resend has no free check call. Use Send test email to confirm delivery."}
    cls = smtplib.SMTP_SSL if s.smtp_port == 465 else smtplib.SMTP
    try:
        with cls(s.smtp_host, s.smtp_port, timeout=20) as smtp:
            if cls is smtplib.SMTP:
                smtp.starttls()
            if s.smtp_username and s.smtp_password:
                smtp.login(s.smtp_username, s.smtp_password.get_secret_value())
    except smtplib.SMTPAuthenticationError:
        return False, "The SMTP server rejected the username or password", None
    except (smtplib.SMTPException, OSError) as exc:
        return False, f"{type(exc).__name__}: could not connect to the SMTP server", None
    return True, None, {"note": "Connected and signed in to the SMTP server. No email was sent."}


def check(db: Session, key: str) -> dict:
    row = get_row(db, key)
    if not row.configured:
        raise ValueError("Set the environment variables first")
    p = BY_KEY[key]
    if not p.live_check:
        raise ValueError(f"{p.name} has no free check call. Its next run shows whether it works.")
    ok, err, reported = {"anthropic": lambda: _check_anthropic(row), "serpapi": _check_serpapi,
                         "email": _check_email}[key]()
    row.status = "ok" if ok else "error"
    row.last_error = err
    row.last_checked_at = datetime.now(UTC)
    if reported is not None:
        row.config = {**(row.config or {}), "provider_reported": {**reported, "at": row.last_checked_at.isoformat()}}
    db.flush()
    return describe(db, row)
