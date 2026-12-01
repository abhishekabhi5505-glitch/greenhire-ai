import io
import zipfile
from pathlib import Path

import pytest
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AgentRun, CVDocument
from tests.cv_samples import docx_bytes, pdf_bytes, txt_bytes
from tests.test_auth import bearer, register

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@pytest.fixture(autouse=True)
def _env(monkeypatch, tmp_path):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.profiles.hit", lambda *a, **k: None)
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)


def upload(client, h, name, data, mime="application/octet-stream", **form):
    return client.post("/api/v1/cvs", files={"file": (name, data, mime)}, data=form, headers=h)


@pytest.mark.parametrize("name,maker,mime", [("cv.pdf", pdf_bytes, "application/pdf"),
                                             ("cv.docx", docx_bytes, DOCX_MIME),
                                             ("cv.txt", txt_bytes, "text/plain")])
def test_upload_and_parse_each_format(client, name, maker, mime):
    _, r = register(client)
    res = upload(client, bearer(r), name, maker(), mime)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["parse_status"] == "parsed" and body["parse_method"] == "rules"
    d = body["parsed_data"]
    assert d["full_name"] == "Abhishek Kumar"
    names = {s["name"] for s in d["skills"]}
    assert {"VM0042", "MRV", "GHG Accounting", "Direct Seeded Rice", "Reduced Tillage"} <= names
    # Interests are not skills: nothing from the interests section is claimed as experience
    assert not names & {"Biochar", "ESG", "Climate Finance"}
    assert {"Biochar", "ESG", "Climate Finance"} <= set(d["interest_terms"])
    assert all(s["evidence"] for s in d["skills"])
    assert d["experience"][0]["title"] == "Area Coordinator" and d["experience"][0]["current"] is True
    assert any(e["degree"] == "MBA" and e["status"] == "in_progress" for e in d["education"])


@pytest.mark.parametrize("name,data,msg", [
    ("cv.exe", b"MZ\x90\x00", "Only PDF, DOCX and TXT"),
    ("cv.pdf", b"not really a pdf", "not a valid PDF"),
    ("cv.docx", b"PK\x03\x04garbage", "not a valid DOCX"),
    ("cv.txt", b"\x00\x01\x02binary", "binary data"),
    ("cv.txt", b"", "empty"),
])
def test_rejects_bad_files(client, name, data, msg):
    _, r = register(client)
    res = upload(client, bearer(r), name, data)
    assert res.status_code == 422 and msg in res.json()["detail"]


def test_rejects_macro_docx(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", "<w:document/>")
        z.writestr("word/vbaProject.bin", "x")
    _, r = register(client)
    assert "macros" in upload(client, bearer(r), "cv.docx", buf.getvalue()).json()["detail"]


def test_rejects_oversize(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "max_upload_mb", 1)
    _, r = register(client)
    res = upload(client, bearer(r), "cv.txt", b"a" * (1024 * 1024 + 10))
    assert res.status_code == 422 and "1 MB" in res.json()["detail"]


def test_scanned_pdf_fails_clearly(client):
    _, r = register(client)
    res = upload(client, bearer(r), "scan.pdf", pdf_bytes(" "))
    assert res.status_code == 201
    assert res.json()["parse_status"] == "failed" and "scanned" in res.json()["parse_error"]


def test_apply_cv_creates_profile_and_isolation(client):
    _, a = register(client)
    _, b = register(client)
    cv = upload(client, bearer(a), "cv.txt", txt_bytes()).json()
    prof = client.post(f"/api/v1/cvs/{cv['id']}/apply", json={}, headers=bearer(a)).json()
    assert prof["full_name"] == "Abhishek Kumar" and prof["is_default"] is True
    assert prof["years_experience"] and prof["years_experience"] > 2
    assert {s["name"] for s in prof["skills"]} >= {"MRV", "VM0042"}
    assert all(s["source"] == "cv" for s in prof["skills"])
    assert "Biochar" in prof["interests"]
    # Another user can't see or touch it
    hb = bearer(b)
    assert client.get(f"/api/v1/profiles/{prof['id']}", headers=hb).status_code == 404
    assert client.get(f"/api/v1/cvs/{cv['id']}", headers=hb).status_code == 404
    assert client.request("DELETE", f"/api/v1/cvs/{cv['id']}", headers=hb).status_code == 404
    assert client.post(f"/api/v1/cvs/{cv['id']}/apply", json={}, headers=hb).status_code == 404
    assert client.get("/api/v1/profiles", headers=hb).json() == []
    assert client.get("/api/v1/cvs", headers=hb).json() == []


def test_profile_edit_skills_and_validation(client):
    _, r = register(client)
    h = bearer(r)
    p = client.post("/api/v1/profiles", json={"label": "ESG track", "skills": [{"name": "BRSR"}, {"name": "Excel"}]},
                    headers=h).json()
    assert {s["name"] for s in p["skills"]} == {"BRSR", "Excel"}
    p2 = client.patch(f"/api/v1/profiles/{p['id']}", json={"skills": [{"name": "BRSR"}, {"name": "CSRD"}],
                                                            "target_roles": ["ESG Analyst", "ESG Analyst", " "],
                                                            "country_code": "IN"}, headers=h).json()
    assert {s["name"] for s in p2["skills"]} == {"BRSR", "CSRD"}
    assert p2["target_roles"] == ["ESG Analyst"]
    assert client.patch(f"/api/v1/profiles/{p['id']}", json={"country_code": "India"}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/profiles/{p['id']}", json={"years_experience": -1}, headers=h).status_code == 422


def test_multiple_profiles_and_default(client):
    _, r = register(client)
    h = bearer(r)
    a = client.post("/api/v1/profiles", json={"label": "A"}, headers=h).json()
    b = client.post("/api/v1/profiles", json={"label": "B", "is_default": True}, headers=h).json()
    rows = client.get("/api/v1/profiles", headers=h).json()
    assert [p["label"] for p in rows if p["is_default"]] == ["B"]
    client.request("DELETE", f"/api/v1/profiles/{b['id']}", headers=h)
    rows = client.get("/api/v1/profiles", headers=h).json()
    assert len(rows) == 1 and rows[0]["id"] == a["id"] and rows[0]["is_default"]


def test_demo_profile(client):
    _, r = register(client)
    p = client.post("/api/v1/profiles/demo", headers=bearer(r)).json()
    assert p["is_demo"] and p["full_name"] == "Abhishek Kumar"
    assert "MRV Analyst" in p["target_roles"] and len(p["skills"]) >= 10
    assert any(e["degree"] == "MBA" and e["status"] == "in_progress" for e in p["education"])
    # Demo profile is editable like any other
    p2 = client.patch(f"/api/v1/profiles/{p['id']}", json={"headline": "MRV analyst in training"},
                      headers=bearer(r)).json()
    assert p2["headline"] == "MRV analyst in training"


def test_delete_cv_removes_file(client):
    _, r = register(client)
    h = bearer(r)
    cv = upload(client, h, "cv.txt", txt_bytes()).json()
    with SessionLocal() as db:
        path = Path(db.get(CVDocument, __import__("uuid").UUID(cv["id"])).storage_path)
    assert path.exists() and oct(path.stat().st_mode)[-3:] == "600"
    assert client.request("DELETE", f"/api/v1/cvs/{cv['id']}", headers=h).status_code == 204
    assert not path.exists()


def test_account_deletion_removes_cv_files(client):
    email, r = register(client)
    h = bearer(r)
    cv = upload(client, h, "cv.txt", txt_bytes()).json()
    with SessionLocal() as db:
        path = Path(db.get(CVDocument, __import__("uuid").UUID(cv["id"])).storage_path)
    client.request("DELETE", "/api/v1/me", json={"confirm_email": email}, headers=h)
    assert not path.exists()
    with SessionLocal() as db:
        assert db.get(CVDocument, __import__("uuid").UUID(cv["id"])) is None


def test_consent_without_key_uses_rules_and_says_so(client):
    _, r = register(client)
    h = bearer(r)
    client.patch("/api/v1/me", json={"ai_processing_consent": True}, headers=h)
    body = upload(client, h, "cv.txt", txt_bytes()).json()
    assert body["parse_method"] == "rules"
    assert "no Anthropic API key" in body["parsed_data"]["warnings"][0]


def test_claude_used_only_with_consent(client, monkeypatch):
    calls = []

    def fake(text, client=None):
        calls.append(text)
        return ({"full_name": "Abhishek Kumar", "headline": None, "location": None, "summary": None, "education": [],
                 "experience": [{"title": "Area Coordinator", "organization": "PANI Sansthan", "project": None,
                                 "location": None, "start": "2023-06", "end": None, "current": True,
                                 "highlights": []}],
                 "skills": [{"name": "MRV", "category": "method", "evidence": "Supported MRV"}], "tools": [],
                 "certifications": [], "projects": [], "achievements": [], "languages": [], "interests": [],
                 "warnings": ["Extracted by Claude."]}, 1234)

    monkeypatch.setattr("app.services.cv_ai.ai_available", lambda: True)
    monkeypatch.setattr("app.services.cv_ai.parse_with_claude", fake)
    _, r = register(client)
    h = bearer(r)
    assert upload(client, h, "cv.txt", txt_bytes()).json()["parse_method"] == "rules"
    assert calls == []  # no consent, nothing sent
    client.patch("/api/v1/me", json={"ai_processing_consent": True}, headers=h)
    body = upload(client, h, "cv.txt", txt_bytes()).json()
    assert body["parse_method"] == "claude" and len(calls) == 1
    assert body["parsed_data"]["experience"][0]["start"] == "2023-06-01"
    with SessionLocal() as db:
        run = db.scalars(select(AgentRun).where(AgentRun.agent == "cv_parser").order_by(AgentRun.started_at.desc())).first()
        assert run.tokens_used == 1234 and run.output_summary["method"] == "claude"


def test_claude_evidence_filter_drops_invented_skills():
    from types import SimpleNamespace

    from app.services.cv_ai import AICV, AISkill, parse_with_claude
    parsed = AICV(full_name="A", skills=[AISkill(name="MRV", category="method", evidence="Supported MRV work"),
                                         AISkill(name="Python", category="tool", evidence="Built Python pipelines")])
    fake_client = SimpleNamespace(messages=SimpleNamespace(parse=lambda **kw: SimpleNamespace(
        stop_reason="end_turn", parsed_output=parsed, usage=SimpleNamespace(input_tokens=10, output_tokens=5))))
    data, tokens = parse_with_claude("I supported MRV work in the field.", client=fake_client)
    assert [s["name"] for s in data["skills"]] == ["MRV"]
    assert "Python" in data["warnings"][1] and tokens == 15
