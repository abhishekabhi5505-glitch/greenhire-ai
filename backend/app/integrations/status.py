"""Compute each source's honest status from code + environment. Never claims more than is true."""
import importlib

from app.core.config import get_settings
from app.integrations.catalog import SourceSpec
from app.models.enums import SourceStatus


def connector_available(spec: SourceSpec) -> bool:
    if not spec.connector:
        return False
    module, _, cls = spec.connector.rpartition(".")
    try:
        return hasattr(importlib.import_module(module), cls)
    except ImportError:
        return False


def missing_credentials(spec: SourceSpec) -> list[str]:
    settings = get_settings()

    def present(var: str) -> bool:
        value = getattr(settings, var.lower(), None)
        if value is not None and hasattr(value, "get_secret_value"):
            value = value.get_secret_value()
        return bool(value)

    return [v for v in spec.credential_env_vars if not present(v)]


def resolve_status(spec: SourceSpec, consecutive_failures: int = 0) -> tuple[SourceStatus, str]:
    if spec.blocked_reason:
        reason = spec.blocked_reason + (f" Fallback: {spec.fallback}" if spec.fallback else "")
        return SourceStatus.unavailable, reason
    if not connector_available(spec):
        return SourceStatus.unavailable, "Connector not implemented yet."
    missing = missing_credentials(spec)
    if missing:
        return SourceStatus.awaiting_credentials, f"Set {', '.join(missing)} to enable."
    if consecutive_failures >= 3:
        return SourceStatus.temporarily_failing, f"{consecutive_failures} consecutive failed runs."
    if spec.kind.value in ("search", "career_page"):
        return SourceStatus.partially_integrated, "Found through search results; coverage depends on indexing."
    return SourceStatus.fully_integrated, "Connector active."
