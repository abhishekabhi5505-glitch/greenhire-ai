import uuid

import pytest

PW = "carbon-mrv-2026"


def _email():
    return f"user-{uuid.uuid4().hex[:8]}@example.org"


def register(client, email=None, password=PW):
    email = email or _email()
    r = client.post("/api/v1/auth/register", json={"email": email, "password": password, "full_name": "Test User"})
    return email, r


def bearer(r):
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)


def test_register_login_me(client):
    email, r = register(client)
    assert r.status_code == 201
    assert r.json()["user"]["email"] == email
    assert "password_hash" not in r.json()["user"]
    assert "gh_session" in r.cookies

    r2 = client.post("/api/v1/auth/login", json={"email": email.upper(), "password": PW})
    assert r2.status_code == 200
    me = client.get("/api/v1/auth/me", headers=bearer(r2))
    assert me.status_code == 200 and me.json()["email"] == email


def test_duplicate_email_rejected(client):
    email, _ = register(client)
    _, r = register(client, email=email)
    assert r.status_code == 409


@pytest.mark.parametrize("pw", ["short1", "allletterspassword", "12345678901"])
def test_weak_passwords_rejected(client, pw):
    _, r = register(client, password=pw)
    assert r.status_code == 422


def test_wrong_password_and_unknown_user_give_same_error(client):
    email, _ = register(client)
    a = client.post("/api/v1/auth/login", json={"email": email, "password": "wrong-password-9"})
    b = client.post("/api/v1/auth/login", json={"email": _email(), "password": "wrong-password-9"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_protected_routes_need_auth(client):
    client.cookies.clear()
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/me/preferences").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_cookie_session_requires_csrf_header_for_writes(client):
    client.cookies.clear()
    register(client)
    # cookie is now set on the client
    assert client.get("/api/v1/me/preferences").status_code == 200
    assert client.patch("/api/v1/me/preferences", json={"theme": "dark"}).status_code == 403
    ok = client.patch("/api/v1/me/preferences", json={"theme": "dark"}, headers={"X-GreenHire-Client": "1"})
    assert ok.status_code == 200 and ok.json()["theme"] == "dark"
    client.cookies.clear()


def test_weights_must_sum_to_100(client):
    _, r = register(client)
    h = bearer(r)
    bad = {"technical_skills": 30, "experience": 25, "education": 10, "industry": 15, "location": 15, "seniority": 10}
    assert client.patch("/api/v1/me/preferences", json={"scoring_weights": bad}, headers=h).status_code == 422
    good = {**bad, "technical_skills": 25}
    r2 = client.patch("/api/v1/me/preferences", json={"scoring_weights": good}, headers=h)
    assert r2.status_code == 200 and r2.json()["scoring_weights"] == good


def test_preferences_are_isolated_between_users(client):
    _, a = register(client)
    _, b = register(client)
    client.patch("/api/v1/me/preferences", json={"min_match_for_alert": 91}, headers=bearer(a))
    assert client.get("/api/v1/me/preferences", headers=bearer(b)).json()["min_match_for_alert"] != 91
    assert client.get("/api/v1/me/preferences", headers=bearer(a)).json()["min_match_for_alert"] == 91


def test_ai_consent_is_recorded(client):
    _, r = register(client)
    assert r.json()["user"]["ai_processing_consent"] is False
    out = client.patch("/api/v1/me", json={"ai_processing_consent": True}, headers=bearer(r)).json()
    assert out["ai_processing_consent"] is True and out["ai_consent_at"]


def test_non_admin_cannot_toggle_sources(client):
    _, r = register(client)
    assert client.patch("/api/v1/sources/remoteok", json={"enabled": True}, headers=bearer(r)).status_code == 403


def test_admin_cannot_enable_blocked_source(client, monkeypatch):
    from app.core.config import get_settings
    email = _email()
    monkeypatch.setattr(get_settings(), "admin_emails", [email])
    _, r = register(client, email=email)
    assert r.json()["user"]["role"] == "admin"
    client.get("/api/v1/sources", headers=bearer(r))
    res = client.patch("/api/v1/sources/linkedin", json={"enabled": True}, headers=bearer(r))
    assert res.status_code == 409


def test_admin_emails_added_after_signup_still_make_an_admin(client, monkeypatch):
    # Someone who registered before their email was put in ADMIN_EMAILS becomes admin on their next request
    from app.core.config import get_settings
    email, r = register(client)
    assert r.json()["user"]["role"] == "user"
    assert client.get("/api/v1/admin/overview", headers=bearer(r)).status_code == 403
    monkeypatch.setattr(get_settings(), "admin_emails", [email.upper()])
    assert client.get("/api/v1/auth/me", headers=bearer(r)).json()["role"] == "admin"
    assert client.get("/api/v1/admin/overview", headers=bearer(r)).status_code == 200


def test_delete_account_removes_user(client):
    email, r = register(client)
    h = bearer(r)
    assert client.request("DELETE", "/api/v1/me", json={"confirm_email": "other@example.org"}, headers=h).status_code == 400
    assert client.request("DELETE", "/api/v1/me", json={"confirm_email": email}, headers=h).status_code == 204
    assert client.get("/api/v1/auth/me", headers=h).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": email, "password": PW}).status_code == 401


def test_security_headers(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
