"""Notifications, scheduled runs and saved-search alerts."""
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import current_user, require_admin
from app.core.rate_limit import hit
from app.db.session import SessionLocal, get_db
from app.integrations.catalog import SOURCES_BY_KEY
from app.models import Notification, SavedSearch, ScheduledTask, User
from app.models.enums import NotificationChannel, ScheduleFrequency
from app.services import schedules as svc
from app.services.audit import audit
from app.services.boolean_query import QueryError, parse
from app.services.notify import email_provider

router = APIRouter(tags=["notifications"])
VISIBLE = (Notification.channel == NotificationChannel.in_app) & (Notification.delivery_status != "suppressed")


# ---------------------------------------------------------------- notifications

def _n(n: Notification) -> dict:
    return {"id": str(n.id), "type": n.type, "title": n.title, "body": n.body, "link": n.link,
            "read": n.read_at is not None, "created_at": n.created_at}


@router.get("/notifications")
def list_notifications(unread: bool = False, page: int = Query(default=1, ge=1, le=100),
                       page_size: int = Query(default=30, ge=1, le=100),
                       user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    q = select(Notification).where(Notification.user_id == user.id, VISIBLE)
    if unread:
        q = q.where(Notification.read_at.is_(None))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Notification.created_at.desc()).offset((page - 1) * page_size).limit(page_size))
    unread_n = db.scalar(select(func.count()).where(Notification.user_id == user.id, VISIBLE,
                                                    Notification.read_at.is_(None))) or 0
    last_email = db.scalar(select(Notification).where(Notification.user_id == user.id,
                                                      Notification.channel == NotificationChannel.email)
                           .order_by(Notification.created_at.desc()).limit(1))
    return {"items": [_n(n) for n in rows], "total": total, "unread": unread_n,
            "email": {"configured": email_provider() is not None,
                      "last": {"status": last_email.delivery_status, "error": last_email.delivery_error,
                               "at": last_email.created_at} if last_email else None}}


@router.get("/notifications/unread-count")
def unread_count(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return {"unread": db.scalar(select(func.count()).where(Notification.user_id == user.id, VISIBLE,
                                                           Notification.read_at.is_(None))) or 0}


@router.post("/notifications/{nid}/read")
def mark_read(nid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    n = db.scalar(select(Notification).where(Notification.id == nid, Notification.user_id == user.id))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    n.read_at = n.read_at or datetime.now(UTC)
    db.commit()
    return _n(n)


@router.post("/notifications/read-all")
def mark_all_read(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    res = db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
                     .values(read_at=datetime.now(UTC)))
    db.commit()
    return {"marked": res.rowcount}


@router.delete("/notifications/{nid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(nid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.scalar(select(Notification).where(Notification.id == nid, Notification.user_id == user.id))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    db.delete(n)
    db.commit()


# ---------------------------------------------------------------- schedules

class ScheduleIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    frequency: ScheduleFrequency
    run_hour_local: int | None = Field(default=None, ge=0, le=23)
    run_weekday: int | None = Field(default=None, ge=0, le=6)
    categories: list[str] = Field(default_factory=list, max_length=20)
    queries: list[str] = Field(default_factory=list, max_length=10)
    source_keys: list[str] = Field(default_factory=list, max_length=60)
    steps: dict[str, bool] = Field(default_factory=dict)
    enabled: bool = True

    @model_validator(mode="after")
    def _check(self):
        bad = [k for k in self.source_keys if k not in SOURCES_BY_KEY]
        if bad:
            raise ValueError(f"Unknown source: {', '.join(bad)}")
        if any(len(q) > 200 for q in self.queries):
            raise ValueError("Each search phrase can be at most 200 characters")
        self.steps = {k: bool(v) for k, v in self.steps.items() if k in ("verify", "match", "dedupe", "notify")}
        return self


class SchedulePatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    frequency: ScheduleFrequency | None = None
    run_hour_local: int | None = Field(default=None, ge=0, le=23)
    run_weekday: int | None = Field(default=None, ge=0, le=6)
    categories: list[str] | None = Field(default=None, max_length=20)
    queries: list[str] | None = Field(default=None, max_length=10)
    enabled: bool | None = None


def _s(db: Session, t: ScheduledTask) -> dict:
    run = svc.last_run(db, t)
    return {"id": str(t.id), "name": t.name, "frequency": t.frequency.value, "run_hour_local": t.run_hour_local,
            "run_weekday": t.run_weekday, "categories": t.categories, "queries": t.queries,
            "source_keys": t.source_keys, "steps": t.steps, "enabled": t.enabled, "next_run_at": t.next_run_at,
            "last_run_at": t.last_run_at, "last_status": t.last_status,
            "last_run": {"status": run.status, "summary": run.output_summary, "warnings": run.warnings,
                         "error": run.error, "finished_at": run.finished_at} if run else None}


def _own_schedule(db: Session, user: User, sid: uuid.UUID) -> ScheduledTask:
    t = db.scalar(select(ScheduledTask).where(ScheduledTask.id == sid, ScheduledTask.user_id == user.id))
    if t is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Schedule not found")
    return t


@router.get("/schedules")
def list_schedules(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(ScheduledTask).where(ScheduledTask.user_id == user.id).order_by(ScheduledTask.created_at))
    return {"items": [_s(db, t) for t in rows], "max": svc.MAX_SCHEDULES,
            "timezone": str(svc.tz_of(user)), "worker_note": "Runs need the GreenHire worker and beat to be running."}


@router.post("/schedules", status_code=status.HTTP_201_CREATED)
def create_schedule(body: ScheduleIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    n = db.scalar(select(func.count()).where(ScheduledTask.user_id == user.id)) or 0
    if n >= svc.MAX_SCHEDULES:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You can have up to {svc.MAX_SCHEDULES} schedules")
    t = ScheduledTask(user_id=user.id, **body.model_dump())
    t.steps = {"verify": True, "match": True, "dedupe": True, "notify": True, **body.steps}
    t.next_run_at = svc.next_run(t, datetime.now(UTC), svc.tz_of(user)) if t.enabled else None
    db.add(t)
    db.commit()
    return _s(db, t)


@router.patch("/schedules/{sid}")
def update_schedule(sid: uuid.UUID, body: SchedulePatch, user: User = Depends(current_user),
                    db: Session = Depends(get_db)) -> dict:
    t = _own_schedule(db, user, sid)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None or k in ("run_hour_local", "run_weekday"):
            setattr(t, k, v)
    t.next_run_at = svc.next_run(t, datetime.now(UTC), svc.tz_of(user)) if t.enabled else None
    db.commit()
    return _s(db, t)


@router.delete("/schedules/{sid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_schedule(sid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own_schedule(db, user, sid))
    db.commit()


def _run_in_background(sid: uuid.UUID) -> None:
    with SessionLocal() as db:
        t = db.get(ScheduledTask, sid)
        if t is not None:
            svc.run_task(db, t, "manual")


@router.post("/schedules/{sid}/run", status_code=status.HTTP_202_ACCEPTED)
def run_schedule_now(sid: uuid.UUID, background: BackgroundTasks, user: User = Depends(current_user),
                     db: Session = Depends(get_db)) -> dict:
    t = _own_schedule(db, user, sid)
    hit(f"schedule-run:{user.id}", 6, 3600)
    background.add_task(_run_in_background, t.id)
    return {"started": True, "note": "Sources that ran recently are skipped until their minimum interval passes."}


# ---------------------------------------------------------------- saved searches

class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    query: str | None = Field(default=None, max_length=500)
    filters: dict = Field(default_factory=dict)
    alerts_enabled: bool = True

    @model_validator(mode="after")
    def _check(self):
        if self.query and self.query.strip():
            try:
                parse(self.query)
            except QueryError as exc:
                raise ValueError(f"Search: {exc}") from exc
        allowed = {"category", "arrangement", "india_eligible", "source", "posted_within_days", "salary_disclosed"}
        self.filters = {k: v for k, v in self.filters.items() if k in allowed}
        return self


class SavedSearchPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    alerts_enabled: bool | None = None


def _ss(s: SavedSearch) -> dict:
    return {"id": str(s.id), "name": s.name, "query": s.query, "filters": s.filters,
            "alerts_enabled": s.alerts_enabled, "last_alerted_at": s.last_alerted_at, "created_at": s.created_at}


def _own_search(db: Session, user: User, sid: uuid.UUID) -> SavedSearch:
    s = db.scalar(select(SavedSearch).where(SavedSearch.id == sid, SavedSearch.user_id == user.id))
    if s is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved search not found")
    return s


@router.get("/saved-searches")
def list_saved(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id).order_by(SavedSearch.created_at.desc()))
    return {"items": [_ss(s) for s in rows]}


@router.get("/saved-searches/{sid}")
def get_saved(sid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    return _ss(_own_search(db, user, sid))


@router.post("/saved-searches", status_code=status.HTTP_201_CREATED)
def create_saved(body: SavedSearchIn, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    if (db.scalar(select(func.count()).where(SavedSearch.user_id == user.id)) or 0) >= 20:
        raise HTTPException(status.HTTP_409_CONFLICT, "You can save up to 20 searches")
    s = SavedSearch(user_id=user.id, name=body.name.strip(), query=(body.query or "").strip() or None,
                    filters=body.filters, alerts_enabled=body.alerts_enabled, last_alerted_at=datetime.now(UTC))
    db.add(s)
    db.commit()
    return _ss(s)


@router.patch("/saved-searches/{sid}")
def update_saved(sid: uuid.UUID, body: SavedSearchPatch, user: User = Depends(current_user),
                 db: Session = Depends(get_db)) -> dict:
    s = _own_search(db, user, sid)
    if body.name is not None:
        s.name = body.name.strip()
    if body.alerts_enabled is not None:
        if body.alerts_enabled and not s.alerts_enabled:
            s.last_alerted_at = datetime.now(UTC)  # only jobs found from now on
        s.alerts_enabled = body.alerts_enabled
    db.commit()
    return _ss(s)


@router.delete("/saved-searches/{sid}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved(sid: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_own_search(db, user, sid))
    db.commit()


# ---------------------------------------------------------------- admin

@router.post("/alerts/run")
def run_alerts_now(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    out = svc.run_alerts(db, "manual")
    audit(db, "alerts.run", admin.id, request, **out)
    db.commit()
    return out
