"""Search over jobs stored in GreenHire. Shared by the assistant now and the jobs pages in Phase 6."""
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import Job
from app.models.enums import VerificationStatus, WorkArrangement
from app.services.visibility import visible_jobs

HIDDEN_STATUSES = (VerificationStatus.expired, VerificationStatus.removed)
DOC = func.to_tsvector("english", func.coalesce(Job.title, "") + " " + func.coalesce(Job.company_name, "") + " "
                        + func.coalesce(Job.description, ""))


def open_jobs():
    return and_(visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES))


def apply_filters(stmt, f: dict):
    """f keys: q_node, categories, arrangements, scopes, india, countries, sources, levels, employment,
    posted_days, salary_disclosed, statuses."""
    from datetime import UTC, datetime, timedelta

    from app.models import JobSource
    from app.services.boolean_query import to_tsquery
    if f.get("q_node") is not None:
        stmt = stmt.where(DOC.op("@@")(to_tsquery(f["q_node"])))
    if f.get("categories"):
        stmt = stmt.where(Job.categories.overlap(f["categories"]))
    if f.get("arrangements"):
        stmt = stmt.where(Job.work_arrangement.in_(f["arrangements"]))
    if f.get("scopes"):
        stmt = stmt.where(Job.remote_scope.in_(f["scopes"]))
    if f.get("india"):
        stmt = stmt.where(Job.india_eligible.is_(True))
    if f.get("countries"):
        stmt = stmt.where(or_(Job.country_codes.overlap(f["countries"]), Job.eligible_countries.overlap(f["countries"])))
    if f.get("sources"):
        stmt = stmt.where(Job.source_id.in_(select(JobSource.id).where(JobSource.key.in_(f["sources"]))))
    if f.get("levels"):
        stmt = stmt.where(Job.experience_level.in_(f["levels"]))
    if f.get("employment"):
        stmt = stmt.where(Job.employment_type.in_(f["employment"]))
    if f.get("posted_days"):
        since = datetime.now(UTC) - timedelta(days=f["posted_days"])
        stmt = stmt.where(func.coalesce(Job.posted_at, Job.discovered_at) >= since)
    if f.get("salary_disclosed"):
        stmt = stmt.where(Job.salary_source == "disclosed")
    if f.get("statuses"):
        stmt = stmt.where(Job.verification_status.in_(f["statuses"]))
    return stmt


def search_page(db: Session, f: dict, sort: str = "newest", page: int = 1, page_size: int = 20,
                match_profile_id=None):
    from app.services.boolean_query import to_tsquery
    base = select(Job).where(visible_jobs())
    if not f.get("statuses"):
        base = base.where(Job.verification_status.not_in(HIDDEN_STATUSES))
    stmt = apply_filters(base, f)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    newest = [func.coalesce(Job.posted_at, Job.discovered_at).desc(), Job.id]
    if sort == "relevance" and f.get("q_node") is not None:
        order = [func.ts_rank(DOC, to_tsquery(f["q_node"])).desc(), *newest]
    elif sort == "relevance":
        order = [Job.relevance_score.desc().nulls_last(), *newest]
    elif sort == "match" and match_profile_id is not None:
        from app.models import JobMatch
        stmt = stmt.outerjoin(JobMatch, (JobMatch.job_id == Job.id) & (JobMatch.profile_id == match_profile_id))
        order = [JobMatch.overall_score.desc().nulls_last(), *newest]
    else:
        order = newest
    rows = db.scalars(stmt.order_by(*order).offset((page - 1) * page_size).limit(page_size)).all()
    return rows, total


def search(db: Session, q: str | None = None, categories: list[str] | None = None, remote_only: bool = False,
           india_eligible: bool = False, limit: int = 10) -> tuple[list[Job], int]:
    stmt = select(Job).where(open_jobs())
    if q and q.strip():
        tsq = func.websearch_to_tsquery("english", q.strip())
        stmt = stmt.where(or_(DOC.op("@@")(tsq), Job.title.ilike(f"%{q.strip()[:100]}%")))
        order = [func.ts_rank(DOC, tsq).desc(), Job.posted_at.desc().nulls_last()]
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
