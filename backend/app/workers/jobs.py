"""Background jobs that the API starts: one plain function per kind, called with JSON-safe arguments.

Where they run:
- Docker and Render (no QStash configured): FastAPI's BackgroundTasks, after the response, exactly as before.
- Serverless (QStash configured): QStash calls POST /api/v1/internal/jobs, so each job gets its own function run.

Every job runs inside the time budget from settings (none on Docker and Render).
"""
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime

from redis.exceptions import RedisError

from app.core import budget
from app.core.config import get_settings
from app.db.session import SessionLocal


def _uid(v):
    return uuid.UUID(v) if isinstance(v, str) else v


def schedule_run(schedule_id: str, trigger: str = "manual") -> dict:
    """A user's scheduled run. trigger='schedule' (from the cron) only runs it if it is still due."""
    from app.models import ScheduledTask
    from app.services import schedules
    with SessionLocal() as db:
        task = db.get(ScheduledTask, _uid(schedule_id))
        if task is None:
            return {"skipped": "schedule not found"}
        if trigger == "schedule":
            if not task.enabled or (task.next_run_at and task.next_run_at > datetime.now(UTC)):
                return {"skipped": "not due"}
            lock = schedules._lock(f"sched:{task.id}", 3600)
            if lock is None:
                return {"skipped": "already running"}
            try:
                return schedules.run_task(db, task, "schedule")
            finally:
                with suppress(RedisError):
                    lock.delete(f"sched:{task.id}")
        return schedules.run_task(db, task, trigger)


def discovery(keys: list[str], force: bool, user_id: str | None) -> dict:
    from app.services import discovery as svc
    with SessionLocal() as db:
        if keys:
            out = []
            for k in keys:
                if budget.expired(svc.SOURCE_RESERVE_SECONDS):
                    out.append({"source": k, "skipped": True, "reason": svc.OUT_OF_TIME})
                    continue
                try:
                    out.append(svc.run_source(db, k, "manual", _uid(user_id), force))
                except svc.SourceUnavailable:
                    pass
        else:
            out = svc.run_all(db, "manual", _uid(user_id), force)
        return {"sources": len(out)}


def verification(limit: int, user_id: str | None) -> dict:
    from app.agents import verification as agent
    with SessionLocal() as db:
        out = agent.run(db, "manual", _uid(user_id), limit=limit)
        db.commit()
        return out


def research(limit: int, user_id: str | None) -> dict:
    from app.agents import company_research
    with SessionLocal() as db:
        out = company_research.run(db, "manual", _uid(user_id), limit=limit)
        db.commit()
        return {k: v for k, v in out.items() if k != "results"}


def reprocess(steps: list[str], user_id: str | None) -> dict:
    from app.services import admin
    with SessionLocal() as db:
        return admin.reprocess(db, steps, _uid(user_id))


def alerts() -> dict:
    from app.services import schedules
    with SessionLocal() as db:
        out = schedules.run_alerts(db)
        db.commit()
        return out


JOBS: dict[str, Callable[..., dict]] = {
    "schedule_run": schedule_run,
    "discovery": discovery,
    "verification": verification,
    "research": research,
    "reprocess": reprocess,
    "alerts": alerts,
}


def run(kind: str, args: dict) -> dict:
    fn = JOBS.get(kind)
    if fn is None:
        raise KeyError(kind)
    with budget.limit(get_settings().time_budget):
        return fn(**args)
