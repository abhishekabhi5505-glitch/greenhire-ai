"""What the admin pages show: counts, database health, a combined error feed, duplicates and reprocessing."""
import logging
import traceback as tb
from datetime import UTC, datetime, timedelta

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session, aliased

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import (
    AgentRun,
    Application,
    CandidateProfile,
    ErrorLog,
    Job,
    JobHistory,
    JobSource,
    Notification,
    User,
)
from app.models.enums import NotificationChannel, SourceStatus

TABLES = ("jobs", "job_sources", "users", "candidate_profiles", "cv_documents", "applications", "notifications",
          "agent_runs", "audit_logs", "error_logs", "job_matches", "companies")
log = logging.getLogger(__name__)
REPROCESS_STEPS = ("classify", "eligibility", "dedupe", "verify")


def overview(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    day, week = now - timedelta(days=1), now - timedelta(days=7)
    jobs_by_status = dict(db.execute(select(Job.verification_status, func.count())
                                     .where(Job.duplicate_of_id.is_(None), Job.is_fixture.is_(False))
                                     .group_by(Job.verification_status)).all())
    runs = dict(db.execute(select(AgentRun.status, func.count()).where(AgentRun.started_at >= day)
                           .group_by(AgentRun.status)).all())
    failing = db.scalars(select(JobSource.name).where(JobSource.enabled.is_(True),
                                                      JobSource.status == SourceStatus.temporarily_failing)).all()
    return {
        "users": {"total": db.scalar(select(func.count()).select_from(User)),
                  "active_7d": db.scalar(select(func.count()).select_from(User).where(User.last_login_at >= week)),
                  "disabled": db.scalar(select(func.count()).select_from(User).where(User.is_active.is_(False))),
                  "admins": db.scalar(select(func.count()).select_from(User).where(User.role == "admin"))},
        "jobs": {"listed": sum(jobs_by_status.values()),
                 "by_status": {k.value: v for k, v in jobs_by_status.items()},
                 "duplicates": db.scalar(select(func.count()).select_from(Job).where(Job.duplicate_of_id.is_not(None))),
                 "new_24h": db.scalar(select(func.count()).select_from(Job).where(
                     Job.discovered_at >= day, Job.is_fixture.is_(False), Job.duplicate_of_id.is_(None)))},
        "sources": {"enabled": db.scalar(select(func.count()).select_from(JobSource).where(JobSource.enabled.is_(True))),
                    "total": db.scalar(select(func.count()).select_from(JobSource)), "failing": list(failing)},
        "runs_24h": runs,
        "errors_7d": db.scalar(select(func.count()).select_from(ErrorLog).where(ErrorLog.created_at >= week)),
        "email_failures_7d": db.scalar(select(func.count()).select_from(Notification).where(
            Notification.channel == NotificationChannel.email, Notification.delivery_status == "failed",
            Notification.created_at >= week)),
        "profiles": db.scalar(select(func.count()).select_from(CandidateProfile)),
        "applications": db.scalar(select(func.count()).select_from(Application)),
    }


def db_health(db: Session) -> dict:
    out: dict = {}
    try:
        out["database"] = {
            "ok": True,
            "size_bytes": db.scalar(text("SELECT pg_database_size(current_database())")),
            "postgres": (db.scalar(text("SHOW server_version")) or "").split(" ")[0],
            "pgvector": db.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'")),
            "connections": db.scalar(text("SELECT count(*) FROM pg_stat_activity WHERE datname = current_database()")),
            "migration": db.scalar(text("SELECT version_num FROM alembic_version LIMIT 1"))
            if db.scalar(text("SELECT to_regclass('alembic_version')")) else None,
        }
        tables = []
        for name in TABLES:  # a fixed allowlist, so the names are safe to put in SQL
            if db.scalar(text("SELECT to_regclass(:t)"), {"t": name}) is None:
                continue
            tables.append({"name": name, "rows": db.scalar(text(f"SELECT count(*) FROM {name}")),
                           "size_bytes": db.scalar(text("SELECT pg_total_relation_size(CAST(:t AS regclass))"), {"t": name})})
        out["tables"] = sorted(tables, key=lambda t: -t["size_bytes"])
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        out["database"] = {"ok": False, "error": type(exc).__name__}
        out["tables"] = []
    try:
        r = Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)
        info = r.info("memory")
        out["redis"] = {"ok": True, "used_memory": info.get("used_memory_human")}
    except RedisError as exc:
        out["redis"] = {"ok": False, "error": type(exc).__name__}
    # The worker and beat have no health endpoint; their last runs show whether they are alive.
    last = {a: db.scalar(select(func.max(AgentRun.started_at)).where(AgentRun.agent == a))
            for a in ("alerts", "scheduler", "discovery", "verification")}
    out["background"] = {"last_runs": last,
                         "note": "Hourly alerts run by the beat scheduler. If the last one is more than about two "
                                 "hours old, check that the worker and beat are running."}
    return out


# ---------------------------------------------------------------- error log

def record_exception(method: str, path: str, exc: BaseException, user_id=None) -> None:
    """Called for unhandled server errors. Uses its own session so the failed request's session does not matter."""
    try:
        with SessionLocal() as db:
            db.add(ErrorLog(method=method[:10], path=path[:500], error_type=type(exc).__name__[:120],
                            message=str(exc)[:2000] or type(exc).__name__,
                            traceback="".join(tb.format_exception(exc))[-6000:], user_id=user_id))
            db.commit()
    except Exception as err:  # noqa: BLE001 - logging an error must never raise another
        log.warning("could not store error log entry: %s", type(err).__name__)


def error_feed(db: Session, days: int = 7, kind: str | None = None, limit: int = 100) -> list[dict]:
    since = datetime.now(UTC) - timedelta(days=days)
    items: list[dict] = []
    if kind in (None, "server"):
        for e in db.scalars(select(ErrorLog).where(ErrorLog.created_at >= since)
                            .order_by(ErrorLog.created_at.desc()).limit(limit)):
            items.append({"kind": "server", "at": e.created_at, "title": f"{e.error_type} on {e.method} {e.path}",
                          "detail": e.message, "traceback": e.traceback, "id": str(e.id)})
    if kind in (None, "agent"):
        for r in db.scalars(select(AgentRun).where(AgentRun.started_at >= since, AgentRun.status == "failed")
                            .order_by(AgentRun.started_at.desc()).limit(limit)):
            src = (r.input or {}).get("source")
            items.append({"kind": "agent", "at": r.started_at, "title": f"{r.agent} run failed" + (f" ({src})" if src else ""),
                          "detail": r.error, "id": str(r.id)})
    if kind in (None, "source"):
        for s in db.scalars(select(JobSource).where(JobSource.last_error_at >= since)
                            .order_by(JobSource.last_error_at.desc()).limit(limit)):
            items.append({"kind": "source", "at": s.last_error_at, "title": f"{s.name}: last run failed",
                          "detail": f"{s.last_error} ({s.consecutive_failures} failure(s) in a row)", "id": s.key})
    if kind in (None, "email"):
        for n in db.scalars(select(Notification).where(
                Notification.channel == NotificationChannel.email, Notification.delivery_status == "failed",
                Notification.created_at >= since).order_by(Notification.created_at.desc()).limit(limit)):
            items.append({"kind": "email", "at": n.created_at, "title": f"Email not sent: {n.title}",
                          "detail": n.delivery_error, "id": str(n.id)})
    items.sort(key=lambda x: x["at"], reverse=True)
    return items[:limit]


# ---------------------------------------------------------------- duplicates

def duplicates(db: Session, page: int = 1, size: int = 25) -> dict:
    orig = aliased(Job)
    base = select(Job, orig).join(orig, orig.id == Job.duplicate_of_id)
    total = db.scalar(select(func.count()).select_from(Job).where(Job.duplicate_of_id.is_not(None)))
    rows = db.execute(base.order_by(Job.discovered_at.desc()).offset((page - 1) * size).limit(size)).all()

    def brief(j: Job) -> dict:
        return {"id": str(j.id), "title": j.title, "company": j.company_name, "location": j.location_raw,
                "source": j.source.name if j.source else None, "source_url": j.source_url,
                "discovered_at": j.discovered_at}
    return {"total": total, "page": page, "items": [{"duplicate": brief(d), "original": brief(o)} for d, o in rows]}


def unlink(db: Session, job: Job) -> None:
    old = job.duplicate_of_id
    job.duplicate_of_id = None
    job.dedupe_exempt = True
    db.add(JobHistory(job_id=job.id, change_type="duplicate_unlinked",
                      changes={"duplicate_of": [str(old) if old else None, None], "by": "admin"}))


def reprocess(db: Session, steps: list[str], user_id=None) -> dict:
    """Re-run the job agents over existing jobs. Each step records its own agent run."""
    from app.agents import remote, specialist, verification
    from app.services import ingest
    out: dict = {}
    if "classify" in steps:
        out["classify"] = specialist.run(db, "manual", user_id)
    if "eligibility" in steps:
        out["eligibility"] = remote.run(db, "manual", user_id)
    if "dedupe" in steps:
        out["dedupe"] = ingest.dedupe_existing(db)
        db.commit()
    if "verify" in steps:
        out["verify"] = verification.run(db, "manual", user_id, limit=100)
    return out
