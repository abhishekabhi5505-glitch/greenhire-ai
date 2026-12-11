from fastapi import APIRouter, Depends
from redis import Redis
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


def _configured(value) -> bool:
    if value is None:
        return False
    if hasattr(value, "get_secret_value"):
        return bool(value.get_secret_value())
    return bool(value)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    s = get_settings()
    checks: dict[str, dict] = {}
    try:
        db.execute(text("SELECT 1"))
        ext = db.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'")).scalar()
        checks["database"] = {"ok": True, "pgvector": ext}
    except Exception as exc:  # noqa: BLE001
        checks["database"] = {"ok": False, "error": type(exc).__name__}
    try:
        Redis.from_url(s.redis_url, socket_timeout=2, socket_connect_timeout=2).ping()
        checks["redis"] = {"ok": True}
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = {"ok": False, "error": type(exc).__name__}

    integrations = {
        "anthropic": _configured(s.anthropic_api_key),
        "tavily": _configured(s.tavily_api_key),
        "serpapi": _configured(s.serpapi_api_key),
        "reliefweb": _configured(s.reliefweb_appname),
        "adzuna": _configured(s.adzuna_app_id) and _configured(s.adzuna_app_key),
        "supabase_auth": _configured(s.supabase_url) and _configured(s.supabase_jwt_secret),
        "email_smtp": _configured(s.smtp_host) and _configured(s.smtp_from),
        "email_resend": _configured(s.resend_api_key),
        "background_jobs_qstash": s.qstash_enabled,
    }
    ok = all(c["ok"] for c in checks.values())
    return {"status": "ok" if ok else "degraded", "environment": s.environment, "serverless": s.serverless,
            "checks": checks,
            "integrations_configured": integrations}
