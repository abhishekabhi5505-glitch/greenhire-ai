"""Phase 7: verification with stored evidence, cross-source dedupe and explainable match scores."""
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select

from app.agents import verification
from app.db.session import SessionLocal
from app.models import CandidateProfile, Job, JobSource, JobVerification
from app.models.enums import ExperienceLevel, RemoteScope, SourceKind, VerificationStatus, WorkArrangement
from app.services import ingest, matching
from app.services.source_registry import sync_sources
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register
from tests.test_jobs import _raw

API = "/api/v1"
V = VerificationStatus


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.jobs.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.http.pace", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.http.robots_allowed", lambda *a, **k: True)


def _job(**kw):
    with SessionLocal() as db:
        src = fixture_source(db)
        if kw.pop("kind", None) == "search":
            src.kind = SourceKind.search
        job = fixture_job(db, src, **kw)
        db.commit()
        return job.id


def _verify(job_id):
    with SessionLocal() as db:
        from app.integrations import http
        with http.client() as c:
            rec = verification.verify(db, db.get(Job, job_id), c)
        db.commit()
        return rec.result_status, rec.method, rec.evidence, rec.suspicious_flags


# ---------------------------------------------------------------- verification

@respx.mock
def test_page_with_title_is_verified_open_and_recorded():
    jid = _job(title="Biochar Project Manager", kind="search", source_url="https://jobs.example.org/a")
    respx.get("https://jobs.example.org/a").mock(return_value=httpx.Response(
        200, text="<html><h1>Biochar Project Manager</h1><p>Apply below</p></html>"))
    status, method, ev, _ = _verify(jid)
    assert status is V.verified_open and method == "http_check" and ev["previous_status"] == "open_unverified"
    with SessionLocal() as db:
        assert db.get(Job, jid).verification_status is V.verified_open
        assert db.scalar(select(JobVerification).where(JobVerification.job_id == jid)).http_status == 200


@respx.mock
def test_404_means_removed_and_closed_text_means_expired():
    a = _job(kind="search", source_url="https://jobs.example.org/gone")
    b = _job(title="MRV Analyst", kind="search", source_url="https://jobs.example.org/closed")
    respx.get("https://jobs.example.org/gone").mock(return_value=httpx.Response(404))
    respx.get("https://jobs.example.org/closed").mock(return_value=httpx.Response(
        200, text="<h1>MRV Analyst</h1><p>Sorry, this position has been filled.</p>"))
    assert _verify(a)[0] is V.removed
    status, _, ev, _ = _verify(b)
    assert status is V.expired and "position has been filled" in ev["snippet"]


@respx.mock
def test_greenhouse_error_redirect_means_removed():
    jid = _job(kind="search", source_url="https://boards.greenhouse.io/acme/jobs/1")
    respx.get("https://boards.greenhouse.io/acme/jobs/1").mock(return_value=httpx.Response(
        302, headers={"Location": "https://boards.greenhouse.io/acme?error=true"}))
    respx.get("https://boards.greenhouse.io/acme?error=true").mock(return_value=httpx.Response(200, text="Jobs"))
    assert _verify(jid)[0] is V.removed


@respx.mock
def test_errors_and_unclear_pages_keep_the_status():
    a = _job(kind="search", source_url="https://jobs.example.org/blocked")
    b = _job(title="Carbon Analyst", kind="search", source_url="https://jobs.example.org/js")
    respx.get("https://jobs.example.org/blocked").mock(return_value=httpx.Response(403))
    respx.get("https://jobs.example.org/js").mock(return_value=httpx.Response(200, text="<div id=root></div>"))
    assert _verify(a)[0] is V.open_unverified
    status, _, ev, _ = _verify(b)
    assert status is V.open_unverified and "JavaScript" in ev["reason"]


def test_sites_that_forbid_bots_are_never_loaded():
    jid = _job(kind="search", source_url="https://www.linkedin.com/jobs/view/123")
    with respx.mock(assert_all_called=False) as mock:
        route = mock.get(url__regex=r".*").mock(return_value=httpx.Response(200))
        status, method, ev, _ = _verify(jid)
    assert not route.called and method == "skipped" and status is V.open_unverified
    assert "does not allow automated checks" in ev["reason"]


def test_deadlines_and_fresh_api_listings():
    now = datetime.now(UTC)
    past = _job(deadline_at=now - timedelta(days=1))
    listed = _job(last_seen_at=now - timedelta(hours=2))
    soon = _job(last_seen_at=now - timedelta(hours=2), deadline_at=now + timedelta(days=3))
    assert _verify(past)[0] is V.expired
    status, method, ev, _ = _verify(listed)
    assert status is V.verified_open and method == "source_api" and "Still listed" in ev["reason"]
    assert _verify(soon)[0] is V.closing_soon


def test_suspicious_signs_are_flagged():
    jid = _job(company_name="Not stated", last_seen_at=datetime.now(UTC),
               description="Pay a refundable deposit of 2000. Send CV to hiring.desk@gmail.com")
    flags = _verify(jid)[3]
    assert len(flags) == 3


def test_jobs_dropped_from_an_employer_board_are_removed():
    from app.services.discovery import mark_unlisted
    with SessionLocal() as db:
        src = fixture_source(db)
        src.kind = SourceKind.ats
        old = fixture_job(db, src, company_name="Boardco", last_seen_at=datetime.now(UTC) - timedelta(days=2))
        other = fixture_job(db, src, company_name="Elsewhere", last_seen_at=datetime.now(UTC) - timedelta(days=2))
        assert mark_unlisted(db, src, ["Boardco"], datetime.now(UTC) - timedelta(minutes=1)) == 1
        db.commit()
        assert old.verification_status is V.removed and other.verification_status is V.open_unverified
        rec = db.scalar(select(JobVerification).where(JobVerification.job_id == old.id))
        assert rec.method == "source_api" and "No longer listed" in rec.evidence["reason"]


def test_verify_endpoint(client):
    _, r = register(client)
    jid = _job(last_seen_at=datetime.now(UTC))
    res = client.post(f"{API}/jobs/{jid}/verify", headers=bearer(r))
    assert res.status_code == 200 and res.json()["verification_status"] == "verified_open"
    detail = client.get(f"{API}/jobs/{jid}", headers=bearer(r)).json()
    assert detail["verifications"][0]["method"] == "source_api"


# ---------------------------------------------------------------- dedupe

def test_same_job_on_two_boards_is_linked():
    co = f"Ceezer {uuid.uuid4().hex[:6]}"
    with SessionLocal() as db:
        sync_sources(db)
        a = db.scalar(select(JobSource).where(JobSource.key == "himalayas"))
        b = db.scalar(select(JobSource).where(JobSource.key == "arbeitnow"))
        w = uuid.uuid4().hex[:6]
        assert ingest.ingest(db, a, _raw(external_id=f"a{w}", title=f"Climate Strategy Consultant {w} (f/d/m)",
                                         company_name=co.upper() + " GmbH", location_raw="Remote (Germany)",
                                         source_url=f"https://a.example/{w}"), keep_non_climate=True) == "created"
        assert ingest.ingest(db, b, _raw(external_id=f"b{w}", title=f"Climate Strategy Consultant {w} (m/w/d)",
                                         company_name=co, location_raw="Berlin",
                                         source_url=f"https://b.example/{w}", description="Different text, carbon credits and MRV."), keep_non_climate=True) == "duplicate"
        # Same title at the same company in another country is a different job
        assert ingest.ingest(db, b, _raw(external_id=f"c{w}", title=f"Climate Strategy Consultant {w}",
                                         company_name=co, location_raw="Bengaluru, India",
                                         source_url=f"https://c.example/{w}", description="Other text, MRV."), keep_non_climate=True) == "created"
        db.rollback()


def test_title_similarity_rules():
    assert ingest.same_title("Senior MRV Analyst (m/w/d)", "Senior MRV Analyst")
    assert not ingest.same_title("MRV Analyst", "Senior MRV Manager")
    assert ingest.normalize_company("Watershed Technology, Inc.") == "watershed technology"


# ---------------------------------------------------------------- matching

def _profile(**kw):
    p = CandidateProfile(user_id=uuid.uuid4(), label="t", country_code="IN", years_experience=3,
                         education=[{"degree": "B.Sc Agriculture graduate", "status": "completed"},
                                    {"degree": "MBA", "status": "in_progress"}],
                         work_preferences={"arrangements": ["remote"]}, headline="Carbon project analyst")
    for k, v in kw.items():
        setattr(p, k, v)
    p.skills = []
    return p


def _j(**kw):
    d = {"title": "MRV Analyst", "skills": [], "categories": ["carbon"], "work_arrangement": WorkArrangement.remote,
         "remote_scope": RemoteScope.worldwide, "eligible_countries": [], "eligible_regions": [], "country_codes": [],
         "india_eligible": True, "experience_level": ExperienceLevel.y2_5, "experience_min_years": 2,
         "description": "A bachelor's degree in environmental science.", "education_requirement": None}
    d.update(kw)
    return Job(**d)


def test_match_parts_and_weights():
    r = matching.compute(_profile(), _j())
    c = r["components"]
    assert c["experience"]["score"] == 100 and c["seniority"]["score"] == 100 and c["location"]["score"] == 100
    assert c["education"]["score"] == 100  # the unfinished MBA is not counted, the finished degree is
    assert c["technical_skills"]["assessed"] is False and "Skills" in r["not_scored"]
    assert r["coverage"] == 75 and 0 <= r["overall_score"] <= 100


def test_unknowns_are_not_scored_and_india_blocks_are_zero():
    r = matching.compute(_profile(years_experience=None), _j(experience_min_years=None, india_eligible=False,
                                                              remote_scope=RemoteScope.country_restricted,
                                                              eligible_countries=["US"]))
    c = r["components"]
    assert c["experience"]["assessed"] is False and c["seniority"]["assessed"] is False
    assert c["location"]["score"] == 0
    assert r["overall_score"] is None and "Not enough information" in r["explanation"]  # only 40% could be judged


def test_master_requirement_with_unfinished_mba():
    c = matching.compute(_profile(), _j(description="Master's degree required"))["components"]
    assert c["education"]["score"] == 50 and "bachelor" in c["education"]["detail"]


def test_weights_change_the_score():
    p, j = _profile(), _j(experience_min_years=6)
    heavy_exp = {"technical_skills": 0, "experience": 100, "education": 0, "industry": 0, "location": 0, "seniority": 0}
    heavy_loc = {**heavy_exp, "experience": 0, "location": 100}
    assert matching.compute(p, j, heavy_exp)["overall_score"] == 50
    assert matching.compute(p, j, heavy_loc)["overall_score"] == 100


def test_match_api_and_sort(client):
    _, r = register(client)
    h = bearer(r)
    assert client.get(f"{API}/jobs?sort=match", headers=h).status_code == 422
    client.post(f"{API}/profiles/demo", headers=h)
    w = "zq" + uuid.uuid4().hex[:8]
    good = _job(title=f"MRV Analyst {w}", skills=["MRV", "GHG Accounting"], categories=["mrv", "carbon"],
                india_eligible=True, remote_scope=RemoteScope.worldwide)
    _job(title=f"Wind Turbine Technician {w}", skills=["Electrical Maintenance"], categories=["renewable_energy"],
         india_eligible=False, remote_scope=RemoteScope.country_restricted, eligible_countries=["US"])
    m = client.get(f"{API}/jobs/{good}/match", headers=h).json()
    assert m["overall_score"] > 60 and "MRV" in m["matching_skills"]
    assert set(m["components"]) == set(matching.DEFAULT_WEIGHTS)
    page = client.get(f"{API}/jobs?q={w}&sort=match", headers=h).json()
    assert [i["title"].split()[0] for i in page["items"]] == ["MRV", "Wind"]
    assert page["items"][0]["match_score"] > page["items"][1]["match_score"]
    # Changing weights recomputes the stored score
    weights = {"technical_skills": 0, "experience": 0, "education": 0, "industry": 0, "location": 100, "seniority": 0}
    assert client.patch(f"{API}/me/preferences", headers=h, json={"scoring_weights": weights}).status_code == 200
    assert client.get(f"{API}/jobs/{good}/match", headers=h).json()["overall_score"] == 100


def test_admin_runs_are_admin_only(client):
    _, r = register(client)
    assert client.post(f"{API}/verification/run", headers=bearer(r), json={}).status_code == 403
    assert client.post(f"{API}/dedupe/run", headers=bearer(r)).status_code == 403
