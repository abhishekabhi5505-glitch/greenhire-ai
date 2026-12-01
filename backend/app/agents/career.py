"""Career Intelligence agent: compares a profile with the jobs actually stored in GreenHire.

Every number comes from the jobs table. With no jobs it says so instead of guessing at the market.
"""
from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.agents.taxonomy import TERMS_BY_NAME, normalize_skill
from app.models import CandidateProfile, Job
from app.services.job_search import open_jobs

# Search terms worth trying for each sector. Labelled in the UI as suggestions, not as jobs.
ROLE_HINTS: dict[str, list[str]] = {
    "carbon": ["Carbon Project Analyst", "Carbon Project Coordinator", "Carbon Markets Analyst"],
    "mrv": ["MRV Analyst", "MRV Specialist", "dMRV Data Analyst"],
    "agriculture": ["Soil Carbon Program Associate", "Regenerative Agriculture Specialist", "Agri Carbon Field Lead"],
    "carbon_accounting": ["GHG Accounting Analyst", "Carbon Accounting Associate"],
    "esg": ["ESG Analyst", "ESG Reporting Associate", "BRSR Analyst"],
    "sustainability": ["Sustainability Analyst", "Sustainability Associate"],
    "cdr": ["CDR Project Analyst", "Carbon Removal Associate"],
    "nbs": ["Nature-based Solutions Analyst", "Forestry Carbon Analyst"],
    "biochar": ["Biochar Project Coordinator"],
    "climate_finance": ["Climate Finance Analyst"],
    "lca": ["LCA Analyst"],
}


def profile_skills(p: CandidateProfile) -> dict[str, str]:
    """normalized name -> display name"""
    return {normalize_skill(ps.skill.name): ps.skill.name for ps in p.skills}


def profile_sectors(p: CandidateProfile) -> list[str]:
    counts: Counter[str] = Counter()
    for ps in p.skills:
        if (t := TERMS_BY_NAME.get(ps.skill.name)):
            counts.update(t.sectors)
    return [s for s, _ in counts.most_common()]


def _example(job: Job) -> dict:
    return {"id": str(job.id), "title": job.title, "company": job.company_name, "url": job.apply_url or job.source_url}


def skill_gaps(db: Session, p: CandidateProfile, limit: int = 10, sample: int = 500) -> dict:
    sectors = profile_sectors(p)
    stmt = select(Job).where(open_jobs())
    if sectors:
        stmt = stmt.where(Job.categories.overlap(sectors))
    jobs = list(db.scalars(stmt.order_by(Job.posted_at.desc().nulls_last()).limit(sample)))
    have = profile_skills(p)
    demand: Counter[str] = Counter()
    display: dict[str, str] = {}
    examples: dict[str, list[dict]] = {}
    for job in jobs:
        for s in set(job.skills or []):
            key = normalize_skill(s)
            demand[key] += 1
            display.setdefault(key, s)
            if len(examples.setdefault(key, [])) < 3:
                examples[key].append(_example(job))
    n = len(jobs)

    def row(k):
        return {"skill": display[k], "jobs": demand[k], "share": round(demand[k] / n, 2), "examples": examples[k]}

    gaps = [row(k) for k, _ in demand.most_common() if k not in have][:limit]
    strengths = [row(k) for k, _ in demand.most_common() if k in have][:limit]
    if n == 0:
        note = ("There are no open jobs in GreenHire yet for your sectors, so skill gaps can't be measured. "
                "They will appear once job sources are connected and have run.")
    else:
        note = f"Based on {n} open job(s) in GreenHire{' in your sectors' if sectors else ''}."
    return {"profile_id": str(p.id), "jobs_considered": n, "sectors": sectors, "gaps": gaps, "strengths": strengths,
            "role_search_suggestions": sorted({r for s in sectors[:4] for r in ROLE_HINTS.get(s, [])}), "note": note}


def run_skill_gaps(db: Session, p: CandidateProfile, user_id, trigger: str = "api") -> dict:
    with agent_run(db, "career_intelligence", trigger, user_id, {"profile_id": str(p.id)}) as r:
        out = skill_gaps(db, p)
        r.items_processed = out["jobs_considered"]
        r.output_summary = {"gaps": [g["skill"] for g in out["gaps"]], "jobs_considered": out["jobs_considered"]}
        if not out["jobs_considered"]:
            r.warnings = ["No jobs in the database to compare against"]
    return out
