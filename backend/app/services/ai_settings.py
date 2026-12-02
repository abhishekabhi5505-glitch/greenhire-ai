"""Admin switches for Claude: on or off, which model, and an optional token limit.

They live on the "anthropic" row of api_integrations. Calls to Claude happen in many places that have no database
session at hand, so the row is read through a short-lived cache (30 seconds). A change made in the admin page
reaches every worker within that time.
"""
import logging
import time

from app.core.config import get_settings

log = logging.getLogger(__name__)
TTL = 30.0
_cache: dict = {"at": 0.0, "value": None}


def clear() -> None:
    _cache["at"], _cache["value"] = 0.0, None


def _load() -> dict:
    from app.db.session import SessionLocal
    from app.services import integrations
    s = get_settings()
    out = {"enabled": True, "model": s.anthropic_model, "blocked": None}
    with SessionLocal() as db:
        from sqlalchemy import select

        from app.models import ApiIntegration
        row = db.scalar(select(ApiIntegration).where(ApiIntegration.key == "anthropic"))
        if row is not None:
            out["enabled"] = row.enabled
            out["model"] = (row.config or {}).get("model") or s.anthropic_model
            out["blocked"] = integrations.blocked(db, "anthropic")
    return out


def state() -> dict:
    now = time.monotonic()
    if _cache["value"] is None or now - _cache["at"] > TTL:
        try:
            _cache["value"] = _load()
        except Exception as exc:  # noqa: BLE001 - never let a settings read break the app
            log.warning("could not read AI settings: %s", type(exc).__name__)
            _cache["value"] = {"enabled": True, "model": get_settings().anthropic_model, "blocked": None}
        _cache["at"] = now
    return _cache["value"]


def model() -> str:
    return state()["model"]


def blocked() -> str | None:
    return state()["blocked"]
