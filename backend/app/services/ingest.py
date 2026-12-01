"""Turn connector RawJobs into Job rows.

* Nothing is invented: missing values stay empty. Salaries are stored only when the source states them.
* Every job is tagged by the Specialist and Remote agents. Jobs from general boards with no climate signal
  are skipped; jobs from climate employers' own boards are kept.
* Re-seen jobs are updated in place and every change to a tracked field is written to job_history.
* An exact copy already stored from another source (same normalised URL or same content) is linked with
  duplicate_of_id and hidden from search. Fuzzy duplicate detection comes in Phase 7.
"""
import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agents import remote, specialist
from app.integrations.sources.base import RawJob
from app.models import Job, JobHistory, JobSource
from app.models.enums import ExperienceLevel, SalaryPeriod, SalarySource, VerificationStatus

TRACKING = re.compile(r"^(utm_|ref$|refs?rc|source$|src$|gh_src$|lever-source|fbclid$|gclid$|mc_)", re.IGNORECASE)
TRACKED_FIELDS = ("title", "company_name", "location_raw", "apply_url", "salary_min", "salary_max", "deadline_at")


def normalize_url(url: str) -> str:
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query) if not TRACKING.match(k)))
    path = re.sub(r"/+$", "", p.path) or "/"
    return f"{host}{path}" + (f"?{query}" if query else "")


def normalize_title(t: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9+#]+", " ", t.lower()).split())


def content_hash(title: str, company: str, location: str | None, description: str | None) -> str:
    key = "|".join([normalize_title(title), normalize_title(company), normalize_title(location or ""),
                    " ".join((description or "").lower().split())[:3000]])
    return hashlib.sha256(key.encode()).hexdigest()


LEVELS = [
    (re.compile(r"\b(intern|internship|trainee|apprentice)\b", re.IGNORECASE), ExperienceLevel.fresher),
    (re.compile(r"\b(head of|director|vp|vice president|principal|chief)\b", re.IGNORECASE), ExperienceLevel.y8_plus),
    (re.compile(r"\b(senior|sr\.?|lead|staff)\b", re.IGNORECASE), ExperienceLevel.y5_8),
    (re.compile(r"\b(junior|jr\.?|entry[- ]level|graduate)\b", re.IGNORECASE), ExperienceLevel.y0_2),
]
YEARS = re.compile(r"(\d{1,2})\s*\+?\s*(?:-|to)?\s*(?:\d{1,2})?\s*\+?\s*years?(?:'|’)?\s+(?:of\s+)?"
                   r"(?:relevant\s+|professional\s+|work\s+)?experience", re.IGNORECASE)


def experience(title: str, description: str | None) -> tuple[ExperienceLevel, float | None]:
    """Level from explicit words in the title; minimum years only when the text states 'N years ... experience'."""
    level = next((lvl for rx, lvl in LEVELS if rx.search(title)), ExperienceLevel.unknown)
    m = YEARS.search(description or "")
    years = float(m.group(1)) if m and 0 < int(m.group(1)) <= 30 else None
    if level == ExperienceLevel.unknown and years is not None:
        level = (ExperienceLevel.y0_2 if years < 2 else ExperienceLevel.y2_5 if years < 5 else
                 ExperienceLevel.y5_8 if years < 8 else ExperienceLevel.y8_plus)
    return level, years


def _valid(raw: RawJob) -> bool:
    return bool(raw.title and raw.source_url and raw.source_url.startswith(("http://", "https://"))
                and raw.external_id)


def ingest(db: Session, source: JobSource, raw: RawJob, keep_non_climate: bool = False) -> str:
    """Returns created | updated | unchanged | not_climate | invalid | duplicate."""
    if not _valid(raw):
        return "invalid"
    title = raw.title.strip()[:400]
    tags = specialist.classify(title, raw.description)
    categories = list(tags["categories"])
    if raw.sector_hint and raw.company_is_climate and raw.sector_hint not in categories:
        categories.append(raw.sector_hint)
    if not (tags["is_climate_role"] or keep_non_climate or raw.company_is_climate):
        return "not_climate"
    loc_countries, _ = remote._location_places(raw.location_raw)
    where = remote.assess(title, raw.location_raw, raw.description, sorted(loc_countries), raw.arrangement_hint)
    level, years = experience(title, raw.description)
    disclosed = bool(raw.salary_min or raw.salary_max)
    fields = {
        "title": title, "normalized_title": normalize_title(title), "company_name": raw.company_name[:300],
        "company_logo_url": (raw.company_logo_url or None) and raw.company_logo_url[:800],
        "location_raw": (raw.location_raw or None) and raw.location_raw[:500],
        "country_codes": sorted(loc_countries | set(where["eligible_countries"] if where["remote_scope"].value
                                                    == "not_remote" else [])),
        "work_arrangement": where["work_arrangement"], "remote_scope": where["remote_scope"],
        "eligible_countries": where["eligible_countries"], "eligible_regions": where["eligible_regions"],
        "india_eligible": where["india_eligible"], "eligibility_evidence": where["evidence"],
        "employment_type": raw.employment_type, "experience_level": level, "experience_min_years": years,
        "salary_min": raw.salary_min, "salary_max": raw.salary_max,
        "salary_currency": (raw.salary_currency or None) and raw.salary_currency[:3].upper(),
        "salary_period": SalaryPeriod(raw.salary_period) if disclosed and raw.salary_period else SalaryPeriod.unknown,
        "salary_source": SalarySource.disclosed if disclosed else SalarySource.not_disclosed,
        "description": raw.description, "skills": tags["skills"], "categories": sorted(set(categories)),
        "relevance_score": tags["relevance_score"] or (0.5 if raw.company_is_climate else 0.0),
        "source_url": raw.source_url[:1500], "apply_url": (raw.apply_url or None) and raw.apply_url[:1500],
        "normalized_url": normalize_url(raw.source_url)[:1500],
        "content_hash": content_hash(title, raw.company_name, raw.location_raw, raw.description),
        "posted_at": raw.posted_at, "deadline_at": raw.deadline_at,
    }
    ext = raw.external_id[:255]
    job = db.scalar(select(Job).where(Job.source_id == source.id, Job.external_id == ext))
    if job is not None:
        changes = {}
        for f in TRACKED_FIELDS:
            old, new = getattr(job, f), fields[f]
            if (float(old) if f.startswith("salary") and old is not None else old) != new:
                changes[f] = [str(old) if old is not None else None, str(new) if new is not None else None]
        if job.content_hash != fields["content_hash"] and "description" not in changes:
            changes["description"] = ["changed", "changed"]
        for k, v in fields.items():
            setattr(job, k, v)
        if changes:
            db.add(JobHistory(job_id=job.id, change_type="content", changes=changes))
            db.flush()
            return "updated"
        return "unchanged"

    job = Job(source_id=source.id, external_id=ext, **fields,
              verification_status=(VerificationStatus.verification_required if raw.needs_verification
                                   else VerificationStatus.open_unverified))
    original = db.scalar(select(Job.id).where(Job.duplicate_of_id.is_(None), Job.is_fixture.is_(False),
                                              or_(Job.normalized_url == fields["normalized_url"],
                                                  Job.content_hash == fields["content_hash"]))
                         .order_by(Job.discovered_at).limit(1))
    job.duplicate_of_id = original
    db.add(job)
    db.flush()
    return "duplicate" if original else "created"
