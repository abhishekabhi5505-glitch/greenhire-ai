"""Verification agent: checks whether a job is still open and stores the evidence.

Every status change it makes is backed by a job_verifications row. Rules, in order:

1. A deadline in the past means expired. A deadline within 7 days means closing soon.
2. Jobs that their source's API or feed listed in the last 36 hours are verified open (method source_api).
   The evidence says whether that was the employer's own board or a job board. Jobs an employer's board
   stopped listing are marked removed during discovery. Search results (Google Jobs, site search) do not
   count, because a search index can lag behind.
3. Otherwise the agent loads the job page once, politely:
   * never for sites that forbid automated access (LinkedIn, Naukri, Indeed, Glassdoor, foundit, Monster),
     and never where robots.txt disallows it. Those stay as they are, with the reason stored.
   * 404 or 410, or an ATS redirect that says the job is gone, means removed.
   * A page that says the job is closed means expired.
   * A page that loads and names the job title means verified open.
   * A page that loads without the title (often built by JavaScript) keeps the current status.
   * Errors, 403, 429 and timeouts keep the current status and are recorded.
4. Suspicious signs (fees, personal email to apply, no company name) are stored as flags, never hidden.
"""
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.core import budget
from app.integrations import http as http_mod
from app.models import Job, JobSource, JobVerification
from app.models.enums import SourceKind, VerificationStatus
from app.services.ingest import title_key

V = VerificationStatus
FORBIDDEN_HOSTS = ("linkedin.com", "naukri.com", "indeed.", "glassdoor.", "foundit.", "monster.", "shine.com",
                   "iimjobs.com", "instahyre.com")
CLOSED = re.compile(
    r"no longer (accepting applications|available|open|active|being accepted)|this (job|position|role|vacancy|"
    r"posting|opening) (has|is) (expired|closed|been filled|no longer)|position has been filled|"
    r"applications? (are|is) (now )?closed|job (is )?not found|job you are looking for (is|was|has)|"
    r"vacancy (has )?closed|posting (has )?expired|this job has been (removed|taken down)", re.IGNORECASE)
GONE_URL = re.compile(r"[?&](error=true|gh_err=|not_found)", re.IGNORECASE)
FEES = re.compile(r"(registration|processing|application|training|security) (fee|deposit|charges?)|"
                  r"pay (a|the)? ?fee|refundable deposit", re.IGNORECASE)
PERSONAL_MAIL = re.compile(r"[\w.+-]+@(gmail|yahoo|hotmail|outlook|rediffmail)\.com", re.IGNORECASE)
TAG = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.IGNORECASE | re.DOTALL)
FRESH = timedelta(hours=36)
LISTING_KINDS = (SourceKind.ats, SourceKind.api, SourceKind.rss)
RECHECK_AFTER = timedelta(days=3)


def forbidden(url: str) -> bool:
    host = (urlsplit(url).hostname or "").lower()
    return any(h in host for h in FORBIDDEN_HOSTS)


def suspicious(job: Job) -> list[str]:
    flags = []
    text = job.description or ""
    if FEES.search(text):
        flags.append("Mentions a fee or deposit. Real employers do not charge to apply.")
    if PERSONAL_MAIL.search(text):
        flags.append("Asks for applications to a personal email address.")
    if not job.company_name or job.company_name.lower() in ("not stated", "confidential", "unknown"):
        flags.append("No company name.")
    return flags


def deadline_status(job: Job, now: datetime) -> tuple[VerificationStatus | None, str | None]:
    if not job.deadline_at:
        return None, None
    if job.deadline_at < now:
        return V.expired, f"Deadline {job.deadline_at.date().isoformat()} has passed"
    if job.deadline_at - now <= timedelta(days=7):
        return V.closing_soon, f"Deadline {job.deadline_at.date().isoformat()} is within 7 days"
    return None, None


def title_found(title: str, page_text: str) -> bool:
    words = [w for w in title_key(title).split() if len(w) > 2]
    if not words:
        return False
    hay = " " + " ".join(re.sub(r"[^a-z0-9+#]+", " ", page_text.lower()).split()) + " "
    return sum(f" {w} " in hay for w in words) / len(words) >= 0.75


def check_page(http: httpx.Client, url: str, title: str) -> dict:
    """One polite GET. Returns {status, method, http_status, final_url, evidence, error}."""
    if forbidden(url):
        return {"status": None, "method": "skipped", "evidence": {
            "reason": "This site does not allow automated checks. Open the link to see if it is still open."}}
    if not http_mod.robots_allowed(http, url):
        return {"status": None, "method": "skipped", "evidence": {"reason": "The site's robots.txt disallows this page or could not be read, so it was not loaded."}}
    http_mod.pace(f"verify:{urlsplit(url).hostname}", 20)
    try:
        res = http.get(url, headers={"Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5"})
    except httpx.HTTPError as exc:
        return {"status": None, "method": "http_check", "error": f"{type(exc).__name__}: could not load the page",
                "evidence": {}}
    final, code = str(res.url), res.status_code
    base = {"method": "http_check", "http_status": code, "final_url": final[:1500]}
    if code in (404, 410):
        return {**base, "status": V.removed, "evidence": {"reason": f"The page returns {code} (not found)"}}
    if GONE_URL.search(final) and not GONE_URL.search(url):
        return {**base, "status": V.removed, "evidence": {"reason": "The job board redirected to a 'job not found' page"}}
    if code >= 400:
        return {**base, "status": None, "error": f"The page returned HTTP {code}",
                "evidence": {"reason": "Could not confirm. The site refused or failed the request."}}
    text = TAG.sub(" ", res.text[:400_000])
    m = CLOSED.search(text)
    if m:
        start = max(0, m.start() - 80)
        return {**base, "status": V.expired, "evidence": {"reason": "The page says the job is closed",
                                                        "snippet": " ".join(text[start:m.end() + 80].split())}}
    if title_found(title, text):
        return {**base, "status": V.verified_open, "evidence": {"reason": "The page loads and shows this job title"}}
    return {**base, "status": None, "evidence": {
        "reason": "The page loads but the job title is not in it (the page may be built by JavaScript)."}}


def verify(db: Session, job: Job, http: httpx.Client, now: datetime | None = None) -> JobVerification:
    now = now or datetime.now(UTC)
    src = db.get(JobSource, job.source_id)
    flags = suspicious(job)
    status, method, evidence, http_status, final, error = None, "rules", {}, None, None, None

    dl_status, dl_reason = deadline_status(job, now)
    if dl_status is V.expired:
        status, evidence = V.expired, {"reason": dl_reason}
    elif src and src.kind in LISTING_KINDS and job.last_seen_at and now - job.last_seen_at <= FRESH:
        status, method = V.verified_open, "source_api"
        where = f"{job.company_name}'s own job board" if src.kind == SourceKind.ats else f"the {src.name} feed"
        evidence = {"reason": f"Still listed on {where} on {job.last_seen_at.date().isoformat()}"}
    else:
        r = check_page(http, job.apply_url or job.source_url, job.title)
        status, method, evidence = r["status"], r["method"], r["evidence"]
        http_status, final, error = r.get("http_status"), r.get("final_url"), r.get("error")

    if status in (V.verified_open, None) and dl_status is V.closing_soon:
        evidence = {**evidence, "deadline": dl_reason}
        if status is V.verified_open or job.verification_status in (V.verified_open, V.open_unverified):
            status = V.closing_soon
    result = status or job.verification_status
    rec = JobVerification(job_id=job.id, method=method, http_status=http_status, final_url=final,
                          apply_link_ok=(http_status < 400) if http_status is not None else None,
                          result_status=result, evidence={**evidence, "previous_status": job.verification_status.value},
                          suspicious_flags=flags, error=error, checked_at=now)
    db.add(rec)
    job.verification_status = result
    job.last_checked_at = now
    db.flush()
    return rec


def due(db: Session, limit: int, now: datetime | None = None) -> list[Job]:
    now = now or datetime.now(UTC)
    return list(db.scalars(select(Job).where(
        Job.duplicate_of_id.is_(None), Job.is_fixture.is_(False),
        Job.verification_status.not_in((V.removed, V.expired)),
        or_(Job.last_checked_at.is_(None), Job.last_checked_at < now - RECHECK_AFTER))
        .order_by(Job.last_checked_at.asc().nulls_first(), Job.discovered_at.desc()).limit(limit)).all())


def run(db: Session, trigger: str = "manual", user_id=None, job_ids: list | None = None, limit: int = 50) -> dict:
    with agent_run(db, "verification", trigger, user_id,
                   {"job_ids": [str(j) for j in job_ids or []] or "due", "limit": limit}) as r:
        jobs = list(db.scalars(select(Job).where(Job.id.in_(job_ids))).all()) if job_ids else due(db, limit)
        counts: dict[str, int] = {}
        with http_mod.client() as http:
            for job in jobs:
                if budget.expired(15):
                    r.warnings = [*r.warnings, "Stopped at the time limit; unchecked jobs go first next run"]
                    break
                rec = verify(db, job, http)
                key = "not_checked" if rec.method == "skipped" or rec.error else rec.result_status.value
                counts[key] = counts.get(key, 0) + 1
                r.items_processed += 1
        r.output_summary = counts
        out = {**counts, "checked": r.items_processed, "run_id": str(r.id)}
    return out
