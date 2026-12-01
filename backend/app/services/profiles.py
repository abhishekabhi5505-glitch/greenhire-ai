"""Candidate profiles: CV parsing orchestration, applying parsed data, skills, and the demo profile."""
import re
from datetime import UTC, date, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.taxonomy import TERMS_BY_NAME, normalize_skill
from app.models import AgentRun, CandidateProfile, CVDocument, ProfileSkill, Skill, User
from app.models.enums import ParseStatus
from app.services import cv_ai, cv_files
from app.services.cv_parser import parse_rules, total_years


def _iso(v: str | None) -> str | None:
    if not v:
        return None
    m = re.match(r"(\d{4})(?:-(\d{1,2}))?", v)
    return date(int(m.group(1)), int(m.group(2) or 1), 1).isoformat() if m else None


def parse_cv(db: Session, cv: CVDocument, user: User) -> CVDocument:
    """Extract text and structure. Claude only with consent + key; otherwise (or on failure) on-server rules."""
    run = AgentRun(agent="cv_parser", trigger="api", user_id=user.id, status="running",
                   input={"cv_id": str(cv.id), "consent": user.ai_processing_consent})
    db.add(run)
    try:
        text = cv_files.extract_text(Path(cv.storage_path))
    except cv_files.CVFileError as exc:
        cv.parse_status, cv.parse_error = ParseStatus.failed, str(exc)
        run.status, run.error, run.finished_at = "failed", str(exc), datetime.now(UTC)
        db.commit()
        return cv
    cv.parsed_text = text
    rules = parse_rules(text)
    data, method, tokens = rules, "rules", 0
    if user.ai_processing_consent and cv_ai.ai_available():
        try:
            ai, tokens = cv_ai.parse_with_claude(text)
            for job in ai["experience"]:
                job["start"], job["end"] = _iso(job["start"]), _iso(job["end"])
            ai["years_experience"] = total_years(ai["experience"]) or rules["years_experience"]
            ai["sectors"], ai["email"] = rules["sectors"], rules["email"]
            data, method = ai, "claude"
        except cv_ai.AIUnavailable as exc:
            rules["warnings"].insert(0, f"AI parsing was unavailable ({exc}); used on-server rules instead.")
            run.warnings = [str(exc)]
    elif user.ai_processing_consent:
        rules["warnings"].insert(0, "AI parsing is switched on in Settings but no Anthropic API key is configured on "
                                    "the server, so on-server rules were used.")
    cv.parsed_data, cv.parse_method = data, method
    cv.parse_status, cv.parse_error, cv.parsed_at = ParseStatus.parsed, None, datetime.now(UTC)
    run.status, run.finished_at, run.tokens_used = "succeeded", datetime.now(UTC), tokens
    run.items_processed = len(data.get("skills", []))
    run.output_summary = {"method": method, "skills": len(data.get("skills", [])),
                          "experience": len(data.get("experience", []))}
    db.commit()
    return cv


def get_or_create_skill(db: Session, name: str, category: str | None = None) -> Skill:
    norm = normalize_skill(name)
    skill = db.scalar(select(Skill).where(Skill.normalized_name == norm))
    if skill is None:
        term = TERMS_BY_NAME.get(name)
        skill = Skill(name=name.strip()[:120], normalized_name=norm[:120],
                      category=term.category if term else category, aliases=list(term.aliases) if term else [])
        db.add(skill)
        db.flush()
    return skill


def set_skills(db: Session, profile: CandidateProfile, skills: list[dict], source: str, replace: bool) -> None:
    existing = {ps.skill.normalized_name: ps for ps in profile.skills}
    wanted = set()
    for item in skills:
        name = (item.get("name") or "").strip()
        if not name:
            continue
        skill = get_or_create_skill(db, name, item.get("category"))
        wanted.add(skill.normalized_name)
        if skill.normalized_name not in existing:
            ps = ProfileSkill(skill=skill, source=source, evidence=item.get("evidence"))
            profile.skills.append(ps)
            existing[skill.normalized_name] = ps
    if replace:
        for norm, ps in list(existing.items()):
            if norm not in wanted:
                profile.skills.remove(ps)


def apply_cv(db: Session, profile: CandidateProfile, cv: CVDocument, overwrite: bool) -> CandidateProfile:
    """Copy parsed CV data into a profile. Without overwrite, only empty fields are filled and lists are merged."""
    d = cv.parsed_data or {}

    def put(field, value):
        if value in (None, [], ""):
            return
        current = getattr(profile, field)
        if overwrite or not current:
            setattr(profile, field, value)
        elif isinstance(current, list) and isinstance(value, list):
            merged = list(current) + [v for v in value if v not in current]
            setattr(profile, field, merged)

    put("full_name", d.get("full_name"))
    put("headline", d.get("headline"))
    put("summary", d.get("summary"))
    put("location", d.get("location"))
    put("education", d.get("education"))
    put("experience", d.get("experience"))
    put("certifications", d.get("certifications"))
    put("projects", d.get("projects"))
    put("tools", d.get("tools"))
    put("achievements", d.get("achievements"))
    put("interests", list(dict.fromkeys((d.get("interests") or []) + (d.get("interest_terms") or []))))
    if d.get("years_experience") is not None and (overwrite or profile.years_experience is None):
        profile.years_experience = d["years_experience"]
    set_skills(db, profile, d.get("skills", []), source="cv", replace=False)
    cv.profile_id = profile.id
    db.commit()
    db.refresh(profile)
    return profile


DEMO = {
    "label": "Demo: Abhishek Kumar",
    "full_name": "Abhishek Kumar",
    "headline": "Area Coordinator, agricultural carbon projects",
    "location": "India",
    "country_code": "IN",
    "summary": "Agriculture graduate (MBA pursuing, Manipal University) working as Area Coordinator on the Carbon "
               "Kisan Connect (CKC) project at PANI Sansthan. Moving from field-heavy carbon project implementation "
               "towards desk-based carbon, MRV and ESG analyst roles.",
    "education": [{"degree": "Agriculture Graduate", "institution": None, "status": "completed", "year": None},
                  {"degree": "MBA", "institution": "Manipal University", "status": "in_progress", "year": None}],
    "experience": [{"title": "Area Coordinator", "organization": "PANI Sansthan",
                    "project": "Carbon Kisan Connect (CKC) Project", "location": "India", "start": None, "end": None,
                    "current": True, "highlights": [
                        "Agricultural carbon project implementation under Improved Agricultural Land Management",
                        "Promoted Direct Seeded Rice (DSR), reduced tillage and regenerative agriculture",
                        "Farmer onboarding, capacity building and field data collection",
                        "Supported monitoring, reporting and verification (MRV) and GHG accounting",
                        "Team coordination and project monitoring"]}],
    "skills": ["Carbon Project Development", "Agricultural Land Management", "Direct Seeded Rice", "Reduced Tillage",
               "Regenerative Agriculture", "Farmer Onboarding", "MRV", "GHG Accounting", "Field Data Collection",
               "Capacity Building", "Team Coordination", "Project Monitoring"],
    "interests": ["Carbon Markets", "Carbon Removal", "Biochar", "ESG", "Carbon Accounting", "dMRV",
                  "Climate Finance", "Sustainability Consulting", "Carbon Project Development"],
    "target_roles": ["Carbon Analyst", "Carbon Project Analyst", "Carbon Project Coordinator", "MRV Analyst",
                     "ESG Analyst", "Sustainability Analyst", "Carbon Accounting Analyst", "Climate Research Analyst",
                     "Carbon Markets Associate", "Biochar Operations Coordinator", "Carbon Methodology Analyst",
                     "Climate Program Coordinator", "Nature-Based Solutions Analyst"],
    "work_preferences": {"arrangements": ["remote", "hybrid", "onsite"], "worldwide_remote": True,
                         "remote_from_india": True, "countries": ["IN"], "international": True,
                         "prefer_desk_based": True},
}


def create_demo_profile(db: Session, user: User) -> CandidateProfile:
    """The editable demonstration profile from the product brief. Marked is_demo so the UI labels it."""
    p = CandidateProfile(user_id=user.id, is_demo=True, **{k: v for k, v in DEMO.items() if k != "skills"})
    db.add(p)
    db.flush()
    set_skills(db, p, [{"name": s, "evidence": "Demo profile (from the product brief)"} for s in DEMO["skills"]],
               source="manual", replace=False)
    if not db.scalar(select(CandidateProfile.id).where(CandidateProfile.user_id == user.id,
                                                      CandidateProfile.is_default.is_(True))):
        p.is_default = True
    db.commit()
    db.refresh(p)
    return p
