"""Phase 8: company database, research with sources, Potential Employers and recruiter contacts."""
import uuid

import httpx
import pytest
import respx
from sqlalchemy import select

from app.agents import company_research, recruiters
from app.db.session import SessionLocal
from app.integrations import http
from app.models import Company, Job, Recruiter
from app.models.enums import ContactVerification
from app.services import companies as svc
from app.services.discovery import company_boards
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register

API = "/api/v1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.http.pace", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.http.robots_allowed", lambda *a, **k: True)


def _company(**kw):
    name = kw.pop("name", f"Testco {uuid.uuid4().hex[:6]}")
    with SessionLocal() as db:
        c = svc.get_or_create(db, name, "test")
        for k, v in kw.items():
            setattr(c, k, v)
        db.commit()
        return c.id, name


def _research(cid):
    with SessionLocal() as db, http.client() as h:
        out = company_research.research(db, db.get(Company, cid), h)
        db.commit()
        return out, db.get(Company, cid)


# ---------------------------------------------------------------- database

def test_watch_list_seed_is_idempotent_and_unverified():
    with SessionLocal() as db:
        svc.sync_seed(db)
        db.commit()
        again = svc.sync_seed(db)
        db.commit()
        assert again["added"] == 0
        verra = db.scalar(select(Company).where(Company.normalized_name == "verra"))
        assert verra.is_seed and "carbon" in verra.categories
        assert verra.research["website_verified"] is False and verra.description is None
        charm = db.scalar(select(Company).where(Company.normalized_name == "charm industrial"))
        assert charm.ats_type == "lever" and "public job board API" in charm.research["ats_source"]


def test_jobs_are_linked_to_companies():
    name = f"Linkco {uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        src = fixture_source(db)
        job = fixture_job(db, src, company_name=f"{name} GmbH")
        db.commit()
        svc.link_jobs(db)
        db.commit()
        c = db.get(Company, job.company_id)
        assert c.name == f"{name} GmbH" and c.discovered_via.startswith("job listing on")


def test_researched_boards_feed_discovery():
    _, name = _company(ats_type="greenhouse", ats_slug=f"slug{uuid.uuid4().hex[:6]}")
    with SessionLocal() as db:
        board = next(b for b in company_boards(db) if b["company"] == name)
    assert board["climate"] is False  # not on the watch list: only climate roles are kept


# ---------------------------------------------------------------- research

HOME = """<html><head><title>{name} | Soil carbon</title>
<meta name="description" content="{name} builds soil carbon projects with farmers."></head>
<body><a href="/about">About</a><a href="/careers">Careers</a>
<a href="https://www.linkedin.com/company/{slug}/">LinkedIn</a></body></html>"""


@respx.mock
def test_research_stores_facts_with_sources():
    slug = f"t{uuid.uuid4().hex[:8]}"
    cid, name = _company(website=f"https://{slug}.example/")
    respx.get(f"https://{slug}.example/").mock(return_value=httpx.Response(200, text=HOME.format(name=name, slug=slug)))
    respx.get(f"https://{slug}.example/careers").mock(return_value=httpx.Response(
        200, text=f'<a href="https://jobs.lever.co/{slug}">Open roles</a>'))
    respx.get(f"https://api.lever.co/v0/postings/{slug}?mode=json").mock(return_value=httpx.Response(200, json=[]))
    respx.get(url__startswith="https://boards-api.greenhouse.io").mock(return_value=httpx.Response(404))
    out, c = _research(cid)
    assert out["website_verified"] and out["errors"] == []
    assert c.description.startswith(name) and c.research["description_source"] == f"https://{slug}.example/"
    assert c.careers_url == f"https://{slug}.example/careers"
    assert c.linkedin_url == f"https://www.linkedin.com/company/{slug}"
    assert (c.ats_type, c.ats_slug) == ("lever", slug) and c.research["ats_source"].endswith("/careers")


@respx.mock
def test_website_without_the_name_is_not_confirmed():
    slug = f"t{uuid.uuid4().hex[:8]}"
    cid, _ = _company(website=f"https://{slug}.example/")
    respx.get(f"https://{slug}.example/").mock(return_value=httpx.Response(
        200, text="<title>Domain for sale</title><meta name='description' content='Buy this domain'>"))
    respx.get(url__startswith="https://boards-api.greenhouse.io").mock(return_value=httpx.Response(404))
    out, c = _research(cid)
    assert out["website_verified"] is False and c.description is None and "not confirmed" in out["errors"][0]


@respx.mock
def test_greenhouse_board_needs_the_same_name():
    cid, _ = _company(name="Biochar Works Ltd")
    respx.get("https://boards-api.greenhouse.io/v1/boards/biocharworks").mock(
        return_value=httpx.Response(200, json={"name": "Some Other Company"}))
    respx.get("https://boards-api.greenhouse.io/v1/boards/biochar-works").mock(return_value=httpx.Response(404))
    _, c = _research(cid)
    assert c.ats_type is None
    respx.get("https://boards-api.greenhouse.io/v1/boards/biocharworks").mock(
        return_value=httpx.Response(200, json={"name": "Biochar Works"}))
    _, c = _research(cid)
    assert (c.ats_type, c.ats_slug) == ("greenhouse", "biocharworks")


def test_sites_that_forbid_bots_are_not_loaded():
    cid, _ = _company(website="https://www.linkedin.com/company/x")
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__regex=r"https://www\.linkedin\.com/.*").mock(return_value=httpx.Response(200))
        mock.get(url__startswith="https://boards-api.greenhouse.io").mock(return_value=httpx.Response(404))
        out, _ = _research(cid)
    assert not route.called and "does not allow" in out["errors"][0]


# ---------------------------------------------------------------- recruiters

def test_contacts_come_only_from_the_page():
    text = ("Questions? Contact Priya Sharma (priya.sharma@acme-carbon.com), Talent Acquisition Lead, "
            "https://www.linkedin.com/in/priya-sharma-123. Or write to careers@acme-carbon.com. "
            "Do not send to someone@gmail.com.")
    found = {c["email"]: c for c in recruiters.contacts_in(text, "acme-carbon.com")}
    assert set(found) == {"priya.sharma@acme-carbon.com", "careers@acme-carbon.com"}
    p = found["priya.sharma@acme-carbon.com"]
    assert p["name"] == "Priya Sharma" and p["on_company_domain"] and "Talent acquisition" in p["designation"]
    assert p["linkedin_url"] == "https://www.linkedin.com/in/priya-sharma-123"
    inbox = found["careers@acme-carbon.com"]
    assert inbox["name"] is None and inbox["linkedin_url"] is None


def test_no_contact_means_no_recruiter():
    assert recruiters.contacts_in("Apply through our website. We are an equal opportunity employer.", None) == []


def test_recruiters_from_postings_keep_their_source(client):
    _, r = register(client)
    name = f"Rcrt {uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        src = fixture_source(db)
        job = fixture_job(db, src, company_name=name, description="Send your CV to jobs@rcrt.example and mention MRV.")
        db.commit()
        svc.link_jobs(db)
        recruiters.from_jobs(db)
        db.commit()
        rec = db.scalar(select(Recruiter).where(Recruiter.company_id == db.get(Job, job.id).company_id))
        assert rec.name == f"{name} recruitment inbox" and rec.source_url == job.source_url
        assert rec.verification is ContactVerification.verified_public
        company_id = rec.company_id
    body = client.get(f"{API}/recruiters?q={name}", headers=bearer(r)).json()
    assert body["total"] == 1 and body["items"][0]["source_url"].startswith("https://example.org/jobs/")
    detail = client.get(f"{API}/companies/{company_id}", headers=bearer(r)).json()
    assert detail["recruiters"][0]["work_email"] == "jobs@rcrt.example" and detail["open_jobs"] == 1


# ---------------------------------------------------------------- API

def test_potential_employers_include_companies_without_roles(client):
    _, r = register(client)
    h = bearer(r)
    assert client.get(f"{API}/companies/potential", headers=h).status_code == 404
    client.post(f"{API}/profiles/demo", headers=h)
    name = f"Quiet Soil Carbon {uuid.uuid4().hex[:6]}"
    _company(name=name, categories=["agriculture", "carbon"])
    _company(name=f"Offshore Wind {uuid.uuid4().hex[:6]}", categories=["renewable_energy"])
    body = client.get(f"{API}/companies/potential?limit=200", headers=h).json()
    names = {i["name"]: i for i in body["items"]}
    quiet = names[name]
    assert quiet["open_jobs"] == 0 and "No open roles found right now" in quiet["reasons"]
    assert "proactively" in quiet["suggested_action"]
    assert not any(k.startswith("Offshore Wind") for k in names)


def test_company_facts_need_a_source(client):
    _, r = register(client)
    cid, _ = _company(website="https://unchecked.example", description="Made-up text without a source",
                      research={"website_verified": False, "website_source": "GreenHire watch list (not checked yet)"})
    body = client.get(f"{API}/companies/{cid}", headers=bearer(r)).json()
    assert body["description"] is None
    assert body["facts"] == [{"field": "Website", "value": "https://unchecked.example",
                              "source": "GreenHire watch list (not checked yet)", "verified": False}]


def test_company_list_and_admin_only_runs(client):
    _, r = register(client)
    h = bearer(r)
    body = client.get(f"{API}/companies?watch_list=true", headers=h).json()
    assert body["total"] >= 22 and all(i["is_watch_list"] for i in body["items"])
    assert client.post(f"{API}/companies/sync", headers=h).status_code == 403
    assert client.post(f"{API}/companies/research/run", headers=h, json={}).status_code == 403
