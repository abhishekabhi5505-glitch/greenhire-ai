"""Celery worker and beat.

Run locally:
    uv run celery -A app.workers.celery_app worker --loglevel=info
    uv run celery -A app.workers.celery_app beat --loglevel=info

Beat only enqueues two small tasks. The schedule itself (which user's run is due) lives in the database
(scheduled_tasks.next_run_at), so users can change it without restarting anything.
"""
from celery import Celery

from app.core.config import get_settings
from app.db.session import SessionLocal

settings = get_settings()
celery = Celery("greenhire", broker=settings.redis_url)
celery.conf.update(
    task_ignore_result=True, task_acks_late=True, worker_prefetch_multiplier=1, timezone="UTC",
    task_time_limit=3600, task_soft_time_limit=3300,
    beat_schedule={
        "due-schedules": {"task": "greenhire.tick", "schedule": 300.0},
        "alerts": {"task": "greenhire.alerts", "schedule": 3600.0},
    },
)


@celery.task(name="greenhire.tick")
def tick() -> dict:
    from app.services import schedules
    with SessionLocal() as db:
        return schedules.tick(db)


@celery.task(name="greenhire.alerts")
def alerts() -> dict:
    from app.services import schedules
    with SessionLocal() as db:
        out = schedules.run_alerts(db)
        db.commit()
        return out


@celery.task(name="greenhire.run_schedule")
def run_schedule(task_id: str, trigger: str = "manual") -> dict:
    import uuid

    from app.models import ScheduledTask
    from app.services import schedules
    with SessionLocal() as db:
        task = db.get(ScheduledTask, uuid.UUID(task_id))
        return schedules.run_task(db, task, trigger) if task else {"error": "schedule not found"}
