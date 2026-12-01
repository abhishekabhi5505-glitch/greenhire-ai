"""Keep the job_sources table in sync with the catalog and the live environment."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.catalog import SOURCES
from app.integrations.status import resolve_status
from app.models import JobSource
from app.models.enums import SourceStatus


def sync_sources(db: Session) -> list[JobSource]:
    existing = {s.key: s for s in db.scalars(select(JobSource))}
    rows = []
    for spec in SOURCES:
        row = existing.get(spec.key) or JobSource(key=spec.key, enabled=None)
        status, reason = resolve_status(spec, row.consecutive_failures or 0)
        row.name, row.kind, row.region = spec.name, spec.kind, spec.region
        row.homepage_url, row.access_method = spec.homepage_url, spec.access_method
        row.requires_credentials = bool(spec.credential_env_vars)
        row.credential_env_vars = list(spec.credential_env_vars)
        row.rate_limit_per_minute = spec.rate_limit_per_minute
        row.terms_notes = spec.blocked_reason
        row.status, row.status_reason = status, reason
        usable = status in (SourceStatus.fully_integrated, SourceStatus.partially_integrated,
                            SourceStatus.temporarily_failing)
        # Default new sources to enabled when usable; never enable an unusable source; keep admin choice otherwise
        if row.enabled is None:
            row.enabled = usable
        elif not usable:
            row.enabled = False
        row.config = {**(row.config or {}), **({"site_filter": spec.site_filter} if spec.site_filter else {})}
        db.add(row)
        rows.append(row)
    db.commit()
    return rows
