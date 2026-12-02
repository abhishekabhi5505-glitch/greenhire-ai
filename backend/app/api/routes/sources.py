from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_admin
from app.db.session import get_db
from app.models import JobSource, User
from app.models.enums import SourceStatus
from app.services.audit import audit
from app.services.source_registry import sync_sources

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources(user: User = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    sync_sources(db)
    rows = db.scalars(select(JobSource).order_by(JobSource.region, JobSource.name)).all()
    return [
        {"key": r.key, "name": r.name, "kind": r.kind.value, "region": r.region, "status": r.status.value,
         "status_reason": r.status_reason, "enabled": r.enabled, "access_method": r.access_method,
         "credential_env_vars": r.credential_env_vars, "homepage_url": r.homepage_url,
         "terms_notes": r.terms_notes, "last_run_at": r.last_run_at,
         "last_success_at": r.last_success_at, "last_error": r.last_error, "jobs_found_total": r.jobs_found_total}
        for r in rows
    ]


class SourceToggle(BaseModel):
    enabled: bool


@router.patch("/{key}")
def toggle_source(key: str, body: SourceToggle, request: Request, admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)) -> dict:
    row = db.scalar(select(JobSource).where(JobSource.key == key))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown source")
    usable = row.status not in (SourceStatus.unavailable, SourceStatus.awaiting_credentials)
    if body.enabled and not usable:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot enable: {row.status_reason}")
    row.enabled = body.enabled
    row.config = {**(row.config or {}), "admin_set_enabled": True}
    audit(db, "admin.source_toggled", admin.id, request, entity_type="job_source", entity_id=key,
          enabled=body.enabled)
    db.commit()
    return {"key": key, "enabled": row.enabled}
