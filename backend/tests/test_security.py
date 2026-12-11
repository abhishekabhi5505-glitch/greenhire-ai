"""Phase 12: security and data isolation, checked across the whole API rather than one route at a time.

The route lists are read from the app itself, so a new route is covered the day it is added.
"""
import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.routing import APIRoute
from pydantic import SecretStr
from sqlalchemy import func, select

from app.api.deps import current_user, require_admin
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.main import app
from app.models import Job, Notification, User
from app.services.deferred import require_scheduler
from app.services.notify import notify
from tests.cv_samples import txt_bytes
from tests.factories import fixture_job, fixture_source
from tests.test_auth import PW, bearer, register

API = "/api/v1"
PUBLIC = {("GET", "/health"), ("POST", "/auth/register"), ("POST", "/auth/login"), ("POST", "/auth/logout")}


def _calls(dependant):
    for d in dependant.dependencies:
        yield d.call
        yield from _calls(d)


def _routes():
    out = []
    for inc in app.routes:
        for r in getattr(getattr(inc, "original_router", None), "routes", []):
            if isinstance(r, APIRoute):
                calls = set(_calls(r.dependant))
                kind = "admin" if require_admin in calls else "user" if current_user in calls else \
                    "scheduler" if require_scheduler in calls else "public"
                for m in r.methods - {"HEAD", "OPTIONS"}:
                    out.append((m, r.path, kind))
    return out


ROUTES = _routes()


def _fill(path: str) -> str:
    """Put a random id in every path parameter."""
    import re
    return re.sub(r"\{[^}]+\}", str(uuid.uuid4()), path)


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    for mod in ("app.core.rate_limit", "app.api.routes.profiles", "app.api.routes.toolkit",
                "app.api.routes.notifications", "app.api.routes.admin"):
        monkeypatch.setattr(f"{mod}.hit", lambda *a, **k: None)
    s = get_settings()
    monkeypatch.setattr(s, "upload_dir", str(tmp_path / "uploads"))
    for k in ("anthropic_api_key", "smtp_host", "smtp_from", "resend_api_key"):
        monkeypatch.setattr(s, k, None)
    monkeypatch.setattr("app.services.schedules.run_task", lambda *a, **k: {})


def test_route_inventory_is_what_we_expect():
    assert len(ROUTES) > 80
    public = {(m, p) for m, p, k in ROUTES if k == "public"}
    assert public == PUBLIC, f"Unexpected public routes: {public - PUBLIC}"
    assert all(k == "admin" for m, p, k in ROUTES if p.startswith("/admin"))
    assert {k for m, p, k in ROUTES if p.startswith("/internal")} == {"scheduler"}


@pytest.mark.parametrize("method,path,kind", [r for r in ROUTES if r[2] != "public"],
                         ids=lambda v: v if isinstance(v, str) else None)
def test_every_private_route_needs_a_session(client, method, path, kind):
    client.cookies.clear()
    assert client.request(method, API + _fill(path)).status_code == 401
    bad = {"Authorization": "Bearer " + "x" * 40}
    assert client.request(method, API + _fill(path), headers=bad).status_code == 401


def test_every_admin_route_refuses_a_normal_user(client):
    _, r = register(client)
    h = bearer(r)
    admin_routes = [(m, p) for m, p, k in ROUTES if k == "admin"]
    assert len(admin_routes) >= 20
    for m, p in admin_routes:
        assert client.request(m, API + _fill(p), headers=h).status_code == 403, (m, p)


def test_every_cookie_write_needs_the_client_header(client):
    client.cookies.clear()
    register(client)  # sets the session cookie
    writes = [(m, p) for m, p, k in ROUTES if k not in ("public", "scheduler") and m != "GET"]
    for m, p in writes:
        assert client.request(m, API + _fill(p)).status_code == 403, (m, p)
    client.cookies.clear()


def test_forged_expired_and_unsigned_tokens_are_rejected(client):
    _, r = register(client)
    uid = r.json()["user"]["id"]
    s = get_settings()
    now = datetime.now(UTC)
    good = {"sub": uid, "iat": now, "exp": now + timedelta(hours=1), "iss": "greenhire", "typ": "access"}
    tokens = {
        "wrong key": jwt.encode(good, "another-secret-that-is-long-enough-123", algorithm="HS256"),
        "expired": jwt.encode({**good, "exp": now - timedelta(seconds=5)}, s.jwt_secret.get_secret_value(),
                              algorithm="HS256"),
        "wrong issuer": jwt.encode({**good, "iss": "someone-else"}, s.jwt_secret.get_secret_value(),
                                   algorithm="HS256"),
        "alg none": jwt.encode(good, None, algorithm="none") if "none" in jwt.algorithms.get_default_algorithms()
        else "eyJhbGciOiJub25lIn0." + r.json()["access_token"].split(".")[1] + ".",
        "unknown user": jwt.encode({**good, "sub": str(uuid.uuid4())}, s.jwt_secret.get_secret_value(),
                                   algorithm="HS256"),
    }
    for name, t in tokens.items():
        res = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {t}"})
        assert res.status_code == 401, name


def test_no_endpoint_returns_password_hashes(client):
    _, r = register(client)
    h = bearer(r)
    with SessionLocal() as db:
        hashed = db.scalar(select(User.password_hash).where(User.id == uuid.UUID(r.json()["user"]["id"])))
    for path in ("/auth/me", "/me", "/me/preferences"):
        res = client.get(API + path, headers=h)
        assert "password" not in res.text and hashed not in res.text


def test_secrets_never_appear_in_responses(client, monkeypatch):
    marker = "SECRET-MARKER-9f3a"
    s = get_settings()
    for k in ("anthropic_api_key", "tavily_api_key", "serpapi_api_key", "adzuna_app_key", "voyage_api_key",
              "smtp_password", "resend_api_key", "supabase_jwt_secret", "himalayas_api_key"):
        monkeypatch.setattr(s, k, SecretStr(marker + k))
    email = f"sec-{uuid.uuid4().hex[:8]}@example.org"
    monkeypatch.setattr(s, "admin_emails", [email])
    _, r = register(client, email=email)
    h = bearer(r)
    for path in ("/health", "/sources", "/assistant/status", "/notifications", "/admin/integrations",
                 "/admin/health", "/admin/overview"):
        res = client.get(API + path, headers=h)
        assert res.status_code == 200, path
        assert marker not in res.text, path
    assert s.jwt_secret.get_secret_value() not in client.get(f"{API}/health").text


def test_hostile_search_input_is_harmless(client):
    _, r = register(client)
    h = bearer(r)
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Job))
    for q in ("'; DROP TABLE jobs; --", "carbon) OR 1=1 --", "<script>alert(1)</script>", "\"unterminated",
              "a" * 600, "(((((", "NOT NOT NOT"):
        res = client.get(f"{API}/jobs", params={"q": q}, headers=h)
        assert res.status_code in (200, 422), q
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Job)) == before


def test_cors_only_allows_configured_origins(client):
    ok = client.options(f"{API}/health", headers={"Origin": "http://localhost:3000",
                                                   "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = client.options(f"{API}/health", headers={"Origin": "https://evil.example",
                                                    "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_session_cookie_flags(client):
    client.cookies.clear()
    _, r = register(client)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "path=/" in cookie
    client.cookies.clear()


def test_production_refuses_the_default_jwt_secret(monkeypatch):
    from app.core.config import Settings
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(_env_file=None)
    monkeypatch.setenv("JWT_SECRET", "a-long-random-value-for-production-use-0123456789")
    assert Settings(_env_file=None).is_production


# ---------------------------------------------------------------- data isolation

def _owner_resources(client):
    """User A with one of everything a person owns."""
    _, r = register(client)
    h = bearer(r)
    uid = uuid.UUID(r.json()["user"]["id"])
    profile = client.post(f"{API}/profiles/demo", headers=h).json()["id"]
    cv = client.post(f"{API}/cvs", files={"file": ("cv.txt", txt_bytes(), "text/plain")}, headers=h).json()["id"]
    with SessionLocal() as db:
        job = fixture_job(db, fixture_source(db), title="Carbon Analyst", description="MRV and GHG accounting.")
        db.commit()
        job_id = str(job.id)
    app_id = client.post(f"{API}/applications", json={"job_id": job_id}, headers=h).json()["id"]
    doc = client.post(f"{API}/toolkit/drafts", json={"kind": "cover_letter", "job_id": job_id, "profile_id": profile},
                      headers=h).json()["id"]
    sched = client.post(f"{API}/schedules", json={"name": "Mine", "frequency": "daily"}, headers=h).json()["id"]
    search = client.post(f"{API}/saved-searches", json={"name": "Mine", "query": "carbon"}, headers=h).json()["id"]
    with SessionLocal() as db:
        n = notify(db, db.get(User, uid), "system", "Private note to A")[0]
        db.commit()
        nid = str(n.id)
    return h, {"profile": profile, "cv": cv, "app": app_id, "doc": doc, "sched": sched, "search": search,
               "notification": nid, "job": job_id}


def test_one_user_can_never_reach_another_users_data(client):
    ha, ids = _owner_resources(client)
    _, rb = register(client)
    hb = bearer(rb)
    attempts = [
        ("GET", f"/profiles/{ids['profile']}"), ("PATCH", f"/profiles/{ids['profile']}"),
        ("DELETE", f"/profiles/{ids['profile']}"),
        ("GET", f"/cvs/{ids['cv']}"), ("POST", f"/cvs/{ids['cv']}/reparse"), ("POST", f"/cvs/{ids['cv']}/apply"),
        ("DELETE", f"/cvs/{ids['cv']}"),
        ("GET", f"/applications/{ids['app']}"), ("PATCH", f"/applications/{ids['app']}"),
        ("POST", f"/applications/{ids['app']}/move"), ("POST", f"/applications/{ids['app']}/notes"),
        ("DELETE", f"/applications/{ids['app']}"),
        ("GET", f"/documents/{ids['doc']}"), ("PATCH", f"/documents/{ids['doc']}"),
        ("GET", f"/documents/{ids['doc']}/export"), ("DELETE", f"/documents/{ids['doc']}"),
        ("PATCH", f"/schedules/{ids['sched']}"), ("POST", f"/schedules/{ids['sched']}/run"),
        ("DELETE", f"/schedules/{ids['sched']}"),
        ("GET", f"/saved-searches/{ids['search']}"), ("PATCH", f"/saved-searches/{ids['search']}"),
        ("DELETE", f"/saved-searches/{ids['search']}"),
        ("POST", f"/notifications/{ids['notification']}/read"), ("DELETE", f"/notifications/{ids['notification']}"),
    ]
    bodies = {"/move": {"stage": "applied"}, "/notes": {"text": "x"}, "/applications/": {"notes": "x"},
              "/profiles/": {"headline": "x"}, "/documents/": {"content": "x"}, "/schedules/": {"name": "x"},
              "/saved-searches/": {"name": "x"}, "/apply": {}}
    for m, p in attempts:
        body = next((v for k, v in bodies.items() if k in p), None) if m in ("PATCH", "POST") else None
        res = client.request(m, API + p, headers=hb, json=body)
        assert res.status_code == 404, (m, p, res.status_code)  # 404, not 403: no hint that the id exists

    # B cannot pull A's profile or card into their own drafts or fit checks
    assert client.post(f"{API}/toolkit/drafts", headers=hb, json={"kind": "cover_letter", "job_id": ids["job"],
                                                                  "profile_id": ids["profile"]}).status_code == 404
    assert client.post(f"{API}/toolkit/drafts", headers=hb, json={"kind": "cover_letter",
                                                                  "application_id": ids["app"]}).status_code == 404
    assert client.get(f"{API}/agents/job-fit/{ids['job']}", params={"profile_id": ids["profile"]},
                      headers=hb).status_code == 404

    # B's lists never contain A's items
    for path, key in (("/profiles", ids["profile"]), ("/cvs", ids["cv"]), ("/applications", ids["app"]),
                      ("/documents", ids["doc"]), ("/schedules", ids["sched"]), ("/saved-searches", ids["search"]),
                      ("/notifications", ids["notification"]), ("/agents/runs", None)):
        text = client.get(API + path, headers=hb).text
        if key:
            assert key not in text, path
    assert "Private note to A" not in client.get(f"{API}/notifications", headers=hb).text

    # and A still has everything
    for p in (f"/profiles/{ids['profile']}", f"/cvs/{ids['cv']}", f"/applications/{ids['app']}",
              f"/documents/{ids['doc']}", f"/saved-searches/{ids['search']}"):
        assert client.get(API + p, headers=ha).status_code == 200, p


def test_deleting_an_account_removes_everything_it_owned(client):
    ha, _ids = _owner_resources(client)
    email = client.get(f"{API}/auth/me", headers=ha).json()["email"]
    uid = uuid.UUID(client.get(f"{API}/auth/me", headers=ha).json()["id"])
    assert client.request("DELETE", f"{API}/me", json={"confirm_email": email}, headers=ha).status_code == 204
    from app.models import (
        Application,
        ApplicationDocument,
        CandidateProfile,
        CVDocument,
        SavedSearch,
        ScheduledTask,
    )
    with SessionLocal() as db:
        for model in (CandidateProfile, CVDocument, Application, ApplicationDocument, ScheduledTask, SavedSearch,
                      Notification):
            assert db.scalar(select(func.count()).select_from(model).where(model.user_id == uid)) == 0, model
    assert client.post(f"{API}/auth/login", json={"email": email, "password": PW}).status_code == 401
