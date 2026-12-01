from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import JobSource
from app.services.source_registry import sync_sources

router = APIRouter(prefix="/sources", tags=["sources"])


@router.get("")
def list_sources(db: Session = Depends(get_db)) -> list[dict]:
    sync_sources(db)
    rows = db.scalars(select(JobSource).order_by(JobSource.region, JobSource.name)).all()
    return [
        {"key": r.key, "name": r.name, "kind": r.kind.value, "region": r.region, "status": r.status.value,
         "status_reason": r.status_reason, "enabled": r.enabled, "access_method": r.access_method,
         "credential_env_vars": r.credential_env_vars, "homepage_url": r.homepage_url,
         "last_success_at": r.last_success_at, "last_error": r.last_error, "jobs_found_total": r.jobs_found_total}
        for r in rows
    ]
