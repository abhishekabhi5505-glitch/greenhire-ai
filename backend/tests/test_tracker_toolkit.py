"""Phase 9: application tracker and the toolkit drafts. Drafts may only use facts from the profile."""
import io
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pymupdf
import pytest
from docx import Document

from app.agents import toolkit
from app.db.session import SessionLocal
from app.models import AgentRun, CandidateProfile, Job
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register

API = "/api/v1"
DESC = ("We need a Carbon Project Analyst with MRV, GHG accounting and Verra VCS experience. Knowledge of "
        "regenerative agriculture is a plus. You will support farmer onboarding and field data collection.")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.toolkit.hit", lambda *a, **k: None)
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)


def _job(**kw):
    with SessionLocal() as db:
        src = fixture_source(db)
        j = fixture_job(db, src, **{"title": "Carbon Project Analyst", "company_name": f"Soilco {uuid.uuid4().hex[:5]}",
                                     "description": DESC, "skills": ["MRV", "GHG Accounting", "Verra VCS"], **kw})
        db.commit()
        return j.id


def _user(client, demo=True):
    _, r = register(client)
    h = bearer(r)
    if demo:
        client.post(f"{API}/profiles/demo", headers=h)
    return h, r.json()["user"]["id"]


def _col(board, stage):
    return next(c for c in board["columns"] if c["stage"] == stage)["cards"]


# ---------------------------------------------------------------- tracker

def test_track_a_job_once_and_move_it(client):
    h, _ = _user(client, demo=False)
    jid = _job()
    r = client.post(f"{API}/applications", headers=h, json={"job_id": str(jid)})
    assert r.status_code == 201
    app = r.json()
    assert app["stage"] == "interested" and app["events"][0]["type"] == "created"
    again = client.post(f"{API}/applications", headers=h, json={"job_id": str(jid)})
    assert again.status_code == 200 and again.json()["id"] == app["id"]
    assert client.get(f"{API}/applications/by-job/{jid}", headers=h).json()["application"]["id"] == app["id"]

    board = client.post(f"{API}/applications/{app['id']}/move", headers=h, json={"stage": "applied"}).json()
    card = _col(board, "applied")[0]
    assert card["applied_at"] and card["follow_up_at"] and not card["follow_up_due"]
    d = client.get(f"{API}/applications/{app['id']}", headers=h).json()
    kinds = [(e["type"], e["to_stage"]) for e in d["events"]]
    assert ("stage_change", "applied") in kinds and any(t == "follow_up" for t, _ in kinds)

    client.post(f"{API}/applications/{app['id']}/move", headers=h, json={"stage": "rejected"})
    d = client.get(f"{API}/applications/{app['id']}", headers=h).json()
    assert d["follow_up_at"] is None  # closed cards have no pending reminder


def test_manual_card_order_notes_and_follow_up_due(client):
    h, _ = _user(client, demo=False)
    ids = [client.post(f"{API}/applications", headers=h,
                       json={"job_title": f"Role {i}", "company_name": "Acme", "job_url": "https://acme.example/jobs/1"}
                       ).json()["id"] for i in range(3)]
    board = client.post(f"{API}/applications/{ids[2]}/move", headers=h, json={"stage": "interested", "position": 0}).json()
    assert [c["id"] for c in _col(board, "interested")] == [ids[2], ids[0], ids[1]]

    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = client.patch(f"{API}/applications/{ids[0]}", headers=h,
                     json={"follow_up_at": past, "recruiter_name": "Priya Sharma", "notes": "Referred by a friend"})
    assert r.status_code == 200 and r.json()["follow_up_due"]
    assert client.get(f"{API}/applications", headers=h).json()["follow_ups_due"] == 1
    d = client.post(f"{API}/applications/{ids[0]}/notes", headers=h, json={"text": "Called, they reply next week"}).json()
    assert d["events"][0]["note"] == "Called, they reply next week"

    assert client.post(f"{API}/applications", headers=h, json={"job_title": " ", "company_name": "X"}).status_code == 422
    assert client.patch(f"{API}/applications/{ids[0]}", headers=h,
                        json={"recruiter_email": "not-an-email"}).status_code == 422


def test_cards_are_private(client):
    h, _ = _user(client, demo=False)
    aid = client.post(f"{API}/applications", headers=h, json={"job_title": "R", "company_name": "C"}).json()["id"]
    other, _ = _user(client, demo=False)
    assert client.get(f"{API}/applications/{aid}", headers=other).status_code == 404
    assert client.post(f"{API}/applications/{aid}/move", headers=other, json={"stage": "applied"}).status_code == 404
    assert client.get(f"{API}/applications", headers=other).json()["total"] == 0
    assert client.delete(f"{API}/applications/{aid}", headers=h).status_code == 204
    assert client.get(f"{API}/applications/{aid}", headers=h).status_code == 404


# ---------------------------------------------------------------- toolkit drafts

def _draft(client, h, kind, jid, **kw):
    r = client.post(f"{API}/toolkit/drafts", headers=h, json={"kind": kind, "job_id": str(jid), **kw})
    assert r.status_code == 201, r.text
    return r.json()


def test_tailored_cv_reorders_but_adds_nothing(client):
    h, _ = _user(client)
    d = _draft(client, h, "tailored_cv", _job())
    text = d["content"]
    assert d["generated_by"] == "template" and text.startswith("# Abhishek Kumar")
    assert "MBA (in progress), Manipal University" in text
    skills_line = text.split("## Key skills\n", 1)[1].splitlines()[0]
    assert skills_line.index("MRV") < skills_line.index("Capacity Building")  # asked-for skills first
    assert "Verra VCS" not in text  # the job wants it; the profile does not have it
    assert "Verra VCS" in d["meta"]["missing_skills"] and "[Email]" in d["meta"]["placeholders"]
    exp = text.split("## Experience", 1)[1]
    assert exp.index("Supported monitoring, reporting and verification") < exp.index("Team coordination")


def test_cover_letter_email_note_and_prep_use_profile_facts(client):
    h, _ = _user(client)
    jid = _job()
    with SessionLocal() as db:
        company = db.get(Job, jid).company_name
    letter = _draft(client, h, "cover_letter", jid)["content"]
    assert letter.startswith("Dear Hiring Team,") and f"Carbon Project Analyst role at {company}" in letter
    assert "currently Area Coordinator at PANI Sansthan" in letter and "Verra" not in letter
    assert f"[One or two sentences on why {company}" in letter

    email = _draft(client, h, "recruiter_email", jid)
    assert email["content"].startswith("Subject: Application for Carbon Project Analyst")
    assert "does not send" in email["meta"]["never_sent"]

    note = _draft(client, h, "linkedin_note", jid)
    assert len(note["content"]) <= 300 and note["meta"]["characters"] == len(note["content"])

    prep = _draft(client, h, "interview_prep", jid)["content"]
    assert "### How have you used MRV?" in prep and "From your profile: Supported monitoring" in prep
    missing = prep.split("## Skills they ask for that your profile does not show\n", 1)[1]
    assert missing.startswith("Verra VCS") and "### How have you used Verra VCS?" not in prep
    assert "no checked description" in prep


def test_draft_uses_the_recruiter_on_the_card_and_logs_it(client):
    h, _ = _user(client)
    jid = _job()
    aid = client.post(f"{API}/applications", headers=h, json={"job_id": str(jid)}).json()["id"]
    client.patch(f"{API}/applications/{aid}", headers=h, json={"recruiter_name": "Priya Sharma"})
    d = _draft(client, h, "cover_letter", jid)
    assert d["content"].startswith("Dear Priya,") and d["application_id"] == aid
    detail = client.get(f"{API}/applications/{aid}", headers=h).json()
    assert detail["documents"][0]["id"] == d["id"] and detail["events"][0]["type"] == "document"


def test_ai_polish_needs_consent_and_key(client):
    h, _uid = _user(client)
    d = _draft(client, h, "cover_letter", _job(), use_ai=True)
    assert d["generated_by"] == "template" and "consent" in d["meta"]["warnings"][0]
    client.patch(f"{API}/me", headers=h, json={"ai_processing_consent": True})
    d = _draft(client, h, "cover_letter", _job(), use_ai=True)
    assert d["generated_by"] == "template" and "not set up" in d["meta"]["warnings"][0]


class FakeParse:
    def __init__(self, text):
        self.text, self.calls = text, []
        self.messages = SimpleNamespace(parse=self._parse)

    def _parse(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(parsed_output=toolkit.AIDraft(text=self.text), stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=50, output_tokens=40))


def _profile_and_job(client):
    _h, uid = _user(client)
    jid = _job()
    db = SessionLocal()
    p = db.query(CandidateProfile).filter(CandidateProfile.user_id == uuid.UUID(uid)).first()
    return db, p, db.get(Job, jid)


def test_claude_draft_with_invented_figures_is_discarded(client):
    db, p, job = _profile_and_job(client)
    fake = FakeParse("Dear Hiring Team, I onboarded 1,200 farmers across 40 villages.")
    out = toolkit.draft("cover_letter", p, job, use_ai=True, consent=True, client=fake)
    assert out["generated_by"] == "template" and "1,200" in out["meta"]["warnings"][0]
    sent = fake.calls[0]["messages"][0]["content"]
    assert "Abhishek Kumar" in sent and "<candidate>" in sent
    db.close()


def test_claude_draft_is_kept_and_unclaimed_terms_flagged(client):
    db, p, job = _profile_and_job(client)
    out = toolkit.draft("cover_letter", p, job, use_ai=True, consent=True,
                        client=FakeParse("Dear Hiring Team, I coordinate MRV work and admire your Verra VCS projects."))
    assert out["generated_by"] == "claude" and out["tokens"] == 90
    assert "Verra VCS" in out["meta"]["warnings"][0]
    db.close()


def test_documents_edit_export_and_privacy(client):
    h, _ = _user(client)
    d = _draft(client, h, "tailored_cv", _job())
    r = client.patch(f"{API}/documents/{d['id']}", headers=h, json={"content": d["content"] + "\n- Added by me"})
    assert r.json()["meta"]["edited"] is True
    docx = client.get(f"{API}/documents/{d['id']}/export?format=docx", headers=h)
    assert docx.status_code == 200 and "attachment" in docx.headers["content-disposition"]
    text = "\n".join(p.text for p in Document(io.BytesIO(docx.content)).paragraphs)
    assert "Abhishek Kumar" in text and "Added by me" in text
    pdf = client.get(f"{API}/documents/{d['id']}/export?format=pdf", headers=h)
    assert pdf.headers["content-type"] == "application/pdf"
    assert "Abhishek Kumar" in pymupdf.open(stream=pdf.content, filetype="pdf")[0].get_text()
    assert client.get(f"{API}/documents", headers=h).json()["items"][0]["id"] == d["id"]
    other, _ = _user(client, demo=False)
    assert client.get(f"{API}/documents/{d['id']}", headers=other).status_code == 404
    assert client.get(f"{API}/documents/{d['id']}/export", headers=other).status_code == 404
    assert client.delete(f"{API}/documents/{d['id']}", headers=h).status_code == 204


def test_draft_needs_a_job_and_a_profile(client):
    h, _ = _user(client, demo=False)
    assert client.post(f"{API}/toolkit/drafts", headers=h, json={"kind": "cover_letter", "job_id": str(_job())}
                       ).status_code == 404
    h, _ = _user(client)
    aid = client.post(f"{API}/applications", headers=h, json={"job_title": "R", "company_name": "C"}).json()["id"]
    assert client.post(f"{API}/toolkit/drafts", headers=h, json={"kind": "cover_letter", "application_id": aid}
                       ).status_code == 422
    assert client.post(f"{API}/toolkit/drafts", headers=h, json={"kind": "poem", "job_id": str(_job())}
                       ).status_code == 422


# ---------------------------------------------------------------- analyser, ATS check, roadmap

def test_cv_analysis_flags_missing_dates_and_figures(client):
    h, uid = _user(client)
    out = client.get(f"{API}/toolkit/cv-analysis", headers=h).json()
    by = {c["item"]: c for c in out["checks"]}
    assert by["Dates"]["status"] == "warn" and by["Results with numbers"]["status"] == "warn"
    assert by["Studies in progress"]["status"] == "ok" and out["cv_id"] is None
    with SessionLocal() as db:
        run = db.query(AgentRun).filter(AgentRun.user_id == uuid.UUID(uid), AgentRun.agent == "application_toolkit").first()
        assert run.status == "succeeded"


def test_ats_check_counts_keywords_from_the_posting(client):
    h, _ = _user(client)
    out = client.get(f"{API}/toolkit/ats-check?job_id={_job()}", headers=h).json()
    kw = {k["keyword"]: k["in_profile"] for k in out["keywords"]}
    assert kw["MRV"] is True and kw["Verra VCS"] is False
    assert out["found"] == sum(kw.values()) and out["coverage"] == round(100 * out["found"] / out["total"])
    assert any("only where it is true" in t for t in out["tips"])


def test_roadmap_comes_from_stored_jobs(client):
    h, _ = _user(client)
    out = client.get(f"{API}/toolkit/roadmap", headers=h).json()
    assert "jobs_considered" in out and isinstance(out["plan"], list)
    for phase in out["plan"]:
        for item in phase["items"]:
            assert item["jobs"] >= 1 and "does not recommend specific courses" in item["steps"][1]
