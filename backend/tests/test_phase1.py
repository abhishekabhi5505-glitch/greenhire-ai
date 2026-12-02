from app.integrations.catalog import SOURCES, SOURCES_BY_KEY
from app.integrations.status import resolve_status
from app.models.enums import SourceStatus


def test_health_reports_db_and_redis(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["checks"]["database"]["ok"] is True
    assert body["checks"]["database"]["pgvector"]
    assert "anthropic" in body["integrations_configured"]


def test_source_keys_unique():
    assert len(SOURCES) == len(SOURCES_BY_KEY)


def test_blocked_portals_are_never_marked_integrated():
    for key in ("linkedin", "naukri", "glassdoor", "indeed", "foundit"):
        status, reason = resolve_status(SOURCES_BY_KEY[key])
        assert status == SourceStatus.unavailable
        assert "prohibit" in reason or "paid" in reason


def test_sources_without_connector_are_unavailable_not_integrated(client):
    # Other tests add "fixture-*" sources to the shared test database; every catalog source must be listed.
    from tests.test_auth import bearer, register
    _, r = register(client)
    rows = [r for r in client.get("/api/v1/sources", headers=bearer(r)).json() if not r["key"].startswith("fixture-")]
    assert {r["key"] for r in rows} == {s.key for s in SOURCES}
    for row in rows:
        if row["status"] == "fully_integrated":
            assert row["credential_env_vars"] == [] or row["enabled"]
        if row["status"] == "unavailable":
            assert row["enabled"] is False


def test_credentialed_source_waits_for_key(monkeypatch):
    from app.core.config import get_settings
    spec = SOURCES_BY_KEY["google_jobs"]
    get_settings.cache_clear()
    monkeypatch.delenv("SERPAPI_API_KEY", raising=False)
    status, _ = resolve_status(spec)
    # Connector not implemented yet in Phase 1, so it is unavailable; once implemented it must wait for the key.
    assert status in (SourceStatus.unavailable, SourceStatus.awaiting_credentials)
