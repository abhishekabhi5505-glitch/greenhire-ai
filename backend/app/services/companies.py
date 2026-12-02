"""Company database: the watch list, employers found in job listings, and the Potential Employers ranking.

Nothing here describes a company from memory. A company row starts as a name (from the watch list or a job
listing) plus GreenHire's own sector tags. Websites, descriptions, careers pages and job boards are added by
the research agent with the page each fact came from.
"""
from collections import Counter, defaultdict
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.ats_boards import BOARDS
from app.integrations.watch_list import WATCH_LIST
from app.models import CandidateProfile, Company, Job, JobMatch, JobSource
from app.services.ingest import normalize_company
from app.services.job_search import HIDDEN_STATUSES
from app.services.visibility import visible_jobs


def domain_of(url: str | None) -> str | None:
    host = (urlsplit(url).hostname or "").lower() if url else ""
    return host.removeprefix("www.") or None


def get_or_create(db: Session, name: str, via: str) -> Company | None:
    key = normalize_company(name)
    if not key or key in ("not stated", "confidential", "unknown"):
        return None
    c = db.scalar(select(Company).where(Company.normalized_name == key))
    if c is None:
        c = Company(name=name.strip()[:300], normalized_name=key, discovered_via=via[:60], categories=[], research={})
        db.add(c)
        db.flush()
    return c


def sync_seed(db: Session) -> dict:
    """Add the watch list and the verified employer boards. Safe to run repeatedly; never overwrites research."""
    added = 0
    for item in WATCH_LIST:
        c = db.scalar(select(Company).where(Company.normalized_name == normalize_company(item["name"])))
        if c is None:
            c = get_or_create(db, item["name"], "watch list")
            added += 1
        c.is_seed = True
        c.categories = sorted(set(c.categories or []) | set(item["categories"]))
        if item.get("website") and not c.website:
            c.website = item["website"]
            c.domain = domain_of(item["website"])
            c.research = {**(c.research or {}), "website_verified": False,
                          "website_source": "GreenHire watch list (not checked yet)"}
    for b in BOARDS:
        c = get_or_create(db, b["company"], "employer job board")
        if c is None:
            continue
        if b.get("sector"):
            c.categories = sorted(set(c.categories or []) | {b["sector"]})
        if not c.ats_type:
            c.ats_type, c.ats_slug = b["ats"], b["slug"]
            c.research = {**(c.research or {}),
                          "ats_source": f"{b['ats'].capitalize()} public job board API, checked 2026-12-01"}
    db.flush()
    return {"watch_list": len(WATCH_LIST), "added": added}


def link_jobs(db: Session) -> dict:
    """Attach jobs to companies, creating a company for each new employer seen in a listing."""
    linked = 0
    sources = {s.id: s.name for s in db.scalars(select(JobSource))}
    for job in db.scalars(select(Job).where(Job.company_id.is_(None))).all():
        c = get_or_create(db, job.company_name, f"job listing on {sources.get(job.source_id, 'a source')}")
        if c is not None:
            job.company_id = c.id
            linked += 1
    db.flush()
    return {"jobs_linked": linked}


def open_jobs_by_company(db: Session, company_ids: list | None = None) -> dict:
    q = select(Job).where(visible_jobs(), Job.verification_status.not_in(HIDDEN_STATUSES), Job.company_id.is_not(None))
    if company_ids is not None:
        q = q.where(Job.company_id.in_(company_ids))
    out: dict = defaultdict(list)
    for j in db.scalars(q):
        out[j.company_id].append(j)
    return out


def hiring_categories(jobs: list[Job]) -> list[str]:
    counts = Counter(c for j in jobs for c in j.categories or [])
    return [c for c, _ in counts.most_common(5)]


def company_summary(c: Company, jobs: list[Job]) -> dict:
    r = c.research or {}
    return {
        "id": str(c.id), "name": c.name, "org_type": c.org_type, "country": c.country or "Not stated",
        "categories": sorted(set(c.categories or []) | set(hiring_categories(jobs))),
        "website": c.website, "website_verified": bool(r.get("website_verified")),
        "careers_url": c.careers_url, "linkedin_url": c.linkedin_url,
        "ats": {"type": c.ats_type, "slug": c.ats_slug} if c.ats_type else None,
        "open_jobs": len(jobs), "india_eligible_jobs": sum(1 for j in jobs if j.india_eligible is True),
        "is_watch_list": c.is_seed, "discovered_via": c.discovered_via, "last_researched_at": c.last_researched_at,
    }


def potential_employers(db: Session, profile: CandidateProfile, weights: dict, limit: int = 30) -> list[dict]:
    """Organisations where the profile's background fits, with or without open roles, and why."""
    from app.services import matching
    mine = matching._profile_sectors(profile)
    if not mine:
        return []
    top = set(mine[:3])
    by_company = open_jobs_by_company(db)
    all_open = [j for js in by_company.values() for j in js]
    scores = matching.ensure(db, profile, all_open, weights) if all_open else {}
    out = []
    for c in db.scalars(select(Company)):
        jobs = by_company.get(c.id, [])
        cats = set(c.categories or []) | set(hiring_categories(jobs))
        overlap = [x for x in mine if x in cats]
        if not overlap:
            continue
        sector_fit = 100 if top & cats else 60
        best = None
        for j in jobs:
            m: JobMatch | None = scores.get(j.id)
            if m is not None and m.overall_score >= 0 and (best is None or m.overall_score > best[0]):
                best = (round(m.overall_score), j)
        india = sum(1 for j in jobs if j.india_eligible is True)
        rank = 0.35 * sector_fit + 0.45 * (best[0] if best else 0) + 0.2 * min(100, 25 * len(jobs))
        names = ", ".join(matching.SECTOR_NAME.get(x, x) for x in overlap[:3])
        reasons = [f"Works in {names}, which matches your profile"]
        if jobs:
            reasons.append(f"{len(jobs)} open role{'s' if len(jobs) != 1 else ''} in GreenHire"
                           + (f", {india} open to India" if india else ""))
            if best:
                reasons.append(f"Best match {best[0]} for \"{best[1].title}\"")
            action = "Apply to the open role that fits best, then follow up with the team."
        else:
            reasons.append("No open roles found right now")
            action = ("Reach out proactively through their careers page" if c.careers_url else
                      "Reach out proactively. GreenHire has not found their careers page yet") + \
                     ", and set an alert so new roles reach you."
        out.append({**company_summary(c, jobs), "rank": round(rank), "reasons": reasons, "suggested_action": action,
                    "best_job": {"id": str(best[1].id), "title": best[1].title, "score": best[0]} if best else None})
    out.sort(key=lambda x: (-x["rank"], x["name"]))
    db.flush()
    # Hiring organisations outrank quiet ones, so quiet ones get their own share of the list.
    hiring = [x for x in out if x["open_jobs"]][:limit]
    quiet = [x for x in out if not x["open_jobs"]][:max(5, limit // 2)]
    return hiring + quiet


def touch(c: Company) -> None:
    c.last_researched_at = datetime.now(UTC)
