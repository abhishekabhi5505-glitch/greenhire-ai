"""Dashboard numbers. Every figure is a COUNT over real rows; nothing is hardcoded or estimated."""
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import Date, cast, distinct, func, literal_column, select
from sqlalchemy.orm import Session

from app.models import Application, CandidateProfile, Job, JobMatch, JobSource, SavedJob
from app.models.enums import ApplicationStage, VerificationStatus, WorkArrangement
from app.services.visibility import visible_jobs

HIGH_MATCH = 80
INTERVIEW_STAGES = (ApplicationStage.interview_scheduled, ApplicationStage.interview_completed)
SUBMITTED_STAGES = (ApplicationStage.applied, ApplicationStage.recruiter_contacted, ApplicationStage.assessment,
                    *INTERVIEW_STAGES, ApplicationStage.offer_received, ApplicationStage.rejected)


def _count(db: Session, *where) -> int:
    return db.scalar(select(func.count()).select_from(Job).where(visible_jobs(), *where)) or 0


def overview(db: Session, user_id: uuid.UUID) -> dict:
    now = datetime.now(UTC)
    start_today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    open_statuses = (VerificationStatus.verified_open, VerificationStatus.closing_soon)

    by_arr = dict(db.execute(select(Job.work_arrangement, func.count()).where(visible_jobs())
                             .group_by(Job.work_arrangement)).all())
    profile_ids = select(CandidateProfile.id).where(CandidateProfile.user_id == user_id)
    high_match = db.scalar(
        select(func.count(distinct(JobMatch.job_id))).join(Job, Job.id == JobMatch.job_id)
        .where(JobMatch.profile_id.in_(profile_ids), JobMatch.overall_score >= HIGH_MATCH, visible_jobs(),
               Job.verification_status.notin_((VerificationStatus.expired, VerificationStatus.removed)))) or 0
    stages = dict(db.execute(select(Application.stage, func.count()).where(Application.user_id == user_id)
                             .group_by(Application.stage)).all())
    return {
        "jobs": {
            "total": _count(db),
            "new_today": _count(db, Job.discovered_at >= start_today),
            "new_this_week": _count(db, Job.discovered_at >= now - timedelta(days=7)),
            "verified_open": _count(db, Job.verification_status.in_(open_statuses)),
            "remote": by_arr.get(WorkArrangement.remote, 0),
            "hybrid": by_arr.get(WorkArrangement.hybrid, 0),
            "onsite": by_arr.get(WorkArrangement.onsite, 0) + by_arr.get(WorkArrangement.field_based, 0),
            "high_match": high_match,
        },
        "me": {
            "saved_jobs": db.scalar(select(func.count()).select_from(SavedJob).where(SavedJob.user_id == user_id)) or 0,
            "applications_submitted": sum(stages.get(s, 0) for s in SUBMITTED_STAGES),
            "interviews": sum(stages.get(s, 0) for s in INTERVIEW_STAGES),
            "rejections": stages.get(ApplicationStage.rejected, 0),
            "offers": stages.get(ApplicationStage.offer_received, 0),
        },
        "high_match_threshold": HIGH_MATCH,
        "generated_at": now,
    }


BREAKDOWNS = ("country", "industry", "arrangement", "source", "experience", "posted", "application_status")


def breakdown(db: Session, user_id: uuid.UUID, by: str, limit: int = 12) -> list[dict]:
    if by == "application_status":
        rows = db.execute(select(Application.stage, func.count()).where(Application.user_id == user_id)
                          .group_by(Application.stage)).all()
        counts = {s: c for s, c in rows}
        return [{"key": s.value, "count": counts.get(s, 0)} for s in ApplicationStage]

    if by == "posted":
        # Last 30 days by publication date, falling back to discovery date when the source gives none
        day = cast(func.coalesce(Job.posted_at, Job.discovered_at), Date)
        since = (datetime.now(UTC) - timedelta(days=29)).date()
        rows = dict(db.execute(select(day, func.count()).where(visible_jobs(), day >= since).group_by(day)).all())
        return [{"key": (since + timedelta(days=i)).isoformat(), "count": rows.get(since + timedelta(days=i), 0)}
                for i in range(30)]

    if by == "country":
        code = func.unnest(Job.country_codes).label("k")
        sub = select(code).where(visible_jobs()).subquery()
        q = select(sub.c.k, func.count()).group_by(sub.c.k)
    elif by == "industry":
        cat = func.unnest(Job.categories).label("k")
        sub = select(cat).where(visible_jobs()).subquery()
        q = select(sub.c.k, func.count()).group_by(sub.c.k)
    elif by == "arrangement":
        q = select(Job.work_arrangement, func.count()).where(visible_jobs()).group_by(Job.work_arrangement)
    elif by == "experience":
        q = select(Job.experience_level, func.count()).where(visible_jobs()).group_by(Job.experience_level)
    elif by == "source":
        q = (select(JobSource.name, func.count()).select_from(Job).join(JobSource, JobSource.id == Job.source_id)
             .where(visible_jobs()).group_by(JobSource.name))
    else:
        raise ValueError(by)

    rows = db.execute(q.order_by(literal_column("2").desc())).all()
    out = [{"key": getattr(k, "value", k), "count": c} for k, c in rows if k is not None]
    if len(out) > limit:
        other = sum(r["count"] for r in out[limit - 1:])
        out = out[: limit - 1] + [{"key": "other", "count": other}]
    return out
