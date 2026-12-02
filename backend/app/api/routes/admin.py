"""Admin and monitoring. Every route needs the admin role, and every change is written to the audit log."""
import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.rate_limit import hit
from app.db.session import SessionLocal, get_db
from app.models import AgentRun, Application, AuditLog, CandidateProfile, Job, User
from app.models.enums import UserRole
from app.services import admin as svc
from app.services import ai_settings, integrations
from app.services.audit import audit
from app.services.notify import send_email

router = APIRouter(prefix="/admin", tags=["admin"])


def _page(page: int, size: int) -> tuple[int, int]:
    return max(1, page), max(1, min(size, 100))


# ---------------------------------------------------------------- overview and health

@router.get("/overview")
def overview(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return svc.overview(db)


@router.get("/health")
def health(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    return svc.db_health(db)


# ---------------------------------------------------------------- users

@router.get("/users")
def users(q: str | None = None, page: int = 1, size: int = 25, admin: User = Depends(require_admin),
          db: Session = Depends(get_db)) -> dict:
    page, size = _page(page, size)
    stmt = select(User)
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        stmt = stmt.where(or_(func.lower(User.email).like(like), func.lower(User.full_name).like(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.scalars(stmt.order_by(User.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    ids = [u.id for u in rows]
    profiles = dict(db.execute(select(CandidateProfile.user_id, func.count()).where(CandidateProfile.user_id.in_(ids))
                               .group_by(CandidateProfile.user_id)).all())
    apps = dict(db.execute(select(Application.user_id, func.count()).where(Application.user_id.in_(ids))
                           .group_by(Application.user_id)).all())
    return {"total": total, "page": page, "items": [
        {"id": str(u.id), "email": u.email, "full_name": u.full_name, "role": u.role.value, "is_active": u.is_active,
         "auth_provider": u.auth_provider, "created_at": u.created_at, "last_login_at": u.last_login_at,
         "ai_consent": u.ai_processing_consent, "profiles": profiles.get(u.id, 0), "applications": apps.get(u.id, 0),
         "is_you": u.id == admin.id} for u in rows]}


class UserPatch(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


@router.patch("/users/{user_id}")
def update_user(user_id: uuid.UUID, body: UserPatch, request: Request, admin: User = Depends(require_admin),
                db: Session = Depends(get_db)) -> dict:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if u.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "You cannot change your own role or disable your own account")
    changes = {}
    if body.role is not None and body.role != u.role:
        if u.role == UserRole.admin and db.scalar(select(func.count()).select_from(User).where(
                User.role == UserRole.admin, User.is_active.is_(True))) <= 1:
            raise HTTPException(status.HTTP_409_CONFLICT, "GreenHire needs at least one active admin")
        changes["role"] = [u.role.value, body.role.value]
        u.role = body.role
    if body.is_active is not None and body.is_active != u.is_active:
        changes["is_active"] = [u.is_active, body.is_active]
        u.is_active = body.is_active
    if changes:
        audit(db, "admin.user_updated", admin.id, request, entity_type="user", entity_id=str(u.id), changes=changes)
    db.commit()
    return {"id": str(u.id), "role": u.role.value, "is_active": u.is_active}


# ---------------------------------------------------------------- API connections and quotas

@router.get("/integrations")
def list_integrations(admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    out = integrations.list_all(db)
    db.commit()
    return out


class IntegrationPatch(BaseModel):
    enabled: bool | None = None
    quota_limit: int | None = Field(None, ge=1, le=100_000_000)
    clear_quota: bool = False
    quota_period: Literal["day", "month"] | None = None
    model: str | None = None


@router.patch("/integrations/{key}")
def update_integration(key: str, body: IntegrationPatch, request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)) -> dict:
    if key not in integrations.BY_KEY:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown provider")
    row = integrations.get_row(db, key)
    p = integrations.BY_KEY[key]
    changes: dict = {}
    if body.enabled is not None and body.enabled != row.enabled:
        changes["enabled"] = [row.enabled, body.enabled]
        row.enabled = body.enabled
    if body.clear_quota or body.quota_limit is not None or body.quota_period is not None:
        if p.unit is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{p.name} is not metered")
        new_limit = None if body.clear_quota else (body.quota_limit if body.quota_limit is not None else row.quota_limit)
        if new_limit != row.quota_limit:
            changes["quota_limit"] = [row.quota_limit, new_limit]
            row.quota_limit = new_limit
        if body.quota_period and body.quota_period != row.quota_period:
            changes["quota_period"] = [row.quota_period, body.quota_period]
            row.quota_period = body.quota_period
    if body.model is not None:
        if key != "anthropic":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Only the Anthropic provider has a model")
        if body.model not in integrations.AI_MODELS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"Pick one of: {', '.join(integrations.AI_MODELS)}")
        old = (row.config or {}).get("model")
        if body.model != old:
            changes["model"] = [old, body.model]
            row.config = {**(row.config or {}), "model": body.model}
            row.status = "unchecked" if row.configured else row.status
    if changes:
        audit(db, "admin.integration_updated", admin.id, request, entity_type="api_integration", entity_id=key,
              changes=changes)
    db.commit()
    ai_settings.clear()
    return integrations.describe(db, row)


@router.post("/integrations/{key}/check")
def check_integration(key: str, request: Request, admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)) -> dict:
    if key not in integrations.BY_KEY:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown provider")
    hit(f"admin-check:{admin.id}", 20, 3600)
    try:
        out = integrations.check(db, key)
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    audit(db, "admin.integration_checked", admin.id, request, entity_type="api_integration", entity_id=key,
          status=out["status"])
    db.commit()
    return out


@router.post("/integrations/email/test")
def test_email(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    """Sends one email to the signed-in admin's own address, never to anyone else."""
    hit(f"admin-test-email:{admin.id}", 5, 3600)
    if not integrations.configured("email"):
        raise HTTPException(status.HTTP_409_CONFLICT, "Set SMTP_FROM and RESEND_API_KEY or SMTP_HOST first")
    err = send_email(admin.email, "GreenHire: test email",
                     "This is a test from the GreenHire admin page. If you can read it, alert emails work.")
    row = integrations.get_row(db, "email")
    row.status, row.last_error, row.last_checked_at = ("error", err, datetime.now(UTC)) if err else \
        ("ok", None, datetime.now(UTC))
    audit(db, "admin.test_email_sent", admin.id, request, entity_type="api_integration", entity_id="email",
          ok=err is None)
    db.commit()
    return {"sent": err is None, "to": admin.email, "error": err}


# ---------------------------------------------------------------- agent runs

def _run_out(r: AgentRun, email: str | None, full: bool = False) -> dict:
    out = {"id": str(r.id), "agent": r.agent, "trigger": r.trigger, "status": r.status, "user": email,
           "started_at": r.started_at, "finished_at": r.finished_at, "items_processed": r.items_processed,
           "tokens_used": r.tokens_used, "error": r.error, "warnings": r.warnings or [],
           "source": (r.input or {}).get("source")}
    if full:
        out.update(input=r.input, output_summary=r.output_summary)
    return out


@router.get("/runs")
def runs(agent: str | None = None, run_status: str | None = Query(None, alias="status"), days: int = 7,
         page: int = 1, size: int = 50, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    page, size = _page(page, size)
    since = datetime.now(UTC) - timedelta(days=max(1, min(days, 90)))
    stmt = select(AgentRun, User.email).outerjoin(User, User.id == AgentRun.user_id).where(AgentRun.started_at >= since)
    if agent:
        stmt = stmt.where(AgentRun.agent == agent)
    if run_status:
        stmt = stmt.where(AgentRun.status == run_status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(AgentRun.started_at.desc()).offset((page - 1) * size).limit(size)).all()
    summary = db.execute(select(AgentRun.agent, AgentRun.status, func.count()).where(AgentRun.started_at >= since)
                         .group_by(AgentRun.agent, AgentRun.status)).all()
    by_agent: dict[str, dict] = {}
    for a, s, n in summary:
        by_agent.setdefault(a, {})[s] = n
    return {"total": total, "page": page, "by_agent": by_agent, "agents": sorted(by_agent),
            "items": [_run_out(r, e) for r, e in rows]}


@router.get("/runs/{run_id}")
def run_detail(run_id: uuid.UUID, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    r = db.get(AgentRun, run_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Run not found")
    email = db.scalar(select(User.email).where(User.id == r.user_id)) if r.user_id else None
    return _run_out(r, email, full=True)


# ---------------------------------------------------------------- jobs: duplicates and reprocessing

@router.get("/duplicates")
def duplicates(page: int = 1, size: int = 25, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.duplicates(db, *_page(page, size))


@router.post("/duplicates/{job_id}/unlink")
def unlink_duplicate(job_id: uuid.UUID, request: Request, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)) -> dict:
    job = db.get(Job, job_id)
    if job is None or job.duplicate_of_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "That job is not marked as a duplicate")
    original = str(job.duplicate_of_id)
    svc.unlink(db, job)
    audit(db, "admin.duplicate_unlinked", admin.id, request, entity_type="job", entity_id=str(job.id),
          was_duplicate_of=original)
    db.commit()
    return {"id": str(job.id), "duplicate_of_id": None}


class ReprocessIn(BaseModel):
    steps: list[Literal["classify", "eligibility", "dedupe", "verify"]] = Field(min_length=1, max_length=4)


def _reprocess_bg(steps: list[str], user_id) -> None:
    with SessionLocal() as db:
        svc.reprocess(db, steps, user_id)


@router.post("/jobs/reprocess", status_code=202)
def reprocess(body: ReprocessIn, request: Request, background: BackgroundTasks, admin: User = Depends(require_admin),
              db: Session = Depends(get_db)) -> dict:
    hit(f"admin-reprocess:{admin.id}", 6, 3600)
    steps = list(dict.fromkeys(body.steps))
    audit(db, "admin.jobs_reprocessed", admin.id, request, entity_type="job", steps=steps)
    db.commit()
    background.add_task(_reprocess_bg, steps, admin.id)
    return {"started": steps, "note": "Each step shows up in Agent runs when it finishes."}


# ---------------------------------------------------------------- errors and audit log

@router.get("/errors")
def errors(kind: Literal["server", "agent", "source", "email"] | None = None, days: int = 7,
           admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> list[dict]:
    return svc.error_feed(db, max(1, min(days, 90)), kind)


@router.get("/audit")
def audit_log(action: str | None = None, page: int = 1, size: int = 50, admin: User = Depends(require_admin),
              db: Session = Depends(get_db)) -> dict:
    page, size = _page(page, size)
    stmt = select(AuditLog, User.email).outerjoin(User, User.id == AuditLog.user_id)
    if action:
        stmt = stmt.where(AuditLog.action.like(f"{action}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows = db.execute(stmt.order_by(AuditLog.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    return {"total": total, "page": page, "actions": list(actions), "items": [
        {"id": str(a.id), "at": a.created_at, "action": a.action, "user": e, "entity_type": a.entity_type,
         "entity_id": a.entity_id, "ip_address": a.ip_address, "details": a.details} for a, e in rows]}
