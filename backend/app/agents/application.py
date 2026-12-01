"""Application Assistant: a fit check for one job against one profile, before you apply.

It lists what matches, what is missing and what to confirm. It never writes documents (that is the toolkit,
Phase 9) and never submits anything.
"""
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.agents.career import profile_skills
from app.agents.runtime import agent_run
from app.agents.taxonomy import find_terms, normalize_skill
from app.models import CandidateProfile, Job
from app.services.job_search import summary


def job_fit(p: CandidateProfile, job: Job) -> dict:
    have = profile_skills(p)
    wanted = {normalize_skill(s): s for s in job.skills or []}
    for name in find_terms(f"{job.title}\n{job.description or ''}"):
        wanted.setdefault(normalize_skill(name), name)
    matched = sorted(wanted[k] for k in wanted if k in have)
    missing = sorted(wanted[k] for k in wanted if k not in have)

    checks: list[dict] = []

    def add(status: str, item: str, detail: str):
        checks.append({"status": status, "item": item, "detail": detail})

    if job.india_eligible is True:
        add("ok", "Open to candidates in India", job.eligibility_evidence or "")
    elif job.india_eligible is False:
        add("warn", "May not be open to candidates in India", job.eligibility_evidence or "Restricted location")
    else:
        add("info", "Location eligibility unclear", job.eligibility_evidence or "The posting does not say. Check it.")
    if wanted:
        add("ok" if len(matched) >= len(missing) else "warn", f"Skills: {len(matched)} of {len(wanted)} found in your profile",
            ("Missing: " + ", ".join(missing[:8])) if missing else "Every skill named in the posting is in your profile")
    else:
        add("info", "Skills", "The posting does not name skills GreenHire recognises. Read it directly.")
    if job.experience_min_years is not None:
        yrs = p.years_experience
        if yrs is None:
            add("info", f"Asks for {job.experience_min_years:g}+ years", "Your profile has no years of experience set")
        else:
            add("ok" if yrs >= job.experience_min_years else "warn", f"Asks for {job.experience_min_years:g}+ years",
                f"Your profile says {yrs:g}")
    if not (job.salary_min or job.salary_max):
        add("info", "Salary not disclosed", "Nothing is estimated here. Ask the recruiter if it matters.")
    if job.deadline_at:
        days = (job.deadline_at - datetime.now(UTC)).days
        add("warn" if days <= 3 else "info", "Deadline", f"{job.deadline_at.date().isoformat()} ({max(days, 0)} days left)")
    if job.verification_status.value != "verified_open":
        add("info", "Not verified as open yet", f"Status: {job.verification_status.value.replace('_', ' ')}")
    return {"job": summary(job), "profile_id": str(p.id), "matched_skills": matched, "missing_skills": missing,
            "checklist": checks,
            "note": "Mention missing skills only if you really have them. Tailored documents come with the toolkit."}


def run_job_fit(db: Session, p: CandidateProfile, job: Job, user_id, trigger: str = "api") -> dict:
    with agent_run(db, "application_assistant", trigger, user_id, {"profile_id": str(p.id), "job_id": str(job.id)}) as r:
        out = job_fit(p, job)
        r.items_processed = 1
        r.output_summary = {"matched": len(out["matched_skills"]), "missing": len(out["missing_skills"])}
    return out
