import pytest
from sqlalchemy import delete

from app.db.session import SessionLocal
from app.models import Application, CandidateProfile, Job, JobMatch, JobSource, SavedJob, User
from app.models.enums import ApplicationStage, ExperienceLevel, VerificationStatus, WorkArrangement
from tests.factories import days_ago, fixture_job, fixture_source
from tests.test_auth import bearer, register


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)


@pytest.fixture()
def clean_jobs():
    with SessionLocal() as db:
        db.execute(delete(Job))
        db.execute(delete(JobSource).where(JobSource.key.like("fixture-%")))
        db.commit()
    yield


def _user_id(db, email):
    return db.query(User).filter(User.email == email).one().id


def test_empty_database_gives_zeroes_not_demo_numbers(client, clean_jobs):
    _, r = register(client)
    body = client.get("/api/v1/stats/overview", headers=bearer(r)).json()
    assert all(v == 0 for v in body["jobs"].values())
    assert all(v == 0 for v in body["me"].values())
    for by in ("country", "industry", "arrangement", "source", "experience"):
        assert client.get(f"/api/v1/stats/breakdown?by={by}", headers=bearer(r)).json() == []
    posted = client.get("/api/v1/stats/breakdown?by=posted", headers=bearer(r)).json()
    assert len(posted) == 30 and sum(p["count"] for p in posted) == 0


def test_counts_match_rows_and_are_isolated(client, clean_jobs):
    email_a, a = register(client)
    _, b = register(client)
    with SessionLocal() as db:
        src = fixture_source(db)
        j1 = fixture_job(db, src, country_codes=["IN"], categories=["carbon", "mrv"],
                         verification_status=VerificationStatus.verified_open, experience_level=ExperienceLevel.y2_5)
        j2 = fixture_job(db, src, country_codes=["IN", "GB"], categories=["esg"],
                         work_arrangement=WorkArrangement.hybrid, discovered_at=days_ago(3), posted_at=days_ago(3))
        fixture_job(db, src, work_arrangement=WorkArrangement.onsite, discovered_at=days_ago(20),
                    verification_status=VerificationStatus.expired)
        fixture_job(db, src, duplicate_of_id=j1.id)  # duplicates never count
        uid = _user_id(db, email_a)
        prof = CandidateProfile(user_id=uid, label="Main")
        db.add(prof)
        db.flush()
        db.add_all([JobMatch(job_id=j1.id, profile_id=prof.id, overall_score=86),
                    JobMatch(job_id=j2.id, profile_id=prof.id, overall_score=55),
                    SavedJob(user_id=uid, job_id=j1.id),
                    Application(user_id=uid, job_id=j1.id, job_title="t", company_name="c",
                                stage=ApplicationStage.interview_scheduled),
                    Application(user_id=uid, job_id=j2.id, job_title="t", company_name="c",
                                stage=ApplicationStage.rejected)])
        db.commit()

    ov = client.get("/api/v1/stats/overview", headers=bearer(a)).json()
    assert ov["jobs"] == {"total": 3, "new_today": 1, "new_this_week": 2, "verified_open": 1,
                          "remote": 1, "hybrid": 1, "onsite": 1, "high_match": 1}
    assert ov["me"] == {"saved_jobs": 1, "applications_submitted": 2, "interviews": 1, "rejections": 1, "offers": 0}

    other = client.get("/api/v1/stats/overview", headers=bearer(b)).json()
    assert other["jobs"]["total"] == 3  # the job pool is shared
    assert all(v == 0 for v in other["me"].values())  # personal figures are not
    assert other["jobs"]["high_match"] == 0

    countries = {r["key"]: r["count"] for r in client.get("/api/v1/stats/breakdown?by=country", headers=bearer(a)).json()}
    assert countries == {"IN": 2, "GB": 1}
    industries = {r["key"]: r["count"] for r in client.get("/api/v1/stats/breakdown?by=industry", headers=bearer(a)).json()}
    assert industries == {"carbon": 1, "mrv": 1, "esg": 1}
    statuses = {r["key"]: r["count"] for r in client.get("/api/v1/stats/breakdown?by=application_status", headers=bearer(a)).json()}
    assert statuses["interview_scheduled"] == 1 and statuses["rejected"] == 1 and len(statuses) == 10
    assert sum(r["count"] for r in client.get("/api/v1/stats/breakdown?by=application_status", headers=bearer(b)).json()) == 0
    posted = client.get("/api/v1/stats/breakdown?by=posted", headers=bearer(a)).json()
    assert sum(p["count"] for p in posted) == 3


def test_long_tail_folds_into_other(client, clean_jobs):
    _, a = register(client)
    with SessionLocal() as db:
        src = fixture_source(db)
        for i in range(8):
            fixture_job(db, src, country_codes=[f"C{i}"])
        db.commit()
    rows = client.get("/api/v1/stats/breakdown?by=country&limit=4", headers=bearer(a)).json()
    assert len(rows) == 4 and rows[-1] == {"key": "other", "count": 5}


def test_bad_breakdown_and_auth(client):
    _, a = register(client)
    assert client.get("/api/v1/stats/breakdown?by=salary", headers=bearer(a)).status_code == 422
    client.cookies.clear()
    assert client.get("/api/v1/stats/overview").status_code == 401


def test_fixtures_hidden_outside_test_env(monkeypatch):
    from app.core.config import get_settings
    from app.services.visibility import visible_jobs
    monkeypatch.setattr(get_settings(), "environment", "production")
    assert "is_fixture" in str(visible_jobs())
    monkeypatch.setattr(get_settings(), "environment", "test")
    assert "is_fixture" not in str(visible_jobs())
