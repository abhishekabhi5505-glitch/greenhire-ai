"""Scheduled runs and alerts.

A user's schedule runs the pipeline end to end: discover -> link duplicates -> verify -> match -> notify.
Discovery is shared by everyone, so a schedule never forces a source: each source keeps its own minimum interval
and daily quota (see services/discovery.py). Schedules can only narrow which new jobs the user is told about
(categories and search words); they do not change what is fetched.

Alerts run hourly: follow-up reminders, deadlines on tracked jobs and saved-search alerts. Each is sent once.
"""
import logging
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import verification
from app.agents.assistant import load_profile
from app.agents.runtime import agent_run
from app.core import budget
from app.core.config import get_settings
from app.models import AgentRun, Application, Job, SavedSearch, ScheduledTask, User
from app.models.enums import ApplicationStage, ScheduleFrequency
from app.services import discovery, ingest, matching
from app.services.boolean_query import QueryError, parse
from app.services.job_search import HIDDEN_STATUSES, apply_filters
from app.services.notify import notify, prefs
from app.services.visibility import visible_jobs

log = logging.getLogger(__name__)
F = ScheduleFrequency
HOURS = {F.every_3h: 3, F.every_6h: 6, F.every_12h: 12}
MAX_SCHEDULES = 5
# With a time budget, verification is skipped when less than this is left, so matching and alerts still happen
VERIFY_RESERVE_SECONDS = 40
MAX_LISTED = 5
OPEN_STAGES = (ApplicationStage.interested, ApplicationStage.saved)
CLOSED_STAGES = (ApplicationStage.offer_received, ApplicationStage.rejected, ApplicationStage.withdrawn)


def tz_of(user: User | None) -> ZoneInfo:
    name = user.preferences.timezone if user and user.preferences else "Asia/Kolkata"
    try:
        return ZoneInfo(name or "Asia/Kolkata")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Kolkata")


def next_run(task: ScheduledTask, now: datetime, tz: ZoneInfo) -> datetime:
    if task.frequency in HOURS:
        return now + timedelta(hours=HOURS[task.frequency])
    local = now.astimezone(tz)
    hour = task.run_hour_local if task.run_hour_local is not None else 8
    cand = local.replace(hour=hour, minute=0, second=0, microsecond=0)
    if task.frequency is F.daily:
        if cand <= local:
            cand += timedelta(days=1)
    else:
        weekday = task.run_weekday if task.run_weekday is not None else 0
        cand += timedelta(days=(weekday - cand.weekday()) % 7)
        if cand <= local:
            cand += timedelta(days=7)
    return cand.astimezone(UTC)


# ---------------------------------------------------------------- one scheduled run

def _wanted(job: Job, task: ScheduledTask, words: list) -> bool:
    if task.categories and not set(task.categories) & set(job.categories or []):
        return False
    if not words:
        return True
    text = f"{job.title} {job.company_name} {job.description or ''}".lower()
    return any(all(w in text for w in phrase) for phrase in words)


def run_task(db: Session, task: ScheduledTask, trigger: str = "schedule", now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    user = db.get(User, task.user_id)
    since = task.last_run_at or (now - timedelta(days=1))
    steps = {"verify": True, "match": True, "dedupe": True, "notify": True, **(task.steps or {})}
    summary: dict = {}
    try:
        with agent_run(db, "scheduler", trigger, task.user_id, {"schedule": task.name, "id": str(task.id)}) as r:
            r.scheduled_task_id = task.id
            if task.source_keys:
                results = []
                for key in task.source_keys:
                    if budget.expired(discovery.SOURCE_RESERVE_SECONDS):
                        results.append({"source": key, "skipped": True, "reason": discovery.OUT_OF_TIME})
                        continue
                    try:
                        results.append(discovery.run_source(db, key, "schedule", task.user_id))
                    except discovery.SourceUnavailable as exc:
                        results.append({"source": key, "skipped": True, "reason": str(exc)})
            else:
                results = discovery.run_all(db, "schedule", task.user_id)
            summary["sources_run"] = sum(1 for x in results if not x.get("skipped"))
            summary["sources_skipped"] = sum(1 for x in results if x.get("skipped"))
            summary["jobs_created"] = sum(x.get("created", 0) for x in results)
            errors = [f"{x['source']}: {x['error']}" for x in results if x.get("error")]
            if steps["dedupe"]:
                summary["duplicates_linked"] = ingest.dedupe_existing(db).get("duplicates_linked", 0)
            if steps["verify"] and not budget.expired(VERIFY_RESERVE_SECONDS):
                v = verification.run(db, "schedule", task.user_id, limit=50)
                summary["verified"] = v.get("checked", 0)
            new_jobs = list(db.scalars(select(Job).where(
                visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES), Job.discovered_at > since)))
            words = [[w.lower() for w in q.split() if w] for q in task.queries or [] if q.strip()]
            new_jobs = [j for j in new_jobs if _wanted(j, task, words)]
            summary["new_jobs"] = len(new_jobs)
            good: list[tuple[int, Job]] = []
            profile = load_profile(db, user, user.preferences.active_profile_id if user.preferences else None)
            if steps["match"] and profile and new_jobs:
                p = prefs(db, user)
                scores = matching.ensure(db, profile, new_jobs, p.scoring_weights)
                good = sorted(((round(m.overall_score), j) for j in new_jobs
                               if (m := scores.get(j.id)) is not None and m.overall_score >= p.min_match_for_alert),
                              key=lambda t: -t[0])
                summary["matches_above_threshold"] = len(good)
            if steps["notify"]:
                if good:
                    lines = [f"Match {s}: {j.title}, {j.company_name}" for s, j in good[:MAX_LISTED]]
                    more = f"\nand {len(good) - MAX_LISTED} more" if len(good) > MAX_LISTED else ""
                    notify(db, user, "new_matches", f"{len(good)} new job{'s' if len(good) != 1 else ''} match your "
                           f"profile ({task.name})", "\n".join(lines) + more, "/jobs?sort=match")
                elif new_jobs and not profile:
                    notify(db, user, "new_jobs", f"{len(new_jobs)} new job{'s' if len(new_jobs) != 1 else ''} "
                           f"({task.name})", "Add a profile to get only the jobs that match you.", "/jobs")
            r.items_processed = summary["new_jobs"]
            r.output_summary = summary
            if errors:
                r.warnings = errors[:10]
        task.last_status = "partial" if errors else "succeeded"
    except Exception as exc:
        log.exception("scheduled run failed")
        db.rollback()
        task = db.get(ScheduledTask, task.id)
        task.last_status = "failed"
        summary = {"error": f"{type(exc).__name__}: {exc}"[:500]}
        notify(db, db.get(User, task.user_id), "run_failed", f"Scheduled run \"{task.name}\" failed",
               "GreenHire will try again at the next scheduled time.", "/notifications?tab=schedules")
    task.last_run_at = now
    task.next_run_at = next_run(task, now, tz_of(db.get(User, task.user_id)))
    db.commit()
    return summary


def last_run(db: Session, task: ScheduledTask) -> AgentRun | None:
    return db.scalar(select(AgentRun).where(AgentRun.scheduled_task_id == task.id)
                     .order_by(AgentRun.started_at.desc()).limit(1))


# ---------------------------------------------------------------- tick (Celery beat calls this every 5 minutes)

def _lock(key: str, seconds: int) -> Redis | None:
    try:
        r = Redis.from_url(get_settings().redis_url, socket_timeout=2, socket_connect_timeout=2)
        return r if r.set(key, "1", nx=True, ex=seconds) else None
    except RedisError:
        return None


def tick(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    due = list(db.scalars(select(ScheduledTask).where(ScheduledTask.enabled.is_(True),
                                                      ScheduledTask.next_run_at <= now)
                          .order_by(ScheduledTask.next_run_at).limit(20)))
    ran = 0
    for task in due:
        if budget.expired(60):  # leave the rest for the next tick
            break
        r = _lock(f"sched:{task.id}", 3600)
        if r is None:  # another worker has it, or Redis is down
            continue
        try:
            run_task(db, task, now=now)
            ran += 1
        finally:
            try:
                r.delete(f"sched:{task.id}")
            except RedisError:
                pass
    return {"due": len(due), "ran": ran}


# ---------------------------------------------------------------- hourly alerts

def follow_up_alerts(db: Session, now: datetime) -> int:
    sent = 0
    for a in db.scalars(select(Application).where(Application.follow_up_at.is_not(None),
                                                  Application.follow_up_at <= now,
                                                  Application.stage.not_in(CLOSED_STAGES))):
        user = db.get(User, a.user_id)
        sent += bool(notify(db, user, "follow_up", f"Follow up on {a.job_title}, {a.company_name}",
                            "You planned to follow up today. Draft a short email from the application page if it helps.",
                            f"/applications/{a.id}", dedupe_key=f"follow_up:{a.id}:{a.follow_up_at.date().isoformat()}"))
    return sent


def deadline_alerts(db: Session, now: datetime) -> int:
    sent = 0
    rows = db.execute(select(Application, Job).join(Job, Job.id == Application.job_id).where(
        Application.stage.in_(OPEN_STAGES), Job.deadline_at.is_not(None), Job.deadline_at > now,
        Job.deadline_at <= now + timedelta(days=3))).all()
    for a, job in rows:
        days = max(0, (job.deadline_at - now).days)
        sent += bool(notify(db, db.get(User, a.user_id), "deadline",
                            f"{a.job_title} closes {'today' if days == 0 else f'in {days} day' + ('s' if days > 1 else '')}",
                            f"Deadline {job.deadline_at.date().isoformat()}, from the posting. You have not applied yet.",
                            f"/applications/{a.id}", dedupe_key=f"deadline:{a.id}"))
    return sent


def saved_search_filters(s: SavedSearch) -> dict:
    f = dict(s.filters or {})
    node = None
    if s.query and s.query.strip():
        try:
            node = parse(s.query)
        except QueryError:
            node = None
    return {"q_node": node, "categories": f.get("category", []), "arrangements": f.get("arrangement", []),
            "india": bool(f.get("india_eligible")), "sources": f.get("source", []),
            "posted_days": f.get("posted_within_days"), "salary_disclosed": bool(f.get("salary_disclosed")),
            "countries": [], "scopes": [], "levels": [], "employment": [], "statuses": []}


def new_for_search(db: Session, s: SavedSearch, since: datetime) -> list[Job]:
    stmt = apply_filters(select(Job).where(visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES),
                                           Job.discovered_at > since), saved_search_filters(s))
    return list(db.scalars(stmt.order_by(Job.discovered_at.desc()).limit(50)))


def saved_search_alerts(db: Session, now: datetime) -> int:
    sent = 0
    for s in db.scalars(select(SavedSearch).where(SavedSearch.alerts_enabled.is_(True))):
        jobs = new_for_search(db, s, s.last_alerted_at or s.created_at)
        if jobs:
            lines = [f"{j.title}, {j.company_name}" for j in jobs[:MAX_LISTED]]
            more = f"\nand {len(jobs) - MAX_LISTED} more" if len(jobs) > MAX_LISTED else ""
            notify(db, db.get(User, s.user_id), "saved_search",
                   f"{len(jobs)} new job{'s' if len(jobs) != 1 else ''} for \"{s.name}\"", "\n".join(lines) + more,
                   f"/jobs?saved={s.id}")
            sent += 1
        s.last_alerted_at = now
    return sent


def run_alerts(db: Session, trigger: str = "schedule", now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    with agent_run(db, "alerts", trigger, None, {}) as r:
        out = {"follow_ups": follow_up_alerts(db, now), "deadlines": deadline_alerts(db, now),
               "saved_searches": saved_search_alerts(db, now)}
        r.items_processed = sum(out.values())
        r.output_summary = out
    return out
