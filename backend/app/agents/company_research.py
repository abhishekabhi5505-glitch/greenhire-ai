"""Company research agent: checks a company's website and finds its careers page and job board.

Every fact it stores names the page it came from (company.research). It reads public pages only, once each,
respects robots.txt and never loads sites that forbid bots. It never guesses a URL for a person or a profile:
a LinkedIn company page is stored only when the company's own website links to it. A job board is stored when
it is linked from the company's pages, or when Greenhouse's public API returns a board with the company's name.
"""
import re
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urljoin, urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.agents.verification import forbidden
from app.core import budget
from app.integrations import http as http_mod
from app.models import Company
from app.services.ingest import normalize_company

TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
META = re.compile(r"<meta\s+[^>]*(?:name|property)=[\"'](description|og:description|og:site_name)[\"'][^>]*>", re.IGNORECASE)
CONTENT = re.compile(r"content=[\"']([^\"']*)[\"']", re.IGNORECASE)
ANCHOR = re.compile(r"<a\s[^>]*href=[\"']([^\"'#]+)[\"'][^>]*>(.*?)</a>", re.IGNORECASE | re.DOTALL)
CAREERS_TEXT = re.compile(r"\b(careers?|jobs|join (us|our team)|work with us|vacancies|open positions|we'?re hiring)\b",
                          re.IGNORECASE)
CAREERS_HREF = re.compile(r"/(careers?|jobs|join-us|work-with-us|vacancies)(/|$|\?)", re.IGNORECASE)
ATS_LINKS = [
    ("greenhouse", re.compile(r"(?:job-)?boards(?:-api)?\.greenhouse\.io/(?:v1/boards/)?([a-z0-9_-]+)", re.IGNORECASE)),
    ("greenhouse", re.compile(r"greenhouse\.io/embed/job_board(?:/js)?\?for=([a-z0-9_-]+)", re.IGNORECASE)),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/([a-z0-9_-]+)", re.IGNORECASE)),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([a-z0-9_.%-]+)", re.IGNORECASE)),
]
LINKEDIN_COMPANY = re.compile(r"https?://(?:[a-z]{2,3}\.)?linkedin\.com/company/[A-Za-z0-9_%-]+/?", re.IGNORECASE)
TAG = re.compile(r"<[^>]+>")


def _text(html: str) -> str:
    return " ".join(unescape(TAG.sub(" ", html)).split())


def _meta(html: str) -> dict:
    out = {}
    for m in META.finditer(html):
        c = CONTENT.search(m.group(0))
        if c and c.group(1).strip():
            out.setdefault(m.group(1).lower(), unescape(c.group(1).strip()))
    t = TITLE.search(html)
    if t:
        out["title"] = _text(t.group(1))
    return out


def name_on_page(name: str, html: str) -> bool:
    key = normalize_company(name) or ""
    meta = _meta(html)
    hay = normalize_company(" ".join([meta.get("title", ""), meta.get("og:site_name", ""), _text(html[:200_000])])) or ""
    compact = key.replace(" ", "")
    return bool(key) and (f" {key} " in f" {hay} " or compact in hay.replace(" ", ""))


def get_page(http: httpx.Client, url: str) -> tuple[httpx.Response | None, str | None]:
    if forbidden(url):
        return None, "This site does not allow automated access"
    try:
        if not http_mod.robots_allowed(http, url):
            return None, "robots.txt disallows this page or could not be read, so it was not loaded"
        http_mod.pace(f"research:{urlsplit(url).hostname}", 10)
        res = http.get(url, headers={"Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5"})
    except httpx.HTTPError as exc:
        return None, f"Could not load the page ({type(exc).__name__})"
    if res.status_code >= 400:
        return None, f"The page returned HTTP {res.status_code}"
    return res, None


def find_ats(html: str) -> tuple[str, str] | None:
    for kind, rx in ATS_LINKS:
        m = rx.search(html)
        if m and m.group(1).lower() not in ("embed", "v1", "api", "jobs"):
            return kind, m.group(1)
    return None


def find_careers(base: str, html: str) -> str | None:
    for href, label in ANCHOR.findall(html):
        url = urljoin(base, unescape(href.strip()))
        if not url.startswith("http"):
            continue
        if CAREERS_HREF.search(urlsplit(url).path + ("?" if urlsplit(url).query else "")) or \
                CAREERS_TEXT.search(_text(label)) or find_ats(url):
            return url
    return None


def ats_board_works(http: httpx.Client, kind: str, slug: str) -> bool:
    urls = {"greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs",
            "lever": f"https://api.lever.co/v0/postings/{slug}?mode=json",
            "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{slug}"}
    try:
        http_mod.pace(f"research:{kind}", 30)
        return http.get(urls[kind], headers={"Accept": "application/json"}).status_code == 200
    except httpx.HTTPError:
        return False


def greenhouse_by_name(http: httpx.Client, name: str) -> str | None:
    """Try the obvious board names on Greenhouse's public API; accept one only if the board carries this name."""
    key = normalize_company(name) or ""
    for slug in dict.fromkeys([key.replace(" ", ""), key.replace(" ", "-")]):
        if not slug:
            continue
        try:
            http_mod.pace("research:greenhouse", 30)
            res = http.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}", headers={"Accept": "application/json"})
        except httpx.HTTPError:
            continue
        if res.status_code == 200 and normalize_company(res.json().get("name")) == key:
            return slug
    return None


def research(db: Session, c: Company, http: httpx.Client, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    r = dict(c.research or {})
    errors: list[str] = []
    pages: list[tuple[str, str]] = []  # (url, html) of the company's own pages we read

    if c.website:
        res, err = get_page(http, c.website)
        if err:
            errors.append(f"Website: {err}")
        elif name_on_page(c.name, res.text):
            final = str(res.url)
            pages.append((final, res.text))
            r.update(website_verified=True, website_source=final, website_checked_at=now.isoformat())
            meta = _meta(res.text)
            desc = meta.get("description") or meta.get("og:description")
            if desc:
                c.description = desc[:600]
                r["description_source"] = final
            li = LINKEDIN_COMPANY.search(res.text)
            if li and not c.linkedin_url:
                c.linkedin_url = li.group(0).rstrip("/")
                r["linkedin_source"] = final
            careers = find_careers(final, res.text)
            if careers and not c.careers_url:
                c.careers_url = careers[:800]
                r["careers_source"] = final
        else:
            r.update(website_verified=False, website_checked_at=now.isoformat())
            errors.append("Website loads but does not show the company's name, so it was not confirmed")

    if c.careers_url and r.get("careers_source") and not find_ats(c.careers_url):
        res, err = get_page(http, c.careers_url)
        if err:
            errors.append(f"Careers page: {err}")
        else:
            pages.append((str(res.url), res.text))

    if not c.ats_type:
        found = None
        for url, html in [(c.careers_url or "", c.careers_url or ""), *pages]:
            hit = find_ats(html)
            if hit and ats_board_works(http, *hit):
                found = (*hit, url or "careers link")
                break
        if found is None:
            slug = greenhouse_by_name(http, c.name)
            if slug:
                found = ("greenhouse", slug, "Greenhouse public API (board name matches the company)")
        if found:
            c.ats_type, c.ats_slug = found[0], found[1][:120]
            r["ats_source"] = found[2]

    r["errors"] = errors
    c.research = r
    c.last_researched_at = now
    db.flush()
    return {"company": c.name, "website_verified": r.get("website_verified"), "careers_url": c.careers_url,
            "ats": c.ats_type, "errors": errors}


def run(db: Session, trigger: str = "manual", user_id=None, company_ids: list | None = None, limit: int = 30) -> dict:
    with agent_run(db, "company_research", trigger, user_id,
                   {"company_ids": [str(i) for i in company_ids or []] or "due", "limit": limit}) as r:
        q = select(Company)
        q = q.where(Company.id.in_(company_ids)) if company_ids else \
            q.order_by(Company.last_researched_at.asc().nulls_first(), Company.is_seed.desc()).limit(limit)
        results = []
        with http_mod.client() as http:
            for c in db.scalars(q).all():
                if budget.expired(30):
                    r.warnings = [*r.warnings, "Stopped at the time limit; the rest go first next run"]
                    break
                results.append(research(db, c, http))
                r.items_processed += 1
        summary = {"researched": len(results), "websites_confirmed": sum(1 for x in results if x["website_verified"]),
                   "boards_found": sum(1 for x in results if x["ats"]),
                   "with_errors": sum(1 for x in results if x["errors"])}
        r.output_summary = summary
        out = {**summary, "run_id": str(r.id), "results": results}
    return out
