"""Turn connector RawJobs into Job rows.

* Nothing is invented: missing values stay empty. Salaries are stored only when the source states them.
* Every job is tagged by the Specialist and Remote agents. Jobs from general boards with no climate signal
  are skipped; jobs from climate employers' own boards are kept.
* Re-seen jobs are updated in place and every change to a tracked field is written to job_history.
* A copy already stored from another source is linked with duplicate_of_id and hidden from search. A copy is
  the same normalised URL, the same content, or (across sources) the same company with a near-identical title
  and no conflicting country.
* last_seen_at records when the source last listed the job. Verification uses it as evidence.
"""
import hashlib
import re
from datetime import UTC, datetime
from difflib import SequenceMatcher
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


GENDER_TAG = re.compile(r"\(?\b[mwfdx]\s*/\s*[mwfdx](\s*/\s*[mwfdx])?\b\)?|\(all genders\)|\(gn\)", re.IGNORECASE)
COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|limited|gmbh|ag|sa|sas|bv|plc|pvt|private|co|corp|corporation|"
                            r"company|group|holdings?)\b\.?", re.IGNORECASE)


def normalize_company(name: str | None) -> str | None:
    s = COMPANY_SUFFIX.sub(" ", (name or "").lower())
    s = " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())
    return s or None


def title_key(title: str) -> str:
    return normalize_title(GENDER_TAG.sub(" ", title))


def same_title(a: str, b: str) -> bool:
    a, b = title_key(a), title_key(b)
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.9


def find_fuzzy_original(db: Session, job: Job) -> Job | None:
    """Same company, near-identical title, from a different source, with no conflicting country."""
    if not job.normalized_company or job.normalized_company == "not stated" or job.dedupe_exempt:
        return None
    candidates = db.scalars(select(Job).where(
        Job.normalized_company == job.normalized_company, Job.source_id != job.source_id,
        Job.duplicate_of_id.is_(None), Job.is_fixture.is_(False), Job.id != job.id)
        .order_by(Job.discovered_at)).all()
    for c in candidates:
        if not same_title(c.title, job.title):
            continue
        if c.country_codes and job.country_codes and not set(c.country_codes) & set(job.country_codes):
            continue
        return c
    return None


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
        "normalized_company": normalize_company(raw.company_name),
        "last_seen_at": datetime.now(UTC),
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
        if job.verification_status in (VerificationStatus.removed, VerificationStatus.expired) and \
                job.deadline_at is None:
            # Listed again by its source after being marked gone: back to open, checked again later.
            job.verification_status = VerificationStatus.open_unverified
            changes["verification_status"] = ["removed or expired", "listed again"]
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
    if original is None:
        fuzzy = find_fuzzy_original(db, job)
        original = fuzzy.id if fuzzy else None
    job.duplicate_of_id = original
    from app.services.companies import get_or_create  # avoids a circular import
    company = get_or_create(db, raw.company_name, f"job listing on {source.name}")
    job.company_id = company.id if company else None
    db.add(job)
    db.flush()
    return "duplicate" if original else "created"


def dedupe_existing(db: Session) -> dict:
    """Fill normalized_company for older rows and link fuzzy duplicates that slipped through. Oldest job wins."""
    linked = 0
    for job in db.scalars(select(Job).where(Job.normalized_company.is_(None))).all():
        job.normalized_company = normalize_company(job.company_name)
    db.flush()
    for job in db.scalars(select(Job).where(Job.duplicate_of_id.is_(None), Job.is_fixture.is_(False))
                          .order_by(Job.discovered_at.desc())).all():
        original = find_fuzzy_original(db, job)
        if original is not None and original.discovered_at <= job.discovered_at and original.duplicate_of_id is None:
            job.duplicate_of_id = original.id
            db.add(JobHistory(job_id=job.id, change_type="duplicate_linked",
                              changes={"duplicate_of": [None, str(original.id)]}))
            db.flush()
            linked += 1
    return {"duplicates_linked": linked}
