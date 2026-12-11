"""Serverless hosting: time budgets, QStash background jobs, the cron endpoint, CVs kept in the database and
migrations on startup. Docker and Render keep the old behaviour, which the rest of the suite covers."""
import base64
import hashlib
import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import jwt
import pytest
import respx
from pydantic import SecretStr
from sqlalchemy import create_engine, select, text

from app.core import budget
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.integrations.catalog import SOURCES_BY_KEY
from app.models import AgentRun, CVDocument, JobSource, ScheduledTask
from app.models.enums import ScheduleFrequency
from app.services import deferred, discovery, ingest
from app.services.source_registry import sync_sources
from app.workers import jobs
from tests.cv_samples import docx_bytes, pdf_bytes, txt_bytes
from tests.test_auth import bearer, register

API = "/api/v1"
SIGN_KEY = "sig_current_test_key_1234567890abcdef"
NEXT_KEY = "sig_next_test_key_0987654321fedcba12"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for mod in ("app.core.rate_limit", "app.api.routes.profiles", "app.api.routes.notifications"):
        monkeypatch.setattr(f"{mod}.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.integrations.sources.base.pace", lambda *a, **k: None)
    s = get_settings()
    monkeypatch.setattr(s, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(s, "anthropic_api_key", None)
    monkeypatch.setattr(s, "qstash_token", None)
    monkeypatch.setattr(s, "qstash_current_signing_key", SecretStr(SIGN_KEY))
    monkeypatch.setattr(s, "qstash_next_signing_key", SecretStr(NEXT_KEY))
    monkeypatch.setattr(s, "cron_secret", None)
    monkeypatch.setattr(s, "api_public_url", "https://api.example.test")


def _qstash_sig(body: bytes, path: str, key: str = SIGN_KEY, **over) -> str:
    now = int(time.time())
    claims = {"iss": "Upstash", "sub": f"https://api.example.test{path}", "exp": now + 300, "nbf": now,
              "iat": now, "jti": uuid.uuid4().hex,
              "body": base64.urlsafe_b64encode(hashlib.sha256(body).digest()).decode(), **over}
    return jwt.encode(claims, key, algorithm="HS256")


# ---------------------------------------------------------------- settings

def test_serverless_defaults(monkeypatch):
    s = get_settings()
    assert (s.serverless, s.time_budget, s.migrate_on_startup, s.cv_in_database) == (False, None, False, False)
    monkeypatch.setattr(s, "serverless", True)
    assert (s.time_budget, s.migrate_on_startup, s.cv_in_database) == (240, True, True)
    monkeypatch.setattr(s, "task_time_budget_seconds", 100)
    monkeypatch.setattr(s, "cv_storage", "disk")
    monkeypatch.setattr(s, "run_migrations_on_startup", False)
    assert (s.time_budget, s.migrate_on_startup, s.cv_in_database) == (100, False, False)


def test_serverless_caps_uploads_below_the_vercel_body_limit():
    from app.core.config import Settings
    assert Settings(serverless=True, max_upload_mb=10).max_upload_mb == 4
    assert Settings(serverless=True, max_upload_mb=2).max_upload_mb == 2
    assert Settings(serverless=False, max_upload_mb=10).max_upload_mb == 10


def test_public_api_base_falls_back_to_vercel(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "api_public_url", None)
    monkeypatch.delenv("VERCEL_PROJECT_PRODUCTION_URL", raising=False)
    assert s.public_api_base is None and not s.qstash_enabled
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "greenhire-api.vercel.app")
    monkeypatch.setattr(s, "qstash_token", SecretStr("tok"))
    assert s.public_api_base == "https://greenhire-api.vercel.app" and s.qstash_enabled


# ---------------------------------------------------------------- time budget

def test_budget_limits_nest_and_expire():
    assert budget.remaining() is None and not budget.expired(10_000)
    with budget.limit(100):
        assert 99 < budget.remaining() <= 100 and not budget.expired(50) and budget.expired(150)
        with budget.limit(500):  # a looser inner limit never extends the outer one
            assert budget.remaining() <= 100
        with budget.limit(0.01):
            time.sleep(0.02)
            assert budget.expired()
    assert budget.remaining() is None
    with budget.limit(None):
        assert budget.remaining() is None


@respx.mock
def test_source_stops_early_at_the_time_limit(client, monkeypatch):
    w = "zq" + uuid.uuid4().hex[:8]
    respx.get("https://remoteok.com/api").mock(return_value=httpx.Response(200, json=[{"legal": "x"}, *[
        {"id": f"{w}{i}", "position": f"MRV Analyst {w}{i}", "company": "Acme", "location": "Remote",
         "description": "MRV and GHG accounting for carbon projects", "url": f"https://remoteok.com/{w}{i}"}
        for i in range(3)]]))
    seen = []
    real = ingest.ingest

    def counting(*a, **k):
        seen.append(1)
        return real(*a, **k)
    monkeypatch.setattr(ingest, "ingest", counting)
    monkeypatch.setattr(budget, "expired", lambda reserve=0: len(seen) >= 1)
    with SessionLocal() as db:
        sync_sources(db)
        db.scalar(select(JobSource).where(JobSource.key == "remoteok")).last_run_at = None
        db.commit()
        out = discovery.run_source(db, "remoteok", "manual")
        assert out["created"] == 1 and out["stopped_early"] is True
        run = db.get(AgentRun, uuid.UUID(out["run_id"]))
        assert any("time limit" in w for w in run.warnings)


def test_run_all_skips_sources_when_out_of_time_and_rotates(client, monkeypatch):
    ran = []
    monkeypatch.setattr(discovery, "run_source", lambda db, key, *a, **k: ran.append(key) or {"source": key})
    with SessionLocal() as db:
        sync_sources(db)
        rows = db.scalars(select(JobSource).where(JobSource.enabled.is_(True),
                                                  JobSource.status.in_(discovery.USABLE))).all()
        assert len(rows) >= 2
        # The source that ran longest ago goes first
        rows[-1].last_run_at = datetime(2000, 1, 1, tzinfo=UTC)
        for r in rows[:-1]:
            r.last_run_at = r.last_run_at or datetime.now(UTC)
        db.flush()
        oldest = rows[-1].key
        monkeypatch.setattr(budget, "expired", lambda reserve=0: len(ran) >= 1)
        out = discovery.run_all(db, "manual")
        db.rollback()
    assert ran == [oldest] or ran[0] in {r.key for r in rows if r.last_run_at is None}
    assert sum(1 for x in out if x.get("reason") == discovery.OUT_OF_TIME) == len(out) - 1


# ---------------------------------------------------------------- QStash jobs

def test_defer_without_qstash_uses_background_tasks():
    from fastapi import BackgroundTasks
    bg = BackgroundTasks()
    assert deferred.defer(bg, "alerts") == {"queued": True}
    assert len(bg.tasks) == 1 and bg.tasks[0].args == ("alerts", {})
    with pytest.raises(KeyError):
        deferred.defer(bg, "rm -rf")


@respx.mock
def test_defer_with_qstash_publishes_to_our_endpoint(monkeypatch):
    monkeypatch.setattr(get_settings(), "qstash_token", SecretStr("qs-token"))
    route = respx.post(url__startswith="https://qstash.upstash.io/v2/publish/").mock(
        return_value=httpx.Response(201, json={"messageId": "msg_1"}))
    out = deferred.defer(None, "verification", limit=5, user_id=None)
    assert out == {"queued": True, "message_id": "msg_1"}
    req = route.calls.last.request
    assert str(req.url) == "https://qstash.upstash.io/v2/publish/https://api.example.test/api/v1/internal/jobs"
    assert req.headers["authorization"] == "Bearer qs-token" and req.headers["upstash-retries"] == "0"
    assert json.loads(req.content) == {"kind": "verification", "args": {"limit": 5, "user_id": None}}


@respx.mock
def test_qstash_failure_is_a_clear_503(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "qstash_token", SecretStr("qs-token"))
    monkeypatch.setattr(get_settings(), "admin_emails", [email := f"adm-{uuid.uuid4().hex[:6]}@example.org"])
    respx.post(url__startswith="https://qstash.upstash.io/").mock(return_value=httpx.Response(500))
    _, a = register(client, email)
    r = client.post(f"{API}/verification/run", json={"limit": 3}, headers=bearer(a))
    assert r.status_code == 503 and "could not be started" in r.json()["detail"]


def test_internal_jobs_accepts_only_signed_calls(client, monkeypatch):
    calls = []
    monkeypatch.setitem(jobs.JOBS, "verification", lambda **k: calls.append(k) or {"checked": 0})
    path = f"{API}/internal/jobs"
    body = json.dumps({"kind": "verification", "args": {"limit": 2, "user_id": None}}).encode()
    h = {"content-type": "application/json"}
    assert client.post(path, content=body, headers=h).status_code == 401
    bad = [
        _qstash_sig(body, path, key="wrong-key-1234567890123456789012345"),                     # not our key
        _qstash_sig(b"other body", path),                                              # body swapped
        _qstash_sig(body, f"{API}/internal/cron"),                                     # signed for another URL
        _qstash_sig(body, path, exp=int(time.time()) - 600, nbf=int(time.time()) - 900),  # expired
        _qstash_sig(body, path, iss="Someone"),
    ]
    for sig in bad:
        assert client.post(path, content=body, headers={**h, "Upstash-Signature": sig}).status_code == 401
    assert calls == []
    for key in (SIGN_KEY, NEXT_KEY):  # both keys work, so key rotation does not break anything
        r = client.post(path, content=body, headers={**h, "Upstash-Signature": _qstash_sig(body, path, key)})
        assert r.status_code == 200 and r.json()["result"] == {"checked": 0}
    assert calls == [{"limit": 2, "user_id": None}] * 2
    # Unknown job kinds are refused even when signed
    other = json.dumps({"kind": "drop_tables", "args": {}}).encode()
    r = client.post(path, content=other, headers={**h, "Upstash-Signature": _qstash_sig(other, path)})
    assert r.status_code == 422


def test_internal_job_failure_does_not_ask_for_a_retry(client, monkeypatch):
    def boom(**k):
        raise RuntimeError("source exploded")
    monkeypatch.setitem(jobs.JOBS, "research", boom)
    path = f"{API}/internal/jobs"
    body = json.dumps({"kind": "research", "args": {"limit": 1, "user_id": None}}).encode()
    r = client.post(path, content=body, headers={"content-type": "application/json",
                                                 "Upstash-Signature": _qstash_sig(body, path)})
    assert r.status_code == 200 and r.json()["error"] == "RuntimeError" and "exploded" not in r.text


def test_cron_secret_works_only_when_long_enough(client, monkeypatch):
    monkeypatch.setattr("app.api.routes.internal.ALERTS_EVERY", timedelta(days=9999))
    s = get_settings()
    monkeypatch.setattr(s, "cron_secret", SecretStr("short"))
    assert client.post(f"{API}/internal/cron", headers={"Authorization": "Bearer short"}).status_code == 401
    secret = "c" * 40
    monkeypatch.setattr(s, "cron_secret", SecretStr(secret))
    assert client.post(f"{API}/internal/cron", headers={"Authorization": "Bearer nope"}).status_code == 401
    monkeypatch.setattr(jobs, "schedule_run", lambda *a, **k: {})
    assert client.get(f"{API}/internal/cron", headers={"Authorization": f"Bearer {secret}"}).status_code == 200


# ---------------------------------------------------------------- cron

def _schedule(client, due=True):
    _, r = register(client)
    uid = uuid.UUID(r.json()["user"]["id"])
    with SessionLocal() as db:
        t = ScheduledTask(user_id=uid, name="Daily", frequency=ScheduleFrequency.daily, run_hour_local=8,
                          next_run_at=datetime.now(UTC) + timedelta(hours=-1 if due else 5))
        db.add(t)
        db.commit()
        return t.id


def _cron(client):
    path = f"{API}/internal/cron"
    return client.post(path, headers={"Upstash-Signature": _qstash_sig(b"", path)})


def test_cron_starts_due_schedules_through_qstash(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "qstash_token", SecretStr("qs-token"))
    monkeypatch.setattr("app.api.routes.internal.ALERTS_EVERY", timedelta(days=9999))
    sent = []
    monkeypatch.setattr(deferred, "publish", lambda kind, args: sent.append((kind, args)) or "m")
    due, later = _schedule(client), _schedule(client, due=False)
    with SessionLocal() as db:
        db.add(AgentRun(agent="alerts", trigger="schedule", status="succeeded"))
        db.commit()
    r = _cron(client)
    assert r.status_code == 200 and "alerts" not in r.json()
    ids = {a["schedule_id"] for k, a in sent if k == "schedule_run"}
    assert str(due) in ids and str(later) not in ids
    assert all(a["trigger"] == "schedule" for _, a in sent)


def test_cron_runs_alerts_when_due_and_schedules_inline_without_qstash(client, monkeypatch):
    monkeypatch.setattr("app.api.routes.internal.ALERTS_EVERY", timedelta(0))
    monkeypatch.setattr(jobs, "alerts", lambda: {"follow_ups": 0})
    ran = []
    monkeypatch.setattr(jobs, "schedule_run", lambda sid, trigger: ran.append((sid, trigger)))
    due = _schedule(client)
    body = _cron(client).json()
    assert body["alerts"] == {"follow_ups": 0} and (str(due), "schedule") in ran


def test_scheduled_job_runs_only_when_still_due(client, monkeypatch):
    ran = []
    monkeypatch.setattr("app.services.schedules.run_task", lambda db, task, trigger: ran.append(trigger) or {})
    later = _schedule(client, due=False)
    assert jobs.schedule_run(str(later), "schedule") == {"skipped": "not due"}
    assert jobs.schedule_run(str(later), "manual") == {} and ran == ["manual"]
    assert jobs.schedule_run(str(uuid.uuid4()), "manual") == {"skipped": "schedule not found"}


def test_manual_schedule_run_goes_through_defer(client, monkeypatch):
    seen = []
    monkeypatch.setattr(deferred, "defer", lambda bg, kind, **a: seen.append((kind, a)) or {"queued": True})
    _, r = register(client)
    h = bearer(r)
    sid = client.post(f"{API}/schedules", json={"name": "Mine", "frequency": "daily", "run_hour_local": 9},
                      headers=h).json()["id"]
    assert client.post(f"{API}/schedules/{sid}/run", headers=h).status_code == 202
    assert seen == [("schedule_run", {"schedule_id": sid, "trigger": "manual"})]


# ---------------------------------------------------------------- CVs in the database

@pytest.mark.parametrize("name,maker", [("cv.pdf", pdf_bytes), ("cv.docx", docx_bytes), ("cv.txt", txt_bytes)])
def test_cv_kept_in_database_parses_and_deletes(client, monkeypatch, name, maker):
    s = get_settings()
    monkeypatch.setattr(s, "cv_storage", "database")
    _, r = register(client)
    h = bearer(r)
    data = maker()
    res = client.post(f"{API}/cvs", files={"file": (name, data, "application/octet-stream")}, headers=h)
    assert res.status_code == 201, res.text
    cv = res.json()
    assert cv["parse_status"] == "parsed" and cv["parsed_data"]["full_name"] == "Abhishek Kumar"
    assert not Path(s.upload_dir).exists() or not any(Path(s.upload_dir).rglob("*"))  # nothing on disk
    with SessionLocal() as db:
        row = db.get(CVDocument, uuid.UUID(cv["id"]))
        assert row.storage_path.startswith("db:") and row.file_data == data
    assert client.post(f"{API}/cvs/{cv['id']}/reparse", headers=h).json()["parse_status"] == "parsed"
    assert "file_data" not in client.get(f"{API}/cvs/{cv['id']}", headers=h).text
    assert client.delete(f"{API}/cvs/{cv['id']}", headers=h).status_code == 204
    with SessionLocal() as db:
        assert db.get(CVDocument, uuid.UUID(cv["id"])) is None


def test_missing_disk_file_gives_a_clear_message(client):
    _, r = register(client)
    h = bearer(r)
    cv = client.post(f"{API}/cvs", files={"file": ("cv.txt", txt_bytes(), "text/plain")}, headers=h).json()
    with SessionLocal() as db:
        Path(db.get(CVDocument, uuid.UUID(cv["id"])).storage_path).unlink()
    out = client.post(f"{API}/cvs/{cv['id']}/reparse", headers=h).json()
    assert out["parse_status"] == "failed" and "upload the CV again" in out["parse_error"]


# ---------------------------------------------------------------- migrations on startup

def test_migrations_run_on_a_fresh_database_and_are_idempotent(monkeypatch):
    base = get_settings().database_url.rsplit("/", 1)[0]
    name = f"greenhire_mig_{uuid.uuid4().hex[:6]}"
    admin = create_engine(f"{base}/postgres", isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'CREATE DATABASE "{name}"'))
    try:
        monkeypatch.setattr(get_settings(), "database_url", f"{base}/{name}")
        from app.db.migrate import upgrade_head
        upgrade_head()
        upgrade_head()  # second cold start: already at head
        eng = create_engine(f"{base}/{name}")
        with eng.connect() as c:
            assert c.execute(text("SELECT version_num FROM alembic_version")).scalar() == "7a1c0e9b2d44"
            cols = {r[0] for r in c.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name='cv_documents'"))}
            assert "file_data" in cols
        eng.dispose()
    finally:
        with admin.connect() as c:
            c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()


def test_every_job_kind_is_known():
    assert set(jobs.JOBS) == {"schedule_run", "discovery", "verification", "research", "reprocess", "alerts"}
    assert SOURCES_BY_KEY  # the registry the jobs use is importable without Celery
