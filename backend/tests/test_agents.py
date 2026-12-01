import uuid
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agents import remote, specialist
from app.db.session import SessionLocal
from app.models import AgentRun, Job
from app.models.enums import RemoteScope, VerificationStatus, WorkArrangement
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register

API = "/api/v1"


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.agents.hit", lambda *a, **k: None)
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)


def _word():
    """A unique token so searches only find this test's fixture jobs."""
    return "zq" + uuid.uuid4().hex[:8]


def _jobs(*specs):
    with SessionLocal() as db:
        src = fixture_source(db)
        ids = [fixture_job(db, src, **kw).id for kw in specs]
        db.commit()
    return ids


# ---------------------------------------------------------------- Specialist

def test_specialist_tags_climate_jobs_with_evidence():
    r = specialist.classify("Carbon Project Analyst", "Support Verra VCS projects, MRV and soil carbon programmes.")
    assert "carbon" in r["categories"]
    assert r["relevance_score"] >= 0.6
    assert {"Verra VCS", "MRV"} <= set(r["skills"])
    assert r["evidence"]["carbon"]


def test_specialist_ignores_a_single_passing_mention():
    r = specialist.classify("Senior Data Engineer", "Build pipelines. We care about sustainability.")
    assert r["categories"] == [] and r["relevance_score"] == 0.0


def test_specialist_esg_reporting():
    r = specialist.classify("ESG Reporting Analyst", "Prepare BRSR and CSRD disclosures and scope 3 GHG accounting.")
    assert {"esg", "carbon_accounting"} <= set(r["categories"])


# ---------------------------------------------------------------- Remote

@pytest.mark.parametrize("title,loc,desc,arr,scope,india", [
    ("Carbon Analyst", "Remote", "Work from anywhere in the world.", "remote", "worldwide", True),
    ("ESG Analyst", "Remote - US", "Must be authorized to work in the United States.", "remote",
     "country_restricted", False),
    ("MRV Specialist", "Remote", "Candidates based in India or Kenya.", "remote", "country_restricted", True),
    ("Climate Finance Associate", "Remote", "Open to candidates in APAC.", "remote", "region_restricted", None),
    ("Policy Analyst", "Remote, EMEA only", "", "remote", "region_restricted", False),
    ("Data Analyst", "Remote", "Join our team.", "remote", "unknown", None),
    ("Sustainability Manager", "London, UK", "This is a hybrid role.", "hybrid", "not_remote", False),
    ("Soil Carbon Lead", "Berlin, Germany", "On-site. Visa sponsorship available.", "onsite", "not_remote", None),
    ("Programme Officer", "Udaipur, Rajasthan", "Field-based role in villages.", "field_based", "not_remote", True),
])
def test_remote_eligibility(title, loc, desc, arr, scope, india):
    r = remote.assess(title, loc, desc)
    assert (r["work_arrangement"].value, r["remote_scope"].value, r["india_eligible"]) == (arr, scope, india)
    assert r["evidence"]


def test_remote_evidence_quotes_the_right_sentence():
    r = remote.assess("Manager", "London, UK", "Great benefits. This is a hybrid role, 3 days in office.")
    assert r["evidence"].startswith("This is a hybrid role")


def test_admin_reclassify_runs_are_logged(client, monkeypatch):
    from app.core.config import get_settings
    email = f"admin-{uuid.uuid4().hex[:6]}@example.org"
    monkeypatch.setattr(get_settings(), "admin_emails", [email])
    _, r = register(client, email)
    w = _word()
    [jid] = _jobs({"title": f"MRV Analyst {w}", "location_raw": "Remote", "description": "Work from anywhere.",
                   "work_arrangement": WorkArrangement.unknown})
    for name in ("specialist", "remote"):
        res = client.post(f"{API}/agents/{name}/run", headers=bearer(r))
        assert res.status_code == 200, res.text
    with SessionLocal() as db:
        job = db.get(Job, jid)
        assert "mrv" in job.categories and job.remote_scope == RemoteScope.worldwide and job.india_eligible is True
        agents = set(db.scalars(select(AgentRun.agent).where(AgentRun.trigger == "manual")).all())
        assert {"specialist", "remote"} <= agents
    _, other = register(client)
    assert client.post(f"{API}/agents/remote/run", headers=bearer(other)).status_code == 403


# ---------------------------------------------------------------- Career Intelligence / Application Assistant

def _demo(client, h):
    return client.post(f"{API}/profiles/demo", headers=h).json()


def test_skill_gaps_come_from_stored_jobs(client):
    _, r = register(client)
    h = bearer(r)
    _demo(client, h)
    w = _word()
    _jobs(*[{"title": f"Carbon Analyst {w}", "categories": ["carbon"], "skills": ["Python", "MRV", "Gold Standard"]}
            for _ in range(3)])
    res = client.get(f"{API}/agents/skill-gaps", headers=h)
    assert res.status_code == 200
    body = res.json()
    gaps = {g["skill"]: g for g in body["gaps"]}
    assert "Python" in gaps and gaps["Python"]["jobs"] >= 3
    assert all(ex["url"].startswith("https://example.org/") for ex in gaps["Python"]["examples"])
    assert "MRV" not in gaps  # the demo profile has MRV
    assert body["jobs_considered"] >= 3


def test_skill_gaps_need_a_profile(client):
    _, r = register(client)
    assert client.get(f"{API}/agents/skill-gaps", headers=bearer(r)).status_code == 404


def test_job_fit_checklist(client):
    _, r = register(client)
    h = bearer(r)
    _demo(client, h)
    [jid] = _jobs({"title": f"MRV Analyst {_word()}", "skills": ["MRV", "Python"], "india_eligible": False,
                   "eligibility_evidence": "Must be based in the US", "experience_min_years": 5})
    body = client.get(f"{API}/agents/job-fit/{jid}", headers=h).json()
    assert "MRV" in body["matched_skills"] and "Python" in body["missing_skills"]
    items = {c["item"]: c for c in body["checklist"]}
    assert items["May not be open to candidates in India"]["status"] == "warn"
    assert "Salary not disclosed" in items
    assert body["job"]["salary"] == "Not disclosed"


def test_expired_jobs_are_not_offered(client):
    _, r = register(client)
    h = bearer(r)
    _demo(client, h)
    [jid] = _jobs({"title": "Old job", "verification_status": VerificationStatus.expired})
    assert client.get(f"{API}/agents/job-fit/{jid}", headers=h).status_code == 404


# ---------------------------------------------------------------- Assistant: rules mode

def chat(client, h, text, **kw):
    return client.post(f"{API}/assistant/chat", headers=h, json={"messages": [{"role": "user", "content": text}], **kw})


def test_rules_mode_search_cites_real_links(client):
    _, r = register(client)
    h = bearer(r)
    w = _word()
    _jobs({"title": f"Soil Carbon Analyst {w}", "india_eligible": True, "categories": ["carbon", "agriculture"]},
          {"title": f"Carbon Data Lead {w}", "india_eligible": False, "categories": ["carbon"]})
    res = chat(client, h, f"find {w} jobs open to India")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["mode"] == "rules"
    assert f"Soil Carbon Analyst {w}" in body["reply"] and f"Carbon Data Lead {w}" not in body["reply"]
    assert "Salary: Not disclosed" in body["reply"]
    assert [c["title"] for c in body["citations"]] == [f"Soil Carbon Analyst {w}"]
    assert body["citations"][0]["url"].startswith("https://example.org/jobs/")


def test_rules_mode_says_when_nothing_matches(client):
    _, r = register(client)
    body = chat(client, bearer(r), f"{_word()} biochar roles").json()
    assert "No open jobs matched" in body["reply"] or "no open jobs stored" in body["reply"]
    assert body["citations"] == []


def test_rules_mode_skill_gaps_and_sources(client):
    _, r = register(client)
    h = bearer(r)
    assert "don't have a profile" in chat(client, h, "what skills am I missing?").json()["reply"]
    body = chat(client, h, "which sources are connected?").json()
    assert "Connected job sources" in body["reply"]


def test_chat_validation_and_logging(client):
    _, r = register(client)
    h = bearer(r)
    bad = client.post(f"{API}/assistant/chat", headers=h, json={"messages": [{"role": "assistant", "content": "hi"}]})
    assert bad.status_code == 422
    client.cookies.clear()
    assert client.post(f"{API}/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]}).status_code == 401
    run_id = chat(client, h, "hello").json()["run_id"]
    runs = client.get(f"{API}/agents/runs", headers=h).json()
    assert runs[0]["id"] == run_id and runs[0]["agent"] == "assistant" and runs[0]["status"] == "succeeded"
    # Other users never see these runs
    _, r2 = register(client)
    assert all(x["id"] != run_id for x in client.get(f"{API}/agents/runs?all_users=true", headers=bearer(r2)).json())


def test_chat_rejects_someone_elses_profile(client):
    _, a = register(client)
    pid = _demo(client, bearer(a))["id"]
    _, b = register(client)
    assert chat(client, bearer(b), "hi", profile_id=pid).status_code == 404


# ---------------------------------------------------------------- Assistant: Claude mode (fake client)

class FakeClaude:
    """Scripted stand-in for anthropic.Anthropic: each call pops the next list of blocks."""

    def __init__(self, script):
        self.script, self.calls = list(script), []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.calls.append(kw)
        blocks, stop = self.script.pop(0)
        return SimpleNamespace(content=blocks, stop_reason=stop, usage=SimpleNamespace(input_tokens=100, output_tokens=20))


def tool_use(name, **inp):
    return SimpleNamespace(type="tool_use", id=f"tu_{uuid.uuid4().hex[:6]}", name=name, input=inp)


def text(t):
    return SimpleNamespace(type="text", text=t)


def _claude_chat(user_id, messages, fake):
    from app.agents import assistant
    from app.models import User
    with SessionLocal() as db:
        return assistant.chat(db, db.get(User, uuid.UUID(user_id)), messages, client=fake)


def test_claude_mode_uses_tools_and_strips_invented_links(client):
    _, r = register(client)
    uid = r.json()["user"]["id"]
    w = _word()
    _jobs({"title": f"MRV Analyst {w}", "source_url": f"https://example.org/jobs/{w}"})
    fake = FakeClaude([
        ([tool_use("search_jobs", query=w)], "tool_use"),
        ([text(f"- MRV Analyst {w}: https://example.org/jobs/{w}\n- Also try https://made-up.example.com/job/1")],
         "end_turn"),
    ])
    out = _claude_chat(uid, [{"role": "user", "content": f"any {w} roles?"}], fake)
    assert out["mode"] == "claude" and out["tools_used"] == ["search_jobs"]
    assert f"https://example.org/jobs/{w}" in out["reply"]
    assert "made-up.example.com" not in out["reply"] and "[link removed" in out["reply"]
    assert any("Removed 1 link" in x for x in out["warnings"])
    assert [c["title"] for c in out["citations"]] == [f"MRV Analyst {w}"]
    # The tool result sent back to Claude carries the real job
    tool_result = fake.calls[1]["messages"][-1]["content"][0]
    assert w in tool_result["content"] and tool_result["is_error"] is False
    with SessionLocal() as db:
        run = db.get(AgentRun, uuid.UUID(out["run_id"]))
        assert run.tokens_used == 240 and run.output_summary["tools"] == ["search_jobs"]


def test_claude_mode_without_consent_hides_profile_tools(client):
    _, r = register(client)
    uid = r.json()["user"]["id"]
    _demo(client, bearer(r))
    fake = FakeClaude([([tool_use("my_profile")], "tool_use"), ([text("Turn on AI processing in Settings.")], "end_turn")])
    out = _claude_chat(uid, [{"role": "user", "content": "what is in my profile?"}], fake)
    offered = {t["name"] for t in fake.calls[0]["tools"]}
    assert "my_profile" not in offered and "search_jobs" in offered
    assert "not allowed" in fake.calls[1]["messages"][-1]["content"][0]["content"].lower()
    assert "Settings" in out["reply"]


def test_claude_mode_with_consent_reads_profile(client):
    _, r = register(client)
    h = bearer(r)
    client.patch(f"{API}/me", headers=h, json={"ai_processing_consent": True})
    _demo(client, h)
    fake = FakeClaude([([tool_use("my_profile")], "tool_use"), ([text("You know MRV.")], "end_turn")])
    _claude_chat(r.json()["user"]["id"], [{"role": "user", "content": "what do I know?"}], fake)
    assert "my_profile" in {t["name"] for t in fake.calls[0]["tools"]}
    assert "MRV" in fake.calls[1]["messages"][-1]["content"][0]["content"]


def test_claude_mode_stops_runaway_tool_loops(client):
    _, r = register(client)
    fake = FakeClaude([([tool_use("market_overview")], "tool_use")] * 10)
    out = _claude_chat(r.json()["user"]["id"], [{"role": "user", "content": "loop"}], fake)
    assert len(fake.calls) == 6 and any("too many" in x for x in out["warnings"])
