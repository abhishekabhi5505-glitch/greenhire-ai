"""Match score: how well one profile fits one job, from 0 to 100, with every part shown.

Six parts, each scored 0 to 100 from data both sides actually have, then combined with the user's weights.
A part that cannot be judged (the posting does not say, or the profile is empty there) is left out and its
weight is shared by the others. Nothing is guessed to fill a gap, and the response says what was left out.
"""
import re
import uuid
from datetime import datetime
from functools import lru_cache

from sqlalchemy import cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, aliased

from app.agents import specialist
from app.agents.career import profile_sectors, profile_skills
from app.agents.taxonomy import normalize_skill
from app.models import CandidateProfile, Job, JobMatch
from app.models.enums import ExperienceLevel, RemoteScope, WorkArrangement

DEFAULT_WEIGHTS = {"technical_skills": 25, "experience": 25, "education": 10, "industry": 15, "location": 15,
                   "seniority": 10}
LABELS = {"technical_skills": "Skills", "experience": "Experience", "education": "Education",
          "industry": "Sector", "location": "Location", "seniority": "Seniority"}
LEVEL_YEARS = {ExperienceLevel.fresher: (0, 1), ExperienceLevel.y0_2: (0, 2), ExperienceLevel.y2_5: (2, 5),
               ExperienceLevel.y5_8: (5, 8), ExperienceLevel.y8_plus: (8, 40)}
DEGREES = [(3, re.compile(r"\b(ph\.?d|doctorate|doctoral)\b", re.IGNORECASE)),
           (2, re.compile(r"\b(master'?s?|m\.?sc|m\.?tech|mba|postgraduate|post-graduate)\b", re.IGNORECASE)),
           (1, re.compile(r"\b(bachelor'?s?|b\.?sc|b\.?tech|undergraduate|graduate|degree)\b", re.IGNORECASE))]
DEGREE_NAME = {1: "a bachelor's degree", 2: "a master's degree", 3: "a PhD"}
SECTOR_NAME = {
    "carbon": "Carbon markets", "cdr": "Carbon removal", "mrv": "MRV", "esg": "ESG", "sustainability": "Corporate sustainability",
    "climate_finance": "Climate finance", "carbon_accounting": "Carbon accounting", "agriculture": "Agriculture and soil carbon",
    "biochar": "Biochar", "nbs": "Nature-based solutions", "renewable_energy": "Renewable energy", "climate_tech": "Climate tech",
    "circular_economy": "Circular economy", "biodiversity": "Biodiversity", "climate_policy": "Climate policy",
    "climate_risk": "Climate risk", "hydrogen": "Green hydrogen", "supply_chain": "Sustainable supply chains",
    "lca": "Life cycle assessment", "consulting": "Environmental consulting", "development": "International development"}
VERSION = 2  # bump when the scoring rules change, so stored scores are recomputed
MIN_COVERAGE = 50  # below this share of the weights there is too little to give an honest overall score
SKILL_CAP = 10  # postings often list many skills; matching 10 of them counts as a full match


def degree_level(text: str | None) -> int:
    return next((lvl for lvl, rx in DEGREES if rx.search(text or "")), 0)


def _part(score: float | None, detail: str) -> dict:
    return {"score": None if score is None else round(max(0.0, min(100.0, score))), "detail": detail,
            "assessed": score is not None}


def skills_part(p: CandidateProfile, job: Job) -> tuple[dict, list[str], list[str]]:
    have = profile_skills(p)
    wanted = {normalize_skill(s): s for s in job.skills or []}
    matched = sorted(wanted[k] for k in wanted if k in have)
    missing = sorted(wanted[k] for k in wanted if k not in have)
    if not wanted:
        return _part(None, "The posting names no skills GreenHire recognises"), matched, missing
    if not have:
        return _part(None, "Your profile has no skills yet"), matched, missing
    score = 100 * len(matched) / min(len(wanted), SKILL_CAP)
    return _part(score, f"{len(matched)} of {len(wanted)} skills in the posting are on your profile"), matched, missing


def experience_part(p: CandidateProfile, job: Job) -> dict:
    need, yrs = job.experience_min_years, p.years_experience
    if need is None:
        return _part(None, "The posting does not state years of experience")
    if yrs is None:
        return _part(None, f"Asks for {need:g}+ years; your profile has no years set")
    if yrs >= need:
        return _part(100, f"Asks for {need:g}+ years; you have {yrs:g}")
    return _part(100 * yrs / need, f"Asks for {need:g}+ years; you have {yrs:g}")


def seniority_part(p: CandidateProfile, job: Job) -> dict:
    rng = LEVEL_YEARS.get(job.experience_level)
    if rng is None:
        return _part(None, "The title does not say how senior the role is")
    if p.years_experience is None:
        return _part(None, "Your profile has no years of experience set")
    lo, hi = rng
    y = p.years_experience
    label = "internship or trainee" if job.experience_level is ExperienceLevel.fresher else \
        f"{job.experience_level.value} years level"
    if lo <= y <= hi:
        return _part(100, f"Role reads as {label}; you fit that range")
    gap = lo - y if y < lo else y - hi
    if y > hi:
        return _part(max(40, 100 - 15 * gap), f"Role reads as {label}; you are more experienced than that")
    return _part(max(0, 100 - 30 * gap), f"Role reads as {label}; that is {gap:g} year(s) above your experience")


def education_part(p: CandidateProfile, job: Job) -> dict:
    need = degree_level(job.education_requirement) or degree_level(job.description)
    if not need:
        return _part(None, "The posting does not name a degree")
    done = [e for e in p.education or [] if isinstance(e, dict)
            and str(e.get("status") or "completed").lower() not in ("in_progress", "pursuing", "ongoing")]
    have = max((degree_level(f"{e.get('degree') or ''} {e.get('field') or ''}") for e in done), default=0)
    if not have:
        return _part(None, f"Mentions {DEGREE_NAME[need]}; your profile lists no degree")
    if have >= need:
        return _part(100, f"Mentions {DEGREE_NAME[need]}; you have {DEGREE_NAME[have]}")
    return _part(50 if need - have == 1 else 20, f"Mentions {DEGREE_NAME[need]}; you have {DEGREE_NAME[have]}")


@lru_cache(maxsize=256)
def _classify_profile_text(text: str) -> tuple[str, ...]:
    """Classifying the profile text is the slow part of scoring, and it is the same for every job."""
    return tuple(specialist.classify(text, None)["categories"]) if text else ()


def _profile_sectors(p: CandidateProfile) -> list[str]:
    text = " ".join(filter(None, [p.headline, p.summary, " ".join(p.target_roles or [])]))
    out = list(profile_sectors(p))
    for c in _classify_profile_text(text):
        if c not in out:
            out.append(c)
    return out


def industry_part(p: CandidateProfile, job: Job) -> dict:
    if not job.categories:
        return _part(None, "The job has no sector tags")
    mine = _profile_sectors(p)
    if not mine:
        return _part(None, "Your profile does not point to a sector yet")
    overlap = [c for c in job.categories if c in mine]

    def names(cs):
        return ", ".join(SECTOR_NAME.get(c, c) for c in cs)
    if any(c in mine[:3] for c in job.categories):
        return _part(100, f"Matches your main sectors: {names(overlap)}")
    if overlap:
        return _part(70, f"Matches sectors on your profile: {names(overlap)}")
    return _part(25, f"{names(job.categories[:3])} is not among your profile's sectors")


def location_part(p: CandidateProfile, job: Job) -> dict:
    c = (p.country_code or "").upper()
    if not c:
        return _part(None, "Your profile has no country set")
    prefs = p.work_preferences or {}
    wants = set(prefs.get("arrangements") or ["remote", "hybrid", "onsite"])
    relocate = bool(prefs.get("relocate"))
    if job.work_arrangement is WorkArrangement.remote:
        ok = job.remote_scope is RemoteScope.worldwide or c in (job.eligible_countries or []) or \
            (c == "IN" and job.india_eligible is True)
        blocked = (c == "IN" and job.india_eligible is False) or \
            (job.remote_scope is RemoteScope.country_restricted and job.eligible_countries and c not in job.eligible_countries)
        pref = "" if "remote" in wants else " (you prefer not to work remotely)"
        if ok:
            return _part(100 if not pref else 60, f"Remote and open to {c}{pref}")
        if blocked:
            return _part(0, f"Remote, but only for {', '.join(job.eligible_countries or job.eligible_regions) or 'other places'}")
        return _part(50, "Remote, but the posting does not say who can apply")
    if not job.country_codes:
        return _part(None, "The posting does not say where the job is")
    arrangement = job.work_arrangement.value.replace("_", " ")
    if c in job.country_codes:
        good = job.work_arrangement.value in wants or job.work_arrangement is WorkArrangement.unknown
        return _part(100 if good else 70, f"Based in your country ({c})")
    if relocate:
        return _part(40, f"{arrangement.capitalize()} in {', '.join(job.country_codes)}; you are open to relocating")
    return _part(10, f"{arrangement.capitalize()} in {', '.join(job.country_codes)}, outside your country")


def compute(p: CandidateProfile, job: Job, weights: dict | None = None) -> dict:
    w = {k: int((weights or DEFAULT_WEIGHTS).get(k, 0)) for k in DEFAULT_WEIGHTS}
    skills, matched, missing = skills_part(p, job)
    parts = {"technical_skills": skills, "experience": experience_part(p, job), "education": education_part(p, job),
             "industry": industry_part(p, job), "location": location_part(p, job),
             "seniority": seniority_part(p, job)}
    assessed = {k: v for k, v in parts.items() if v["assessed"] and w[k] > 0}
    covered = sum(w[k] for k in assessed)
    overall = round(sum(v["score"] * w[k] for k, v in assessed.items()) / covered) \
        if covered >= MIN_COVERAGE else None
    for k, v in parts.items():
        v["weight"] = w[k]
        v["label"] = LABELS[k]
    skipped = [LABELS[k] for k, v in parts.items() if not v["assessed"] and w[k] > 0]
    strengths = [f"{v['label']}: {v['detail']}" for v in parts.values() if v["assessed"] and v["score"] >= 80]
    gaps = [f"{v['label']}: {v['detail']}" for v in parts.values() if v["assessed"] and v["score"] < 50]
    recs = []
    if missing:
        recs.append(f"Skills in the posting not on your profile: {', '.join(missing[:5])}. Add them only if you have them.")
    if skipped:
        recs.append(f"Not scored ({', '.join(skipped)}): the posting or your profile does not say enough.")
    if parts["location"]["assessed"] and parts["location"]["score"] < 50:
        recs.append("Check the location rules before applying.")
    return {
        "overall_score": overall, "coverage": covered, "components": parts, "matching_skills": matched,
        "missing_skills": missing, "strengths": strengths, "gaps": gaps, "recommendations": recs,
        "not_scored": skipped, "weights_used": w,
        "explanation": (f"Not enough information for an overall score: only {covered}% of your weights could be "
                        "judged. " if overall is None else f"Scored on {covered}% of your weights. " if covered < 100
                        else "") +
                       ("Strong on " + "; ".join(s.split(':')[0] for s in strengths) + ". " if strengths else "") +
                       ("Weaker on " + "; ".join(g.split(':')[0] for g in gaps) + "." if gaps else ""),
    }


def _values(result: dict) -> dict:
    return {
        "overall_score": float(result["overall_score"] if result["overall_score"] is not None else -1),
        "component_scores": {**result["components"], "_coverage": result["coverage"], "_version": VERSION},
        "weights_used": result["weights_used"], "matching_skills": result["matching_skills"],
        "missing_skills": result["missing_skills"], "experience_gaps": result["gaps"],
        "education_fit": result["components"]["education"]["detail"],
        "location_fit": result["components"]["location"]["detail"],
        "relevance_explanation": result["explanation"] or None, "recommendations": result["recommendations"],
        "method": "rules",
    }


def store(db: Session, p: CandidateProfile, job: Job, result: dict, existing: JobMatch | None = None) -> JobMatch:
    m = existing or db.scalar(select(JobMatch).where(JobMatch.job_id == job.id, JobMatch.profile_id == p.id))
    if m is None:
        m = JobMatch(job_id=job.id, profile_id=p.id, overall_score=0)
        db.add(m)
    for k, v in _values(result).items():
        setattr(m, k, v)
    return m


def _stale(m: JobMatch | None, p: CandidateProfile, job: Job, weights: dict) -> bool:
    if m is None or m.weights_used != weights or (m.component_scores or {}).get("_version") != VERSION:
        return True
    newest: datetime = max(filter(None, [p.updated_at, job.updated_at]), default=m.updated_at)
    return m.updated_at is None or newest > m.updated_at


def ensure(db: Session, p: CandidateProfile, jobs: list[Job], weights: dict | None = None) -> dict:
    """Recompute matches that are missing or out of date. Returns {job_id: JobMatch}."""
    w = {k: int((weights or DEFAULT_WEIGHTS).get(k, 0)) for k in DEFAULT_WEIGHTS}
    ids = [j.id for j in jobs]
    have = {m.job_id: m for m in db.scalars(select(JobMatch).where(JobMatch.profile_id == p.id,
                                                                   JobMatch.job_id.in_(ids)))} if ids else {}
    for job in jobs:
        if _stale(have.get(job.id), p, job, w):
            have[job.id] = store(db, p, job, compute(p, job, w), have.get(job.id))
    db.flush()
    return have


def ensure_all(db: Session, p: CandidateProfile, where, weights: dict | None = None, chunk: int = 500) -> int:
    """Bring every job matching `where` up to date for this profile, loading only the jobs whose score is missing
    or stale. Sorting 20,000 jobs by match then costs one query when nothing changed. Returns how many it scored."""
    w = {k: int((weights or DEFAULT_WEIGHTS).get(k, 0)) for k in DEFAULT_WEIGHTS}
    m = aliased(JobMatch)
    stale = (select(Job.id).outerjoin(m, (m.job_id == Job.id) & (m.profile_id == p.id)).where(where).where(or_(
        m.id.is_(None), m.updated_at < Job.updated_at, m.updated_at < p.updated_at,
        m.weights_used != cast(w, JSONB), m.component_scores["_version"].astext != str(VERSION))))
    ids = list(db.scalars(stale))
    db.flush()
    for i in range(0, len(ids), chunk):
        jobs = db.scalars(select(Job).where(Job.id.in_(ids[i:i + chunk]))).all()
        rows = [{"id": uuid.uuid4(), "job_id": j.id, "profile_id": p.id, **_values(compute(p, j, w))} for j in jobs]
        stmt = pg_insert(JobMatch)
        db.execute(stmt.on_conflict_do_update(
            index_elements=["job_id", "profile_id"],
            set_={**{k: stmt.excluded[k] for k in rows[0] if k not in ("id", "job_id", "profile_id")},
                  "updated_at": func.now()}), rows)
    return len(ids)


def as_dict(m: JobMatch) -> dict:
    comps = {k: v for k, v in (m.component_scores or {}).items() if not k.startswith("_")}
    return {"overall_score": None if m.overall_score < 0 else round(m.overall_score),
            "coverage": (m.component_scores or {}).get("_coverage"), "components": comps,
            "matching_skills": m.matching_skills, "missing_skills": m.missing_skills, "gaps": m.experience_gaps,
            "recommendations": m.recommendations, "explanation": m.relevance_explanation,
            "weights_used": m.weights_used, "method": m.method, "computed_at": m.updated_at}
