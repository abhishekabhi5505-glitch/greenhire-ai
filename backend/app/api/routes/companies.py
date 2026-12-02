"""Companies, Potential Employers and recruiter contacts (Phase 8)."""
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agents import company_research, recruiters
from app.api.deps import current_user, require_admin
from app.api.routes.jobs import _profile, _weights
from app.db.session import SessionLocal, get_db
from app.models import Company, Recruiter, User
from app.services import companies as svc
from app.services.audit import audit
from app.services.job_search import summary

router = APIRouter(tags=["companies"])


def _facts(c: Company) -> list[dict]:
    """Researched facts with the page each came from. Facts without a source are not listed."""
    r = c.research or {}
    out = []
    if c.website:
        out.append({"field": "Website", "value": c.website, "source": r.get("website_source"),
                    "verified": bool(r.get("website_verified"))})
    if c.description and r.get("description_source"):
        out.append({"field": "Description", "value": c.description, "source": r["description_source"], "verified": True})
    if c.careers_url and r.get("careers_source"):
        out.append({"field": "Careers page", "value": c.careers_url, "source": r["careers_source"], "verified": True})
    if c.linkedin_url and r.get("linkedin_source"):
        out.append({"field": "LinkedIn page", "value": c.linkedin_url, "source": r["linkedin_source"], "verified": True})
    if c.ats_type and r.get("ats_source"):
        out.append({"field": "Job board", "value": f"{c.ats_type.capitalize()}: {c.ats_slug}", "source": r["ats_source"],
                    "verified": True})
    return out


def _recruiter(r: Recruiter, company: Company | None = None) -> dict:
    return {"id": str(r.id), "name": r.name, "designation": r.designation, "work_email": r.work_email,
            "linkedin_url": r.linkedin_url, "source_url": r.source_url, "verification": r.verification.value,
            "last_seen_at": r.last_seen_at, "notes": r.notes,
            "company": {"id": str(company.id), "name": company.name} if company else None}


@router.get("/companies")
def list_companies(q: str | None = None, category: list[str] = Query(default=[]), hiring: bool = False,
                   watch_list: bool = False, page: int = Query(default=1, ge=1, le=200),
                   page_size: int = Query(default=30, ge=1, le=100),
                   user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    stmt = select(Company)
    if q and q.strip():
        stmt = stmt.where(Company.name.ilike(f"%{q.strip()[:100]}%"))
    if watch_list:
        stmt = stmt.where(Company.is_seed.is_(True))
    rows = db.scalars(stmt.order_by(Company.is_seed.desc(), Company.name)).all()
    jobs = svc.open_jobs_by_company(db, [c.id for c in rows])
    items = [svc.company_summary(c, jobs.get(c.id, [])) for c in rows]
    if category:
        items = [i for i in items if set(category) & set(i["categories"])]
    if hiring:
        items = [i for i in items if i["open_jobs"]]
    items.sort(key=lambda i: (-i["open_jobs"], not i["is_watch_list"], i["name"]))
    total = len(items)
    return {"items": items[(page - 1) * page_size: page * page_size], "total": total, "page": page,
            "page_size": page_size}


@router.get("/companies/potential")
def potential(profile_id: uuid.UUID | None = None, limit: int = Query(default=30, ge=1, le=200),
              user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    profile = _profile(db, user, profile_id)
    if profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Create a profile first")
    items = svc.potential_employers(db, profile, _weights(user), limit=limit)
    db.commit()
    return {"profile": {"id": str(profile.id), "label": profile.label}, "items": items,
            "note": "Ranked by how your sectors fit the organisation, your best match among its open roles, and how "
                    "many relevant roles it has. Organisations with no open roles are included."}


@router.get("/companies/{company_id}")
def company_detail(company_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    c = db.get(Company, company_id)
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    jobs = svc.open_jobs_by_company(db, [c.id]).get(c.id, [])
    recs = db.scalars(select(Recruiter).where(Recruiter.company_id == c.id).order_by(Recruiter.name)).all()
    return {**svc.company_summary(c, jobs), "description": c.description if (c.research or {}).get("description_source") else None,
            "facts": _facts(c), "research_errors": (c.research or {}).get("errors", []),
            "jobs": [summary(j) for j in sorted(jobs, key=lambda j: j.discovered_at, reverse=True)[:50]],
            "recruiters": [_recruiter(r) for r in recs]}


@router.get("/recruiters")
def list_recruiters(q: str | None = None, page: int = Query(default=1, ge=1, le=200),
                    page_size: int = Query(default=50, ge=1, le=100),
                    user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict:
    stmt = select(Recruiter, Company).join(Company, Company.id == Recruiter.company_id)
    if q and q.strip():
        like = f"%{q.strip()[:100]}%"
        stmt = stmt.where(or_(Recruiter.name.ilike(like), Company.name.ilike(like), Recruiter.designation.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(stmt.order_by(Company.name, Recruiter.name).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_recruiter(r, c) for r, c in rows], "total": total, "page": page, "page_size": page_size,
            "note": "Only contacts that employers published themselves, each with the page it came from. "
                    "GreenHire never guesses emails or LinkedIn profiles, and never contacts anyone for you."}


# ---------------------------------------------------------------- admin runs

class ResearchIn(BaseModel):
    limit: int = 30


def _research_in_background(limit: int, user_id):
    with SessionLocal() as db:
        company_research.run(db, "manual", user_id, limit=limit)
        db.commit()


@router.post("/companies/sync")
def sync_companies(request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    """Add the watch list, link stored jobs to companies and read contacts from postings."""
    out = {**svc.sync_seed(db), **svc.link_jobs(db), **recruiters.from_jobs(db)}
    audit(db, "companies.synced", admin.id, request, entity_type="company", **out)
    db.commit()
    return out


@router.post("/companies/research/run", status_code=202)
def run_research(body: ResearchIn, background: BackgroundTasks, request: Request,
                 admin: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    limit = max(1, min(body.limit, 200))
    audit(db, "companies.research_started", admin.id, request, entity_type="company", limit=limit)
    db.commit()
    background.add_task(_research_in_background, limit, admin.id)
    return {"started": True, "limit": limit,
            "note": "Checks websites and looks for careers pages and job boards, least recently researched first."}


@router.post("/companies/{company_id}/research")
def research_one(company_id: uuid.UUID, request: Request, admin: User = Depends(require_admin),
                 db: Session = Depends(get_db)) -> dict:
    if db.get(Company, company_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Company not found")
    out = company_research.run(db, "manual", admin.id, company_ids=[company_id])
    audit(db, "companies.researched", admin.id, request, entity_type="company", entity_id=str(company_id))
    db.commit()
    return out["results"][0]
