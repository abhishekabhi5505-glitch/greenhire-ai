"""Search over jobs stored in GreenHire. Shared by the assistant now and the jobs pages in Phase 6."""
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import Job
from app.models.enums import VerificationStatus, WorkArrangement
from app.services.visibility import visible_jobs

HIDDEN_STATUSES = (VerificationStatus.expired, VerificationStatus.removed)
_DOC = func.to_tsvector("english", func.coalesce(Job.title, "") + " " + func.coalesce(Job.company_name, "") + " "
                        + func.coalesce(Job.description, ""))


def open_jobs():
    return and_(visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES))


def search(db: Session, q: str | None = None, categories: list[str] | None = None, remote_only: bool = False,
           india_eligible: bool = False, limit: int = 10) -> tuple[list[Job], int]:
    stmt = select(Job).where(open_jobs())
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        stmt = stmt.where(or_(_DOC.op("@@")(tsq), Job.title.ilike(f"%{q.strip()[:100]}%")))
        order = [func.ts_rank(_DOC, tsq).desc(), Job.posted_at.desc().nulls_last()]
    else:
        order = [Job.posted_at.desc().nulls_last(), Job.discovered_at.desc()]
    if categories:
        stmt = stmt.where(Job.categories.overlap(categories))
    if remote_only:
        stmt = stmt.where(Job.work_arrangement == WorkArrangement.remote)
    if india_eligible:
        stmt = stmt.where(Job.india_eligible.is_(True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    return list(db.scalars(stmt.order_by(*order).limit(max(1, min(limit, 25))))), total


def summary(job: Job) -> dict:
    """What the assistant and API may say about a job. Missing values are stated as missing, never filled in."""
    salary = "Not disclosed"
    if job.salary_min or job.salary_max:
        lo, hi = job.salary_min, job.salary_max
        rng = f"{lo:,.0f} to {hi:,.0f}" if lo and hi and lo != hi else f"{(lo or hi):,.0f}"
        salary = f"{rng} {job.salary_currency or ''} per {job.salary_period.value}".replace("  ", " ")
        if job.salary_source.value == "estimated":
            salary += " (estimate, not from the posting)"
    return {
        "id": str(job.id), "title": job.title, "company": job.company_name, "url": job.apply_url or job.source_url,
        "source_url": job.source_url, "location": job.location_raw or "Not stated",
        "work_arrangement": job.work_arrangement.value, "remote_scope": job.remote_scope.value,
        "india_eligible": {True: "yes", False: "no", None: "unclear"}[job.india_eligible],
        "eligibility_evidence": job.eligibility_evidence, "categories": job.categories, "skills": job.skills[:20],
        "experience_level": job.experience_level.value, "salary": salary,
        "posted_at": job.posted_at.date().isoformat() if job.posted_at else "Not stated",
        "deadline": job.deadline_at.date().isoformat() if job.deadline_at else "Not stated",
        "verification_status": job.verification_status.value,
    }
