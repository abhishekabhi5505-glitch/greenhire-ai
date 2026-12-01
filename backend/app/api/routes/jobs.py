import uuid
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents import verification
from app.agents.assistant import load_profile
from app.agents.specialist import classify
from app.api.deps import current_user, require_admin
from app.core.rate_limit import hit
from app.db.session import SessionLocal, get_db
from app.integrations.catalog import SOURCES_BY_KEY
from app.models import CandidateProfile, Job, JobHistory, JobSource, JobVerification, User
from app.models.enums import EmploymentType, ExperienceLevel, RemoteScope, VerificationStatus, WorkArrangement
from app.services import discovery, ingest, matching
from app.services.audit import audit
from app.services.boolean_query import QueryError, parse, terms
from app.services.job_search import HIDDEN_STATUSES, search_page, summary
from app.services.visibility import visible_jobs

router = APIRouter(tags=["jobs"])


def _weights(user: User) -> dict:
    return (user.preferences.scoring_weights if user.preferences and user.preferences.scoring_weights
            else matching.DEFAULT_WEIGHTS)


def _profile(db: Session, user: User, profile_id: uuid.UUID | None = None) -> CandidateProfile | None:
    if profile_id is None and user.preferences and user.preferences.active_profile_id:
        profile_id = user.preferences.active_profile_id
    return load_profile(db, user, profile_id) or (load_profile(db, user, None) if profile_id else None)


def _source_info(src: JobSource | None) -> dict | None:
    if src is None:
        return None
    return {"key": src.key, "name": src.name, "homepage_url": src.homepage_url, "kind": src.kind.value,
            # Remote OK's terms require a followed link back; everything else is linked normally
            "follow_link": src.key == "remoteok"}


@router.get("/jobs")
def list_jobs(
    q: str | None = None,
    category: list[str] = Query(default=[]),
    arrangement: list[WorkArrangement] = Query(default=[]),
    remote_scope: list[RemoteScope] = Query(default=[]),
    india_eligible: bool = False,
    country: list[str] = Query(default=[]),
    source: list[str] = Query(default=[]),
    level: list[ExperienceLevel] = Query(default=[]),
    employment: list[EmploymentType] = Query(default=[]),
    posted_within_days: int | None = Query(default=None, ge=1, le=365),
    salary_disclosed: bool = False,
    status_: list[VerificationStatus] = Query(default=[], alias="status"),
    sort: Literal["newest", "relevance", "match"] = "newest",
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=20, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        node = parse(q) if q and q.strip() else None
    except QueryError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Search: {exc}") from exc
    f = {"q_node": node, "categories": category, "arrangements": arrangement, "scopes": remote_scope,
         "india": india_eligible, "countries": [c.upper()[:2] for c in country], "sources": source, "levels": level,
         "employment": employment, "posted_days": posted_within_days, "salary_disclosed": salary_disclosed,
         "statuses": status_}
    profile = _profile(db, user)
    match_ctx = None
    if sort == "match":
        if profile is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Sorting by match needs a profile. Create one first.")
        # Scores are stored per profile; bring every open job's score up to date, then sort by it.
        matching.ensure(db, profile, list(db.scalars(select(Job).where(visible_jobs(),
                        Job.verification_status.not_in(HIDDEN_STATUSES)))), _weights(user))
        db.commit()
        match_ctx = profile.id
    rows, total = search_page(db, f, sort, page, page_size, match_profile_id=match_ctx)
    scores = matching.ensure(db, profile, list(rows), _weights(user)) if profile else {}
    if scores:
        db.commit()
    srcs = {s.id: s for s in db.scalars(select(JobSource).where(JobSource.id.in_({r.source_id for r in rows})))}
    items = []
    for r in rows:
        item = summary(r)
        item["source"] = _source_info(srcs.get(r.source_id))
        item["description_excerpt"] = (r.description or "")[:280] or None
        item["discovered_at"] = r.discovered_at
        m = scores.get(r.id)
        item["match_score"] = None if m is None or m.overall_score < 0 else round(m.overall_score)
        items.append(item)
    return {"items": items, "total": total, "page": page, "page_size": page_size, "highlight": terms(node),
            "match_profile": {"id": str(profile.id), "label": profile.label} if profile else None}


@router.get("/jobs/facets")
def facets(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Counts over open, visible jobs, for filter labels."""
    base = select(Job).where(visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES)).subquery()
    cat = func.unnest(base.c.categories).label("k")
    categories = db.execute(select(cat, func.count()).select_from(base).group_by(cat).order_by(func.count().desc())).all()
    arr = db.execute(select(base.c.work_arrangement, func.count()).group_by(base.c.work_arrangement)).all()
    src = db.execute(select(JobSource.key, JobSource.name, func.count()).join(base, base.c.source_id == JobSource.id)
                     .group_by(JobSource.key, JobSource.name).order_by(func.count().desc())).all()
    india = db.scalar(select(func.count()).select_from(base).where(base.c.india_eligible.is_(True))) or 0
    total = db.scalar(select(func.count()).select_from(base)) or 0
    return {"total": total, "india_eligible": india,
            "categories": [{"key": k, "count": n} for k, n in categories],
            "arrangements": [{"key": (k.value if hasattr(k, "value") else k), "count": n} for k, n in arr],
            "sources": [{"key": k, "name": nm, "count": n} for k, nm, n in src]}


@router.get("/jobs/{job_id}")
def job_detail(job_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    job = db.scalar(select(Job).where(Job.id == job_id, visible_jobs()))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    src = db.get(JobSource, job.source_id)
    tags = classify(job.title, job.description)
    history = db.scalars(select(JobHistory).where(JobHistory.job_id == job.id)
                         .order_by(JobHistory.changed_at.desc()).limit(20)).all()
    dupes = db.execute(select(Job.id, Job.source_url, JobSource.name).join(JobSource, JobSource.id == Job.source_id)
                       .where(Job.duplicate_of_id == job.id)).all()
    out = summary(job)
    out.update({
        "description": job.description, "source": _source_info(src),
        "terms_notes": src.terms_notes if src else None, "employment_type": job.employment_type.value,
        "experience_min_years": job.experience_min_years, "eligible_countries": job.eligible_countries,
        "eligible_regions": job.eligible_regions, "country_codes": job.country_codes,
        "relevance_score": job.relevance_score, "category_evidence": tags["evidence"],
        "discovered_at": job.discovered_at, "last_checked_at": job.last_checked_at,
        "company_logo_url": job.company_logo_url,
        "history": [{"changed_at": h.changed_at, "type": h.change_type, "fields": sorted(h.changes)} for h in history],
        "also_listed_on": [{"source": n, "url": u} for _, u, n in dupes],
        "verifications": [_verification(v) for v in db.scalars(
            select(JobVerification).where(JobVerification.job_id == job.id)
            .order_by(JobVerification.checked_at.desc()).limit(5))],
    })
    return out


def _verification(v: JobVerification) -> dict:
    return {"checked_at": v.checked_at, "method": v.method, "result_status": v.result_status.value,
            "http_status": v.http_status, "reason": (v.evidence or {}).get("reason"),
            "snippet": (v.evidence or {}).get("snippet"), "deadline": (v.evidence or {}).get("deadline"),
            "suspicious_flags": v.suspicious_flags, "error": v.error}


@router.post("/jobs/{job_id}/verify")
def verify_job(job_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    """Check now whether this job is still open. One polite request to the job page at most."""
    hit(f"verify:{user.id}", 20, 3600)
    job = db.scalar(select(Job).where(Job.id == job_id, visible_jobs()))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    out = verification.run(db, "user", user.id, job_ids=[job.id])
    v = db.scalar(select(JobVerification).where(JobVerification.job_id == job.id)
                  .order_by(JobVerification.checked_at.desc()).limit(1))
    db.commit()
    return {"verification_status": job.verification_status.value, "verification": _verification(v),
            "run_id": out["run_id"]}


@router.get("/jobs/{job_id}/match")
def job_match(job_id: uuid.UUID, profile_id: uuid.UUID | None = None, user: User = Depends(current_user),
              db: Session = Depends(get_db)) -> dict:
    job = db.scalar(select(Job).where(Job.id == job_id, visible_jobs()))
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    profile = _profile(db, user, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Create a profile first")
    m = matching.ensure(db, profile, [job], _weights(user))[job.id]
    db.commit()
    return {**matching.as_dict(m), "profile": {"id": str(profile.id), "label": profile.label}}


# ---------------------------------------------------------------- verification and dedupe (admin)

class VerifyRunIn(BaseModel):
    limit: int = 50


def _verify_in_background(limit: int, user_id):
    with SessionLocal() as db:
        verification.run(db, "manual", user_id, limit=limit)
        db.commit()


@router.post("/verification/run", status_code=202)
def run_verification(body: VerifyRunIn, background: BackgroundTasks, request: Request,
                     admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    limit = max(1, min(body.limit, 500))
    audit(db, "verification.started", admin.id, request, entity_type="verification", limit=limit)
    db.commit()
    background.add_task(_verify_in_background, limit, admin.id)
    return {"started": True, "limit": limit,
            "note": "Checks jobs not checked in the last 3 days, oldest first. Progress appears in agent runs."}


@router.post("/dedupe/run")
def run_dedupe(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    out = ingest.dedupe_existing(db)
    audit(db, "dedupe.run", admin.id, request, entity_type="job", **out)
    db.commit()
    return out


# ---------------------------------------------------------------- discovery (admin)

class DiscoveryIn(BaseModel):
    sources: list[str] = []
    force: bool = False


def _run_in_background(keys: list[str], force: bool, user_id):
    with SessionLocal() as db:
        if keys:
            for k in keys:
                try:
                    discovery.run_source(db, k, "manual", user_id, force)
                except discovery.SourceUnavailable:
                    pass
        else:
            discovery.run_all(db, "manual", user_id, force)


@router.post("/discovery/run", status_code=202)
def run_discovery(body: DiscoveryIn, background: BackgroundTasks, request: Request,
                  admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    unknown = [k for k in body.sources if k not in SOURCES_BY_KEY]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown source(s): {', '.join(unknown)}")
    audit(db, "discovery.started", admin.id, request, entity_type="discovery", sources=body.sources or "all",
          force=body.force)
    db.commit()
    background.add_task(_run_in_background, body.sources, body.force, admin.id)
    return {"started": True, "sources": body.sources or "all enabled",
            "note": "Runs in the background. Progress appears in agent runs (agent=discovery)."}
