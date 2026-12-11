"""Endpoints that replace the Celery worker and beat on serverless hosting.

POST /internal/jobs   QStash calls this to run one background job (see services/deferred.py).
POST /internal/cron   A schedule (QStash, every 30 minutes) calls this. It sends hourly alerts when they are due
                      and starts every user schedule that is due, each as its own job.

Both accept only a QStash signature or `Authorization: Bearer <CRON_SECRET>`.
"""
import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import budget
from app.core.config import get_settings
from app.db.session import get_db
from app.models import AgentRun, ScheduledTask
from app.services import deferred
from app.workers import jobs

log = logging.getLogger(__name__)
router = APIRouter(prefix="/internal", tags=["internal"], include_in_schema=False,
                   dependencies=[Depends(deferred.require_scheduler)])
ALERTS_EVERY = timedelta(minutes=55)


class JobIn(BaseModel):
    kind: str
    args: dict = Field(default_factory=dict)


@router.post("/jobs")
def run_job(body: JobIn) -> dict:
    if body.kind not in jobs.JOBS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Unknown job")
    try:
        return {"kind": body.kind, "result": jobs.run(body.kind, body.args)}
    except Exception as exc:
        log.exception("background job %s failed", body.kind)
        # 200 so QStash does not retry: the failure is already recorded as a failed agent run
        return {"kind": body.kind, "error": type(exc).__name__}


@router.api_route("/cron", methods=["GET", "POST"])
def cron(db: Session = Depends(get_db)) -> dict:
    now = datetime.now(UTC)
    out: dict = {}
    with budget.limit(get_settings().time_budget):
        last = db.scalar(select(AgentRun.started_at).where(AgentRun.agent == "alerts")
                         .order_by(AgentRun.started_at.desc()).limit(1))
        if last is None or now - last >= ALERTS_EVERY:
            out["alerts"] = jobs.alerts()
        due = db.scalars(select(ScheduledTask.id).where(ScheduledTask.enabled.is_(True),
                                                        ScheduledTask.next_run_at <= now)
                         .order_by(ScheduledTask.next_run_at).limit(20)).all()
        started = 0
        db.close()  # each run opens its own session
        if get_settings().qstash_enabled:
            for sid in due:
                deferred.defer(None, "schedule_run", schedule_id=str(sid), trigger="schedule")
                started += 1
        else:
            # No QStash: run them here, one after another, until the time budget is used up
            for sid in due:
                if budget.expired(60):
                    break
                jobs.schedule_run(str(sid), "schedule")
                started += 1
        out["schedules_due"], out["schedules_started"] = len(due), started
    return out
