"""Phase 11: admin and monitoring."""
import uuid
from datetime import UTC, datetime

import httpx
import pytest
import respx
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import AgentRun, ApiIntegration, AuditLog, Job, JobHistory, Notification, User
from app.models.enums import NotificationChannel
from app.services import ai_settings, ingest, integrations, notify
from app.services.cv_ai import ai_available
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register

API = "/api/v1"
ADMIN_GETS = ["/admin/overview", "/admin/health", "/admin/users", "/admin/integrations", "/admin/runs",
              "/admin/duplicates", "/admin/errors", "/admin/audit"]


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.admin.hit", lambda *a, **k: None)
    s = get_settings()
    for k in ("smtp_host", "smtp_from", "resend_api_key", "anthropic_api_key", "serpapi_api_key"):
        monkeypatch.setattr(s, k, None)
    ai_settings.clear()
    yield
    with SessionLocal() as db:
        db.execute(delete(ApiIntegration))
        db.commit()
    ai_settings.clear()


def _admin(client, monkeypatch):
    email = f"admin-{uuid.uuid4().hex[:8]}@example.org"
    monkeypatch.setattr(get_settings(), "admin_emails", [email])
    _, r = register(client, email=email)
    assert r.json()["user"]["role"] == "admin"
    return bearer(r), uuid.UUID(r.json()["user"]["id"])


def _user(client):
    _, r = register(client)
    return bearer(r), uuid.UUID(r.json()["user"]["id"])


def test_admin_routes_need_admin(client):
    for path in ADMIN_GETS:
        assert client.get(f"{API}{path}").status_code == 401, path
    h, _ = _user(client)
    for path in ADMIN_GETS:
        assert client.get(f"{API}{path}", headers=h).status_code == 403, path
    assert client.patch(f"{API}/admin/integrations/serpapi", json={"enabled": False}, headers=h).status_code == 403
    assert client.post(f"{API}/admin/jobs/reprocess", json={"steps": ["dedupe"]}, headers=h).status_code == 403


def test_overview_and_health(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    o = client.get(f"{API}/admin/overview", headers=h).json()
    assert o["users"]["total"] >= 1 and o["users"]["admins"] >= 1
    assert {"listed", "by_status", "duplicates", "new_24h"} <= set(o["jobs"])
    hl = client.get(f"{API}/admin/health", headers=h).json()
    assert hl["database"]["ok"] and hl["database"]["pgvector"]
    assert any(t["name"] == "jobs" for t in hl["tables"])
    assert hl["redis"]["ok"] is True
    assert "alerts" in hl["background"]["last_runs"]


def test_users_disable_and_audit(client, monkeypatch):
    h, admin_id = _admin(client, monkeypatch)
    uh, uid = _user(client)
    res = client.get(f"{API}/admin/users", params={"q": "example"}, headers=h).json()
    assert res["total"] >= 2 and "password_hash" not in str(res)
    assert client.patch(f"{API}/admin/users/{admin_id}", json={"is_active": False}, headers=h).status_code == 409
    r = client.patch(f"{API}/admin/users/{uid}", json={"is_active": False}, headers=h)
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert client.get(f"{API}/auth/me", headers=uh).status_code == 401  # the disabled account is signed out
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.action == "admin.user_updated",
                                               AuditLog.entity_id == str(uid)))
        assert row.user_id == admin_id and row.details["changes"]["is_active"] == [True, False]
    client.patch(f"{API}/admin/users/{uid}", json={"is_active": True, "role": "admin"}, headers=h)
    assert client.get(f"{API}/admin/overview", headers=uh).status_code == 200
    audit = client.get(f"{API}/admin/audit", params={"action": "admin.user"}, headers=h).json()
    assert audit["total"] >= 2 and all(a["action"].startswith("admin.user") for a in audit["items"])


def test_integrations_never_return_secrets(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    monkeypatch.setattr(get_settings(), "serpapi_api_key", SecretStr("serp-secret-value-123"))
    res = client.get(f"{API}/admin/integrations", headers=h)
    assert "serp-secret-value-123" not in res.text
    by = {p["key"]: p for p in res.json()}
    assert set(by) == {p.key for p in integrations.PROVIDERS}
    assert by["serpapi"]["configured"] is True and by["serpapi"]["status"] == "unchecked"
    assert by["anthropic"]["configured"] is False and by["anthropic"]["status"] == "not_configured"
    assert "google_jobs" in [s["key"] for s in by["serpapi"]["sources"]]
    assert by["anthropic"]["model"] == get_settings().anthropic_model


def test_quota_blocks_discovery(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    with SessionLocal() as db:
        db.add(AgentRun(agent="discovery", trigger="manual", status="succeeded", input={"source": "google_jobs"},
                        output_summary={"source": "google_jobs", "requests": 4}, warnings=[]))
        db.commit()
    r = client.patch(f"{API}/admin/integrations/serpapi", json={"quota_limit": 1000, "quota_period": "day"}, headers=h)
    assert r.status_code == 200 and r.json()["quota"]["used"] >= 4 and r.json()["quota"]["period"] == "day"
    with SessionLocal() as db:
        assert integrations.blocked_for_source(db, "google_jobs") is None
    used = r.json()["quota"]["used"]
    client.patch(f"{API}/admin/integrations/serpapi", json={"quota_limit": used}, headers=h)
    with SessionLocal() as db:
        reason = integrations.blocked_for_source(db, "google_jobs")
        assert reason and "daily limit" in reason
        assert integrations.blocked_for_source(db, "remoteok") is None  # no provider behind it
    r = client.patch(f"{API}/admin/integrations/serpapi", json={"clear_quota": True}, headers=h)
    assert r.json()["quota"]["limit"] is None
    client.patch(f"{API}/admin/integrations/serpapi", json={"enabled": False}, headers=h)
    with SessionLocal() as db:
        assert "turned off" in integrations.blocked_for_source(db, "google_jobs")
    assert client.patch(f"{API}/admin/integrations/supabase", json={"quota_limit": 5}, headers=h).status_code == 422
    assert client.patch(f"{API}/admin/integrations/nope", json={"enabled": False}, headers=h).status_code == 404


def test_email_switch_stops_emails(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    s = get_settings()
    monkeypatch.setattr(s, "smtp_from", "alerts@example.org")
    monkeypatch.setattr(s, "smtp_host", "smtp.example.org")
    sent = []
    monkeypatch.setattr(notify, "send_email", lambda to, subj, text: sent.append(to))
    _, uid = _user(client)
    with SessionLocal() as db:
        notify.notify(db, db.get(User, uid), "system", "First")
        db.commit()
    assert len(sent) == 1
    client.patch(f"{API}/admin/integrations/email", json={"enabled": False}, headers=h)
    with SessionLocal() as db:
        notify.notify(db, db.get(User, uid), "system", "Second")
        db.commit()
        assert len(sent) == 1
        emails = db.scalars(select(Notification).where(Notification.user_id == uid,
                                                       Notification.channel == NotificationChannel.email)).all()
        assert len(emails) == 1


def test_test_email_goes_only_to_admin(client, monkeypatch):
    h, admin_id = _admin(client, monkeypatch)
    assert client.post(f"{API}/admin/integrations/email/test", headers=h).status_code == 409
    s = get_settings()
    monkeypatch.setattr(s, "smtp_from", "alerts@example.org")
    monkeypatch.setattr(s, "smtp_host", "smtp.example.org")
    sent = []
    monkeypatch.setattr("app.api.routes.admin.send_email", lambda to, subj, text: sent.append(to) or None)
    r = client.post(f"{API}/admin/integrations/email/test", headers=h)
    with SessionLocal() as db:
        email = db.get(User, admin_id).email
    assert r.json()["sent"] is True and sent == [email]


def test_ai_model_and_switch(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("sk-test"))
    assert ai_available() is True
    assert client.patch(f"{API}/admin/integrations/anthropic", json={"model": "gpt-4"}, headers=h).status_code == 422
    r = client.patch(f"{API}/admin/integrations/anthropic", json={"model": "claude-haiku-5-5"}, headers=h)
    assert r.status_code == 200 and r.json()["model"] == "claude-haiku-5-5"
    assert ai_settings.model() == "claude-haiku-5-5"
    assert client.patch(f"{API}/admin/integrations/serpapi", json={"model": "claude-haiku-5-5"},
                        headers=h).status_code == 422
    client.patch(f"{API}/admin/integrations/anthropic", json={"enabled": False}, headers=h)
    assert ai_available() is False
    assert client.get(f"{API}/assistant/status", headers=h).json()["ai_configured"] is False


@respx.mock
def test_live_checks(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    assert client.post(f"{API}/admin/integrations/serpapi/check", headers=h).status_code == 409  # no key yet
    assert client.post(f"{API}/admin/integrations/tavily/check", headers=h).status_code == 409
    monkeypatch.setattr(get_settings(), "serpapi_api_key", SecretStr("serp-key"))
    respx.get(integrations.SERPAPI_ACCOUNT_URL).mock(return_value=httpx.Response(200, json={
        "plan_name": "Free Plan", "searches_per_month": 250, "this_month_usage": 12, "plan_searches_left": 238,
        "api_key": "serp-key", "account_email": "someone@example.org"}))
    r = client.post(f"{API}/admin/integrations/serpapi/check", headers=h).json()
    assert r["status"] == "ok" and r["provider_reported"]["plan_searches_left"] == 238
    assert "serp-key" not in str(r) and "account_email" not in r["provider_reported"]
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("sk-test"))
    respx.get(url__regex=r"https://api\.anthropic\.com/v1/models/.*").mock(
        return_value=httpx.Response(401, json={"type": "error", "error": {"type": "authentication_error",
                                                                         "message": "invalid x-api-key"}}))
    r = client.post(f"{API}/admin/integrations/anthropic/check", headers=h).json()
    assert r["status"] == "error" and r["last_error"] == "The API key was rejected"


def test_runs_list_and_detail(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    with SessionLocal() as db:
        run = AgentRun(agent="verification", trigger="manual", status="failed", error="Boom: test",
                       input={"limit": 5}, output_summary={}, warnings=[])
        db.add(run)
        db.commit()
        rid = run.id
    res = client.get(f"{API}/admin/runs", params={"agent": "verification", "status": "failed"}, headers=h).json()
    assert any(i["id"] == str(rid) for i in res["items"]) and res["by_agent"]["verification"]["failed"] >= 1
    d = client.get(f"{API}/admin/runs/{rid}", headers=h).json()
    assert d["input"] == {"limit": 5} and d["error"] == "Boom: test"
    errs = client.get(f"{API}/admin/errors", params={"kind": "agent"}, headers=h).json()
    assert any(e["id"] == str(rid) for e in errs)


def test_duplicates_unlink(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    with SessionLocal() as db:
        src = fixture_source(db)
        a = fixture_job(db, src, title="Carbon Analyst")
        b = fixture_job(db, src, title="Carbon Analyst")
        b.duplicate_of_id = a.id
        db.commit()
        aid, bid = a.id, b.id
    res = client.get(f"{API}/admin/duplicates", params={"size": 100}, headers=h).json()
    assert any(i["duplicate"]["id"] == str(bid) and i["original"]["id"] == str(aid) for i in res["items"])
    assert client.post(f"{API}/admin/duplicates/{aid}/unlink", headers=h).status_code == 404
    assert client.post(f"{API}/admin/duplicates/{bid}/unlink", headers=h).status_code == 200
    with SessionLocal() as db:
        b = db.get(Job, bid)
        assert b.duplicate_of_id is None and b.dedupe_exempt is True
        assert ingest.find_fuzzy_original(db, b) is None
        assert db.scalar(select(JobHistory).where(JobHistory.job_id == bid,
                                                  JobHistory.change_type == "duplicate_unlinked"))


def test_reprocess_runs_in_background(client, monkeypatch):
    h, _ = _admin(client, monkeypatch)
    calls = []
    monkeypatch.setattr("app.services.admin.reprocess", lambda db, steps, uid=None: calls.append(steps))
    assert client.post(f"{API}/admin/jobs/reprocess", json={"steps": []}, headers=h).status_code == 422
    assert client.post(f"{API}/admin/jobs/reprocess", json={"steps": ["sql"]}, headers=h).status_code == 422
    r = client.post(f"{API}/admin/jobs/reprocess", json={"steps": ["classify", "dedupe", "classify"]}, headers=h)
    assert r.status_code == 202 and calls == [["classify", "dedupe"]]


def test_server_errors_are_logged_without_details(monkeypatch):
    from app.main import app

    path = f"/api/v1/_test_boom_{uuid.uuid4().hex[:6]}"

    def boom():
        raise RuntimeError("secret internal detail")
    app.add_api_route(path, boom)
    with TestClient(app, raise_server_exceptions=False) as c:
        r = c.get(path)
        assert r.status_code == 500 and "secret" not in r.text
        h, _ = _admin(c, monkeypatch)
        errs = c.get(f"{API}/admin/errors", params={"kind": "server"}, headers=h).json()
    hit = [e for e in errs if path in e["title"]]
    assert hit and hit[0]["title"].startswith("RuntimeError") and "secret internal detail" in hit[0]["detail"]
    assert hit[0]["at"] <= datetime.now(UTC).isoformat()
