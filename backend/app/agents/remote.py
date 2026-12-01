"""Remote agent: reads a posting and decides where it can be done from, with the sentence that shows it.

Deterministic and conservative. india_eligible is True only when the posting says worldwide or names India,
False only when it restricts to places that exclude India, and None ("check the posting") otherwise.
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.models import Job
from app.models.enums import RemoteScope, WorkArrangement

COUNTRIES = {
    "india": "IN", "united states": "US", "usa": "US", "u.s.": "US", "us": "US", "united kingdom": "GB", "uk": "GB",
    "canada": "CA", "germany": "DE", "france": "FR", "netherlands": "NL", "spain": "ES", "italy": "IT",
    "ireland": "IE", "switzerland": "CH", "sweden": "SE", "norway": "NO", "denmark": "DK", "finland": "FI",
    "belgium": "BE", "portugal": "PT", "poland": "PL", "austria": "AT", "australia": "AU", "new zealand": "NZ",
    "singapore": "SG", "japan": "JP", "kenya": "KE", "nigeria": "NG", "south africa": "ZA", "brazil": "BR",
    "mexico": "MX", "colombia": "CO", "chile": "CL", "indonesia": "ID", "philippines": "PH", "vietnam": "VN",
    "bangladesh": "BD", "nepal": "NP", "sri lanka": "LK", "pakistan": "PK", "uae": "AE", "united arab emirates": "AE",
}
REGIONS = {
    "emea": "EMEA", "europe": "Europe", "eu": "EU", "european union": "EU", "apac": "APAC", "asia": "Asia",
    "asia pacific": "APAC", "asia-pacific": "APAC", "south asia": "South Asia", "americas": "Americas",
    "north america": "North America", "latam": "LATAM", "latin america": "LATAM", "africa": "Africa",
    "middle east": "Middle East",
}
CITIES = {
    "london": "GB", "manchester": "GB", "edinburgh": "GB", "new york": "US", "san francisco": "US", "boston": "US",
    "seattle": "US", "washington, dc": "US", "denver": "US", "austin": "US", "chicago": "US", "los angeles": "US",
    "berlin": "DE", "munich": "DE", "hamburg": "DE", "amsterdam": "NL", "paris": "FR", "zurich": "CH",
    "geneva": "CH", "stockholm": "SE", "copenhagen": "DK", "oslo": "NO", "dublin": "IE", "madrid": "ES",
    "barcelona": "ES", "lisbon": "PT", "toronto": "CA", "vancouver": "CA", "montreal": "CA", "sydney": "AU",
    "melbourne": "AU", "nairobi": "KE", "singapore": "SG", "tokyo": "JP", "dubai": "AE",
}
# Regions that contain India: a restriction to one of these is not a "no", but it is not a confirmed yes either.
INDIA_REGIONS = {"APAC", "Asia", "South Asia"}

_W = r"(?<![\w-]){}(?![\w-])"
RE_WORLDWIDE = re.compile(r"\b(work from anywhere|anywhere in the world|worldwide|globally remote|global remote|"
                          r"remote[\s,(\-–:]*(global|worldwide|anywhere)|fully distributed|any time ?zone|"
                          r"location[- ]independent|from any country)\b", re.IGNORECASE)
RE_HYBRID = re.compile(r"\bhybrid\b", re.IGNORECASE)
RE_REMOTE = re.compile(r"\b(remote(?![- ](?:sensing|sensed|monitoring|areas?|communit(?:y|ies)|locations?|regions?|"
                       r"villages?|sites?|control|access|support|desktop))|work from home|wfh|home[- ]based|"
                       r"distributed team|telework)\b", re.IGNORECASE)
# In a description, "remote" must be stated as a property of this job, not just mentioned.
RE_REMOTE_BODY = re.compile(r"\b((fully|100\s?%|completely|entirely) remote|remote[- ](first|friendly|role|position)|"
                            r"(this|the) (role|position|job) (is|can be) (fully )?remote|work(ing)? remotely|"
                            r"remote work(ing)? (is )?(possible|available|allowed|option)|work from home|wfh|"
                            r"home[- ]based|work from anywhere)\b", re.IGNORECASE)
RE_NOT_REMOTE = re.compile(r"\b(not (a )?remote|no remote|remote work is not (possible|available)|"
                           r"this is not a remote)\b", re.IGNORECASE)
RE_ONSITE = re.compile(r"\b(on[- ]?site|in[- ]office|office[- ]based|in person|relocat(e|ion) (to|is required))\b", re.IGNORECASE)
RE_FIELD = re.compile(r"\b(field[- ]based|field work|fieldwork|extensive travel to (project|field) sites)\b", re.IGNORECASE)
_PLACE = "|".join(sorted((re.escape(k) for k in [*COUNTRIES, *REGIONS]), key=len, reverse=True))
RE_RESTRICT = re.compile(
    rf"(?:(?:must|should|need to) (?:be )?(?:based|located|living|residing|reside) in|candidates? (?:based|located) in|"
    rf"(?:legally )?(?:authori[sz]ed|eligible|right) to work in(?: the)?|remote\s*[\-–(:,]\s*(?:the )?|"
    rf"open to (?:candidates|applicants) (?:in|from)(?: the)?|only (?:open to|hiring in)(?: the)?)"
    rf"\s*((?:{_PLACE})(?:\s*(?:,|/|or|and|&)\s*(?:the )?(?:{_PLACE}))*)", re.IGNORECASE)
RE_ONLY = re.compile(rf"(?<![\w-])((?:{_PLACE}))[\s-]*(?:only|based only|residents only)\b", re.IGNORECASE)
RE_INDIA = re.compile(_W.format(r"india|bengaluru|bangalore|mumbai|delhi|new delhi|gurugram|gurgaon|noida|pune|"
                                r"hyderabad|chennai|kolkata|ahmedabad|jaipur|udaipur"), re.IGNORECASE)
RE_VISA = re.compile(r"\b(visa sponsorship (is )?(available|provided|offered)|we (will )?sponsor visas?|"
                     r"relocation support|relocation package)\b", re.IGNORECASE)


def _sentence(text: str, start: int, end: int) -> str:
    a = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    b_candidates = [i for i in (text.find(".", end), text.find("\n", end)) if i != -1]
    b = min(b_candidates) if b_candidates else len(text)
    return " ".join(text[a:b + 1].split())[:300]


def _places(chunk: str) -> tuple[set[str], set[str]]:
    countries, regions = set(), set()
    for raw in re.split(r"\s*(?:,|/|\bor\b|\band\b|&)\s*", chunk, flags=re.IGNORECASE):
        k = raw.strip().lower().removeprefix("the ").strip(" .")
        if k in COUNTRIES:
            if k == "us" and raw.strip() != "US":
                continue  # "us" the pronoun
            countries.add(COUNTRIES[k])
        elif k in REGIONS:
            if k == "eu" and raw.strip() != "EU":
                continue
            regions.add(REGIONS[k])
    return countries, regions


_ACRONYMS = {"us", "usa", "uk", "uae", "eu", "emea", "apac", "latam"}
_LOC_PATTERNS = [(k, re.compile(_W.format(re.escape(k.upper())) if k in _ACRONYMS else _W.format(re.escape(k)),
                                0 if k in _ACRONYMS else re.IGNORECASE)) for k in [*COUNTRIES, *REGIONS]]


def _location_places(location: str | None) -> tuple[set[str], set[str]]:
    """Countries and regions named in the structured location field, e.g. "London, UK" -> GB."""
    countries, regions = set(), set()
    for k, pat in _LOC_PATTERNS:
        if not pat.search(location or ""):
            continue
        if k in COUNTRIES:
            countries.add(COUNTRIES[k])
        else:
            regions.add(REGIONS[k])
    if RE_INDIA.search(location or ""):
        countries.add("IN")
    low = (location or "").lower()
    for city, cc in CITIES.items():
        if re.search(_W.format(re.escape(city)), low):
            countries.add(cc)
    return countries, regions


def assess(title: str, location: str | None, description: str | None,
           country_codes: list[str] | None = None, hint: WorkArrangement | None = None) -> dict:
    """Return work_arrangement, remote_scope, eligible_countries, eligible_regions, india_eligible, evidence."""
    head = f"{title or ''}\n{location or ''}"
    body = description or ""
    text = f"{head}\n{body}"
    evidence: list[str] = []

    def note(m, src=text):
        evidence.append(_sentence(src, m.start(), m.end()))

    # Order of trust: an explicit "not remote" anywhere, then the title and location, then a structured value the
    # source gave us (e.g. an ATS workplaceType), and only then loose wording in the description.
    arrangement = WorkArrangement.unknown
    known_hint = hint if hint and hint != WorkArrangement.unknown else None

    def in_head(rx):
        if (m := rx.search(head)):
            evidence.append(_sentence(head, m.start(), m.end()))
            return True
        return False

    def in_body(rx):
        if (m := rx.search(body)):
            evidence.append(_sentence(body, m.start(), m.end()))
            return True
        return False

    if (m := RE_NOT_REMOTE.search(text)):
        arrangement = WorkArrangement.onsite
        note(m)
    elif in_head(RE_HYBRID):
        arrangement = WorkArrangement.hybrid
    elif in_head(RE_REMOTE):
        arrangement = WorkArrangement.remote
    elif known_hint:
        arrangement = known_hint
        evidence.append(f"Source marked this job as {known_hint.value.replace('_', ' ')}")
    elif in_body(RE_HYBRID):
        arrangement = WorkArrangement.hybrid
    elif in_body(RE_REMOTE_BODY):
        arrangement = WorkArrangement.remote
    elif (m := RE_FIELD.search(text)):
        arrangement = WorkArrangement.field_based
        note(m)
    elif (m := RE_ONSITE.search(text)):
        arrangement = WorkArrangement.onsite
        note(m)

    # 2. Where from
    countries: set[str] = set()
    regions: set[str] = set()
    for m in RE_RESTRICT.finditer(text):
        c, r = _places(m.group(1))
        if c or r:
            countries |= c
            regions |= r
            note(m)
    for m in RE_ONLY.finditer(text):
        c, r = _places(m.group(1))
        if c or r:
            countries |= c
            regions |= r
            note(m)
    loc_countries, loc_regions = _location_places(location)
    worldwide = RE_WORLDWIDE.search(text)
    # "Remote - Germany" style locations restrict remote work to that place
    if (arrangement == WorkArrangement.remote and not worldwide and not (countries or regions)
            and (loc_countries or loc_regions)):
        countries, regions = loc_countries, loc_regions
        evidence.append(f"Location: {location}")

    scope = RemoteScope.unknown
    india: bool | None = None
    if arrangement == WorkArrangement.remote:
        if worldwide and not (countries or regions):
            scope, india = RemoteScope.worldwide, True
            note(worldwide)
        elif countries:
            scope = RemoteScope.country_restricted
            india = True if "IN" in countries else (None if regions & INDIA_REGIONS else False)
        elif regions:
            scope = RemoteScope.region_restricted
            india = None if regions & INDIA_REGIONS else False
        elif (m := RE_INDIA.search(head)):
            scope, india, countries = RemoteScope.country_restricted, True, {"IN"}
            note(m)
    elif arrangement in (WorkArrangement.onsite, WorkArrangement.hybrid, WorkArrangement.field_based):
        scope = RemoteScope.not_remote
        located = set(country_codes or []) | countries | loc_countries
        if (m := RE_INDIA.search(head)) or "IN" in located:
            india = True
            countries.add("IN")
            if m:
                note(m)
        elif located:
            visa = RE_VISA.search(text)
            india = None if visa else False
            if visa:
                note(visa)
            countries |= located

    if arrangement == WorkArrangement.unknown and "IN" in (set(country_codes or []) | loc_countries):
        india = True
        countries.add("IN")
        evidence.append(f"Location: {location}")
    if india is None and arrangement == WorkArrangement.remote and scope == RemoteScope.unknown:
        evidence.append("The posting says remote but does not say from which countries. Check before applying.")
    seen: list[str] = []
    for e in evidence:
        if e and e not in seen:
            seen.append(e)
    return {
        "work_arrangement": arrangement, "remote_scope": scope, "eligible_countries": sorted(countries),
        "eligible_regions": sorted(regions), "india_eligible": india, "evidence": " | ".join(seen)[:1500] or None,
    }


def apply_to_job(job: Job) -> dict:
    # Re-use the arrangement only if it originally came from the source itself, never our own earlier guess.
    from_source = "Source marked this job as" in (job.eligibility_evidence or "")
    r = assess(job.title, job.location_raw, job.description, job.country_codes,
               job.work_arrangement if from_source else None)
    job.work_arrangement, job.remote_scope = r["work_arrangement"], r["remote_scope"]
    job.eligible_countries, job.eligible_regions = r["eligible_countries"], r["eligible_regions"]
    job.india_eligible, job.eligibility_evidence = r["india_eligible"], r["evidence"]
    return r


def run(db: Session, trigger: str = "manual", user_id=None, job_ids: list | None = None) -> dict:
    with agent_run(db, "remote", trigger, user_id, {"job_ids": [str(j) for j in job_ids or []] or "all"}) as r:
        q = select(Job)
        if job_ids:
            q = q.where(Job.id.in_(job_ids))
        counts = {"india_yes": 0, "india_no": 0, "india_unclear": 0}
        for job in db.scalars(q).yield_per(200):
            res = apply_to_job(job)
            counts[{True: "india_yes", False: "india_no", None: "india_unclear"}[res["india_eligible"]]] += 1
            r.items_processed += 1
        r.output_summary = counts
        summary = dict(counts, run_id=str(r.id))
    return summary
