"""Recruiter discovery: contacts that employers themselves published in their job postings.

Rules:
* Only what a public page shows. Every contact keeps the URL of the posting it was read from.
* An email is stored only as written on the page. Personal mailboxes (Gmail, Yahoo and so on) are skipped.
* A name is stored only when it is written right next to the email. Otherwise the contact is shown as the
  company's recruitment inbox, never as a person.
* A LinkedIn profile URL is stored only when the same posting links to it next to the contact.
* Seen on a public page we stored = verified_public. Nothing is guessed, so there is nothing "probable".
"""
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.agents.verification import PERSONAL_MAIL
from app.models import Company, Job, Recruiter
from app.models.enums import ContactVerification
from app.services.visibility import visible_jobs

EMAIL = re.compile(r"(?<![\w.+-])([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})(?![\w-])")
NAME = re.compile(r"([A-Z][a-z]+(?:[-'][A-Z][a-z]+)?(?:\s+[A-Z][a-z]+(?:[-'][A-Z][a-z]+)?){1,2})\s*[,(\-–:]?\s*$")
ROLE = re.compile(r"(talent acquisition[\w ]*|recruit(?:er|ment|ing)[\w ]*|hr (?:manager|business partner|team)|"
                  r"people (?:team|partner|operations)|hiring manager|head of [\w ]+|founder|co-founder|"
                  r"project director|esg lead)", re.IGNORECASE)
LINKEDIN_PERSON = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/in/[A-Za-z0-9_%-]+/?", re.IGNORECASE)
INBOX = re.compile(r"^(jobs?|careers?|hr|recruit(ing|ment)?|talent|hiring|people|apply|applications|work)\b", re.IGNORECASE)
STOPWORDS = {"Please", "Contact", "Send", "Email", "Apply", "Questions", "For", "The", "Our", "Dear", "Reach", "Write"}


def _name_before(text: str, start: int) -> str | None:
    window = text[max(0, start - 60):start]
    m = NAME.search(window.rstrip(" <(:"))
    if not m:
        return None
    words = m.group(1).split()
    while words and words[0] in STOPWORDS:
        words = words[1:]
    return " ".join(words) if len(words) >= 2 else None


def contacts_in(text: str, company_domain: str | None) -> list[dict]:
    out, seen = [], set()
    for m in EMAIL.finditer(text or ""):
        email = m.group(1).rstrip(".").lower()
        if email in seen or PERSONAL_MAIL.fullmatch(email) or email.endswith((".png", ".jpg", ".svg")):
            continue
        seen.add(email)
        domain = email.split("@", 1)[1]
        on_company_domain = bool(company_domain) and (domain == company_domain or domain.endswith("." + company_domain))
        local = email.split("@", 1)[0]
        name = None if INBOX.match(local) else _name_before(text, m.start())
        around = text[max(0, m.start() - 120):m.end() + 120]
        role = ROLE.search(around)
        li = LINKEDIN_PERSON.search(around) if name else None
        out.append({"email": email, "name": name, "designation": role.group(1).strip().capitalize()[:200] if role else None,
                    "linkedin_url": li.group(0).rstrip("/") if li else None, "on_company_domain": on_company_domain})
    return out


def from_jobs(db: Session, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    added = updated = 0
    jobs = db.scalars(select(Job).where(visible_jobs(), Job.company_id.is_not(None), Job.description.is_not(None)))
    for job in jobs:
        company = db.get(Company, job.company_id)
        for c in contacts_in(job.description, company.domain if company else None):
            existing = db.scalar(select(Recruiter).where(Recruiter.company_id == job.company_id,
                                                         Recruiter.work_email == c["email"]))
            note = "Published in a job posting" + ("" if c["on_company_domain"] else
                                                   ". The email domain is not the company's website domain")
            if existing:
                existing.last_seen_at = now
                if c["name"] and not existing.name.startswith(c["name"]) and existing.name.endswith("inbox"):
                    existing.name = c["name"]
                updated += 1
                continue
            db.add(Recruiter(company_id=job.company_id, name=c["name"] or f"{company.name} recruitment inbox",
                             designation=c["designation"] or ("Recruitment inbox" if not c["name"] else None),
                             work_email=c["email"], linkedin_url=c["linkedin_url"], source_url=job.source_url,
                             verification=ContactVerification.verified_public, last_seen_at=now, notes=note))
            added += 1
    db.flush()
    return {"contacts_added": added, "contacts_seen_again": updated}


def run(db: Session, trigger: str = "manual", user_id=None) -> dict:
    with agent_run(db, "recruiter_discovery", trigger, user_id, {"from": "job postings"}) as r:
        out = from_jobs(db)
        r.items_processed = out["contacts_added"] + out["contacts_seen_again"]
        r.output_summary = out
        result = {**out, "run_id": str(r.id)}
    return result

