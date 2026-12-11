"""Phase 6: connectors (mocked HTTP), ingestion, discovery runs, Boolean search and the jobs API."""
import uuid

import httpx
import pytest
import respx
from sqlalchemy import select

from app.agents import remote
from app.db.session import SessionLocal
from app.integrations.catalog import SOURCES_BY_KEY
from app.integrations.sources.base import RawJob, html_to_text
from app.models import AgentRun, Job, JobHistory, JobSource
from app.models.enums import WorkArrangement
from app.services import discovery, ingest
from app.services.boolean_query import QueryError, parse
from app.services.source_registry import sync_sources
from tests.test_auth import bearer, register

API = "/api/v1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.sources.base.pace", lambda *a, **k: None)
    from app.core.config import get_settings
    s = get_settings()
    for k in ("serpapi_api_key", "tavily_api_key", "adzuna_app_id", "adzuna_app_key", "reliefweb_appname",
              "himalayas_api_key"):
        monkeypatch.setattr(s, k, None)


def _w():
    return "zq" + uuid.uuid4().hex[:8]


def _fresh_source(db, key):
    """Sync the registry and reset one source so tests don't depend on each other."""
    sync_sources(db)
    row = db.scalar(select(JobSource).where(JobSource.key == key))
    row.last_run_at, row.consecutive_failures = None, 0
    db.commit()
    return row


def _connector(key, config=None):
    from app.integrations import http
    return discovery.make_connector(SOURCES_BY_KEY[key], http.client(), config or {})


# ---------------------------------------------------------------- helpers

def test_html_to_text_strips_markup_and_keeps_structure():
    t = html_to_text("<p>Hello <b>world</b></p><ul><li>MRV</li><li>GHG</li></ul><script>alert(1)</script>")
    assert t == "Hello world\n\n- MRV\n- GHG"
    assert html_to_text("&lt;p&gt;Escaped &amp; fine&lt;/p&gt;") == "Escaped & fine"
    assert html_to_text("<ul><li><p>Lead MRV work</p></li><li><p>Write reports</p></li></ul>") == "- Lead MRV work\n- Write reports"


def test_normalize_url_drops_tracking():
    assert ingest.normalize_url("https://www.Example.org/jobs/1/?utm_source=x&id=2&gh_src=abc#top") == \
        "example.org/jobs/1?id=2"


@pytest.mark.parametrize("q,ok", [('carbon AND (MRV OR "soil carbon") NOT intern', True), ("carbon -senior", True),
                                  ("(carbon", False), ("NOT intern", False), ("carbon AND", False), ("x" * 301, False)])
def test_boolean_parser(q, ok):
    if ok:
        assert parse(q) is not None
    else:
        with pytest.raises(QueryError):
            parse(q)


def test_remote_agent_ignores_remote_sensing_and_loose_mentions():
    assert remote.assess("GIS Analyst", "Pune, India", "Remote sensing of soil carbon.")["work_arrangement"] == \
        WorkArrangement.unknown
    r = remote.assess("Partnerships Manager", "London", "Not for you if: you want a remote job.")
    assert r["work_arrangement"] == WorkArrangement.unknown
    r = remote.assess("Analyst", "Berlin", "Great team.", None, WorkArrangement.hybrid)
    assert r["work_arrangement"] == WorkArrangement.hybrid and r["india_eligible"] is False


# ---------------------------------------------------------------- connectors

@respx.mock
def test_remoteok_connector():
    respx.get("https://remoteok.com/api").mock(return_value=httpx.Response(200, json=[
        {"legal": "terms"},
        {"id": "1", "position": "Carbon Analyst", "company": "Acme", "location": "Worldwide",
         "description": "<p>MRV work</p>", "epoch": 1796000000, "salary_min": 50000, "salary_max": 0,
         "url": "https://remoteok.com/remote-jobs/1", "tags": ["climate"]}]))
    [j] = list(_connector("remoteok").fetch([]))
    assert (j.title, j.company_name, j.description, j.salary_min, j.salary_max, j.salary_currency) == \
        ("Carbon Analyst", "Acme", "MRV work", 50000.0, None, "USD")
    assert j.arrangement_hint == WorkArrangement.remote


@respx.mock
def test_wwr_rss_connector():
    rss = """<?xml version="1.0"?><rss version="2.0"><channel><item><title>Acme: ESG Analyst</title>
    <region>Anywhere in the World</region><type>Full-Time</type><link>https://weworkremotely.com/x</link>
    <guid>https://weworkremotely.com/x</guid><description>&lt;p&gt;ESG reporting&lt;/p&gt;</description>
    <pubDate>Mon, 30 Nov 2026 10:00:00 +0000</pubDate></item></channel></rss>"""
    respx.get("https://weworkremotely.com/remote-jobs.rss").mock(return_value=httpx.Response(200, text=rss))
    [j] = list(_connector("weworkremotely").fetch([]))
    assert (j.company_name, j.title, j.location_raw) == ("Acme", "ESG Analyst", "Remote (Anywhere in the World)")
    assert j.posted_at.year == 2026 and j.employment_type.value == "full_time"


@respx.mock
def test_himalayas_reports_rate_limit_honestly():
    respx.get(url__startswith="https://himalayas.app/jobs/api/search").mock(
        return_value=httpx.Response(200, json={"ok": False, "errors": "Rate limit reached."}))
    with pytest.raises(Exception, match="Rate limit"):
        list(_connector("himalayas").fetch(["carbon"]))


@respx.mock
def test_ats_connector_reads_all_three_platforms():
    board = [{"ats": "greenhouse", "slug": "g1", "company": "G Co", "sector": "cdr"},
             {"ats": "lever", "slug": "l1", "company": "L Co", "sector": "carbon"},
             {"ats": "ashby", "slug": "a1", "company": "A Co", "sector": "esg"}]
    respx.get("https://boards-api.greenhouse.io/v1/boards/g1/jobs").mock(return_value=httpx.Response(200, json={
        "jobs": [{"id": 7, "title": "Engineer", "absolute_url": "https://boards.greenhouse.io/g1/jobs/7",
                  "location": {"name": "Remote"}, "content": "&lt;p&gt;Build DAC&lt;/p&gt;"}]}))
    respx.get("https://api.lever.co/v0/postings/l1").mock(return_value=httpx.Response(200, json=[
        {"id": "x", "text": "Analyst", "hostedUrl": "https://jobs.lever.co/l1/x", "workplaceType": "hybrid",
         "categories": {"location": "London", "commitment": "Full-time"}, "descriptionPlain": "Carbon credits",
         "salaryRange": {"min": 40000, "max": 50000, "currency": "GBP", "interval": "per-year-salary"}}]))
    respx.get("https://api.ashbyhq.com/posting-api/job-board/a1").mock(return_value=httpx.Response(200, json={
        "jobs": [{"id": "y", "title": "ESG Lead", "jobUrl": "https://jobs.ashbyhq.com/a1/y", "location": "Berlin",
                  "isRemote": True, "descriptionPlain": "ESG", "employmentType": "FullTime"},
                 {"id": "z", "title": "Hidden", "jobUrl": "https://jobs.ashbyhq.com/a1/z", "isListed": False}]}))
    respx.get(url__regex=r"https://(boards-api\.greenhouse\.io|api\.lever\.co|api\.ashbyhq\.com)/.*").mock(
        return_value=httpx.Response(404))
    conn = _connector("ats_boards")
    conn.boards = lambda: board
    jobs = {j.company_name: j for j in conn.fetch([])}
    assert set(jobs) == {"G Co", "L Co", "A Co"}
    assert jobs["G Co"].description == "Build DAC" and jobs["G Co"].company_is_climate
    assert jobs["L Co"].arrangement_hint == WorkArrangement.hybrid and jobs["L Co"].salary_period == "annual"
    assert jobs["A Co"].arrangement_hint == WorkArrangement.remote and jobs["A Co"].employment_type.value == "full_time"


@respx.mock
def test_adzuna_drops_predicted_salaries(monkeypatch):
    from pydantic import SecretStr

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "adzuna_app_id", "id")
    monkeypatch.setattr(get_settings(), "adzuna_app_key", SecretStr("key"))
    respx.get(url__startswith="https://api.adzuna.com/").mock(return_value=httpx.Response(200, json={"results": [
        {"id": 1, "title": "ESG Analyst", "company": {"display_name": "A"}, "redirect_url": "https://adzuna.in/1",
         "salary_min": 900000, "salary_max": 900000, "salary_is_predicted": "1", "description": "ESG"},
        {"id": 2, "title": "Carbon Analyst", "company": {"display_name": "B"}, "redirect_url": "https://adzuna.in/2",
         "salary_min": 800000, "salary_max": 1200000, "salary_is_predicted": "0", "description": "Carbon"}]}))
    jobs = {j.title: j for j in _connector("adzuna", {"countries": ["in"]}).fetch(["esg"])}
    assert jobs["ESG Analyst"].salary_min is None
    assert jobs["Carbon Analyst"].salary_min == 800000 and jobs["Carbon Analyst"].salary_currency == "INR"


@respx.mock
def test_google_jobs_links_to_listed_apply_page(monkeypatch):
    from pydantic import SecretStr

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "serpapi_api_key", SecretStr("k"))
    respx.get(url__startswith="https://serpapi.com/search.json").mock(return_value=httpx.Response(200, json={
        "jobs_results": [{"title": "MRV Analyst", "company_name": "C", "location": "Bengaluru, India",
                          "job_id": "abc", "via": "LinkedIn", "description": "MRV",
                          "detected_extensions": {"posted_at": "3 days ago", "schedule_type": "Full-time"},
                          "apply_options": [{"title": "LinkedIn", "link": "https://www.linkedin.com/jobs/view/1"}]}]}))
    jobs = list(_connector("google_jobs", {"locations": ["India"]}).fetch(["mrv"]))
    assert jobs[0].source_url == "https://www.linkedin.com/jobs/view/1" and jobs[0].tags == ["via LinkedIn"]
    assert jobs[0].posted_at is not None


@respx.mock
def test_google_jobs_always_sends_location_and_drops_jobs_word(monkeypatch):
    from pydantic import SecretStr

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "serpapi_api_key", SecretStr("k"))
    route = respx.get(url__startswith="https://serpapi.com/search.json").mock(
        return_value=httpx.Response(200, json={"jobs_results": []}))
    list(_connector("google_jobs", {}).fetch(["carbon markets jobs"]))
    sent = [(c.request.url.params["q"], c.request.url.params.get("location")) for c in route.calls]
    assert sent == [("carbon markets", "India"), ("carbon markets", "United States")]


@respx.mock
def test_site_search_marks_leads_for_verification(monkeypatch):
    from pydantic import SecretStr

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "tavily_api_key", SecretStr("k"))
    route = respx.post("https://api.tavily.com/search").mock(return_value=httpx.Response(200, json={"results": [
        {"title": "Climate Specialist", "url": "https://jobs.undp.org/cj_view_job.cfm?job_id=1&x=jobs/",
         "content": "UNDP climate"},
        {"title": "About us", "url": "https://www.undp.org/about", "content": "no"},
        {"title": "Carbon Analyst", "url": "https://www.undp.org/careers/vacancies/123", "content": "carbon"}]}))
    jobs = list(_connector("undp").fetch(["carbon"]))
    assert [j.title for j in jobs] == ["Carbon Analyst"]
    assert jobs[0].company_name == "UNDP" and jobs[0].needs_verification
    assert route.calls[0].request.headers["authorization"] == "Bearer k"


@pytest.mark.parametrize("key", ["adzuna", "google_jobs", "tavily", "reliefweb", "climatebase"])
def test_key_gated_connectors_refuse_without_keys(key):
    from app.integrations.sources.base import NotConfigured
    with pytest.raises(NotConfigured):
        list(_connector(key).fetch(["carbon"]))


# ---------------------------------------------------------------- ingestion

def _raw(**kw):
    w = kw.pop("w", _w())
    d = {"external_id": w, "title": f"Carbon Markets Analyst {w}", "company_name": "Acme",
         "source_url": f"https://example.com/jobs/{w}", "description": "Verra VCS and MRV for carbon credits.",
         "location_raw": "Remote (India)"}
    d.update(kw)
    return RawJob(**d)


def test_ingest_creates_updates_and_records_history():
    with SessionLocal() as db:
        src = _fresh_source(db, "remoteok")
        w = _w()
        assert ingest.ingest(db, src, _raw(w=w)) == "created"
        assert ingest.ingest(db, src, _raw(w=w)) == "unchanged"
        assert ingest.ingest(db, src, _raw(w=w, location_raw="Remote (Kenya)")) == "updated"
        job = db.scalar(select(Job).where(Job.source_id == src.id, Job.external_id == w))
        hist = db.scalars(select(JobHistory).where(JobHistory.job_id == job.id)).all()
        assert hist and "location_raw" in hist[0].changes
        assert job.categories and "carbon" in job.categories
        assert job.india_eligible is False and job.salary_source.value == "not_disclosed"
        db.rollback()


def test_ingest_skips_non_climate_jobs_from_general_boards_but_keeps_climate_employers():
    with SessionLocal() as db:
        src = _fresh_source(db, "remoteok")
        boilerplate = "We sell software. We care about sustainability and recycling."
        assert ingest.ingest(db, src, _raw(title="Backend Engineer", description=boilerplate)) == "not_climate"
        assert ingest.ingest(db, src, _raw(title="Backend Engineer", description=boilerplate,
                                           company_is_climate=True, sector_hint="cdr")) == "created"
        db.rollback()


def test_ingest_links_exact_duplicates_across_sources():
    with SessionLocal() as db:
        a, b = _fresh_source(db, "remoteok"), _fresh_source(db, "weworkremotely")
        w = _w()
        assert ingest.ingest(db, a, _raw(w=w)) == "created"
        assert ingest.ingest(db, b, _raw(w=w, external_id="other-" + w)) == "duplicate"
        db.rollback()


# ---------------------------------------------------------------- discovery runs

@respx.mock
def test_discovery_run_updates_source_health():
    w = _w()
    respx.get("https://remoteok.com/api").mock(return_value=httpx.Response(200, json=[
        {"legal": "x"}, {"id": w, "position": f"MRV Analyst {w}", "company": "Acme", "location": "Remote",
                         "description": "MRV and GHG accounting for carbon projects", "url": f"https://remoteok.com/{w}"},
        {"id": w + "b", "position": "Sales Rep", "company": "Acme", "description": "Sell", "url": "https://remoteok.com/b"}]))
    with SessionLocal() as db:
        _fresh_source(db, "remoteok")
        out = discovery.run_source(db, "remoteok", "manual")
        assert out["created"] == 1 and out["not_climate"] == 1 and out["error"] is None
        row = db.scalar(select(JobSource).where(JobSource.key == "remoteok"))
        assert row.last_success_at and row.consecutive_failures == 0
        again = discovery.run_source(db, "remoteok", "manual")
        assert again["skipped"] and "Ran recently" in again["reason"]
        run = db.get(AgentRun, uuid.UUID(out["run_id"]))
        assert run.agent == "discovery" and run.status == "succeeded"


@respx.mock
def test_discovery_failure_is_logged_and_counted():
    respx.get("https://remoteok.com/api").mock(return_value=httpx.Response(503))
    with SessionLocal() as db:
        _fresh_source(db, "remoteok")
        out = discovery.run_source(db, "remoteok", "manual", force=True)
        assert "HTTP 503" in out["error"]
        row = db.scalar(select(JobSource).where(JobSource.key == "remoteok"))
        assert row.consecutive_failures == 1 and "503" in row.last_error
        assert db.get(AgentRun, uuid.UUID(out["run_id"])).status == "failed"
        row.consecutive_failures = 0
        db.commit()


def test_remotive_is_off_by_default_and_unusable_sources_cannot_run():
    with SessionLocal() as db:
        sync_sources(db)
        row = db.scalar(select(JobSource).where(JobSource.key == "remotive"))
        assert row.enabled is False and "sign-ups" in row.terms_notes
        with pytest.raises(discovery.SourceUnavailable):
            discovery.run_source(db, "remotive")
        with pytest.raises(discovery.SourceUnavailable):
            discovery.run_source(db, "linkedin")


# ---------------------------------------------------------------- API

def _store(db, **kw):
    src = _fresh_source(db, "remoteok")
    ingest.ingest(db, src, _raw(**kw))
    db.commit()


def test_jobs_api_search_filters_and_detail(client):
    _, r = register(client)
    h = bearer(r)
    w = _w()
    with SessionLocal() as db:
        _store(db, w=w + "a", title=f"Soil Carbon MRV Analyst {w}", location_raw="Remote (India)")
        _store(db, w=w + "b", title=f"Carbon Markets Lead {w}", location_raw="Remote (United States)")
        _store(db, w=w + "c", title=f"Senior Soil Carbon MRV Analyst {w}", location_raw="Remote (India)")
    res = client.get(f"{API}/jobs", params={"q": f'{w} AND soil -senior'}, headers=h).json()
    assert [i["title"] for i in res["items"]] == [f"Soil Carbon MRV Analyst {w}"]
    assert res["items"][0]["source"]["key"] == "remoteok" and res["items"][0]["source"]["follow_link"] is True
    res = client.get(f"{API}/jobs", params={"q": w, "india_eligible": "true"}, headers=h).json()
    assert {i["title"] for i in res["items"]} == {f"Soil Carbon MRV Analyst {w}", f"Senior Soil Carbon MRV Analyst {w}"}
    assert client.get(f"{API}/jobs", params={"q": "(carbon"}, headers=h).status_code == 422
    jid = res["items"][0]["id"]
    d = client.get(f"{API}/jobs/{jid}", headers=h).json()
    assert d["description"] and d["salary"] == "Not disclosed" and d["category_evidence"]
    assert client.get(f"{API}/jobs/{uuid.uuid4()}", headers=h).status_code == 404
    assert client.get(f"{API}/jobs/facets", headers=h).json()["total"] >= 3
    client.cookies.clear()
    assert client.get(f"{API}/jobs").status_code == 401


def test_discovery_endpoint_is_admin_only(client, monkeypatch):
    from app.core.config import get_settings
    _, r = register(client)
    assert client.post(f"{API}/discovery/run", json={}, headers=bearer(r)).status_code == 403
    email = f"admin-{uuid.uuid4().hex[:6]}@example.org"
    monkeypatch.setattr(get_settings(), "admin_emails", [email])
    _, a = register(client, email)
    from app.workers import jobs
    monkeypatch.setitem(jobs.JOBS, "discovery", lambda **k: {})
    assert client.post(f"{API}/discovery/run", json={"sources": ["nope"]}, headers=bearer(a)).status_code == 422
    assert client.post(f"{API}/discovery/run", json={"sources": ["remoteok"]}, headers=bearer(a)).status_code == 202
