"""Phase 10: scheduled runs, alerts and notifications."""
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
import respx
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import AgentRun, Application, Notification, ScheduledTask, User, UserPreference
from app.models.enums import ApplicationStage, NotificationChannel, ScheduleFrequency
from app.services import notify, schedules
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register

API = "/api/v1"
IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr("app.core.rate_limit.hit", lambda *a, **k: None)
    monkeypatch.setattr("app.api.routes.notifications.hit", lambda *a, **k: None)
    from app.core.config import get_settings
    s = get_settings()
    for k in ("smtp_host", "smtp_from", "resend_api_key"):
        monkeypatch.setattr(s, k, None)
    monkeypatch.setattr("app.agents.verification.run", lambda *a, **k: {"checked": 0})


def _user(client, demo=True):
    _, r = register(client)
    h = bearer(r)
    if demo:
        client.post(f"{API}/profiles/demo", headers=h)
    return h, uuid.UUID(r.json()["user"]["id"])


def _word():
    return "zq" + uuid.uuid4().hex[:8]


def _jobs(*titles, **kw):
    with SessionLocal() as db:
        src = fixture_source(db)
        ids = [fixture_job(db, src, title=t, description="MRV and GHG accounting for soil carbon projects. "
                           "Remote, open to candidates in India.", skills=["MRV", "GHG Accounting"],
                           categories=["carbon", "mrv"], **kw).id for t in titles]
        db.commit()
    return ids


def _notes(uid, type_=None):
    with SessionLocal() as db:
        q = select(Notification).where(Notification.user_id == uid)
        if type_:
            q = q.where(Notification.type == type_)
        return list(db.scalars(q))


# ---------------------------------------------------------------- timing

def _task(freq, hour=None, weekday=None):
    return ScheduledTask(frequency=freq, run_hour_local=hour, run_weekday=weekday)


def test_next_run_times():
    now = datetime(2026, 12, 2, 5, 0, tzinfo=UTC)  # 10:30 in India, a Wednesday
    assert schedules.next_run(_task(ScheduleFrequency.every_6h), now, IST) == now + timedelta(hours=6)
    daily = schedules.next_run(_task(ScheduleFrequency.daily, 8), now, IST).astimezone(IST)
    assert (daily.day, daily.hour) == (3, 8)  # 08:00 today has passed, so tomorrow
    later = schedules.next_run(_task(ScheduleFrequency.daily, 18), now, IST).astimezone(IST)
    assert (later.day, later.hour) == (2, 18)
    weekly = schedules.next_run(_task(ScheduleFrequency.weekly, 9, 0), now, IST).astimezone(IST)
    assert (weekly.weekday(), weekly.day, weekly.hour) == (0, 7, 9)


# ---------------------------------------------------------------- schedules API

def test_schedule_crud_limits_and_privacy(client):
    h, _ = _user(client, demo=False)
    r = client.post(f"{API}/schedules", headers=h, json={"name": "Morning", "frequency": "daily", "run_hour_local": 7,
                                                        "categories": ["carbon"]})
    assert r.status_code == 201
    s = r.json()
    assert s["next_run_at"] and s["steps"] == {"verify": True, "match": True, "dedupe": True, "notify": True}
    assert client.post(f"{API}/schedules", headers=h, json={"name": "x", "frequency": "hourly"}).status_code == 422
    assert client.post(f"{API}/schedules", headers=h,
                       json={"name": "x", "frequency": "daily", "source_keys": ["linkedin-scraper"]}).status_code == 422
    off = client.patch(f"{API}/schedules/{s['id']}", headers=h, json={"enabled": False}).json()
    assert off["next_run_at"] is None
    for i in range(4):
        client.post(f"{API}/schedules", headers=h, json={"name": f"s{i}", "frequency": "every_12h"})
    assert client.post(f"{API}/schedules", headers=h, json={"name": "six", "frequency": "daily"}).status_code == 409
    other, _ = _user(client, demo=False)
    assert client.patch(f"{API}/schedules/{s['id']}", headers=other, json={"enabled": True}).status_code == 404
    assert client.get(f"{API}/schedules", headers=other).json()["items"] == []
    assert client.delete(f"{API}/schedules/{s['id']}", headers=h).status_code == 204


# ---------------------------------------------------------------- a scheduled run end to end

def _schedule(uid, **kw):
    with SessionLocal() as db:
        t = ScheduledTask(user_id=uid, name=kw.pop("name", "Test run"), frequency=ScheduleFrequency.every_6h,
                          next_run_at=datetime.now(UTC) - timedelta(minutes=1), enabled=True,
                          steps={"verify": True, "match": True, "dedupe": True, "notify": True}, **kw)
        db.add(t)
        db.commit()
        return t.id


def _prefs(uid, **kw):
    with SessionLocal() as db:
        p = db.scalar(select(UserPreference).where(UserPreference.user_id == uid)) or UserPreference(user_id=uid)
        for k, v in kw.items():
            setattr(p, k, v)
        db.add(p)
        db.commit()


def test_scheduled_run_discovers_matches_and_notifies(client, monkeypatch):
    _, uid = _user(client)
    _prefs(uid, min_match_for_alert=0)
    w = _word()
    calls = []

    def fake_run_all(db, trigger, user_id, **kw):
        calls.append(trigger)
        _jobs(f"MRV Analyst {w}", f"Carbon Project Coordinator {w}")
        return [{"source": "fixture", "skipped": False, "created": 2},
                {"source": "slow", "skipped": True, "reason": "Ran recently"}]

    monkeypatch.setattr("app.services.discovery.run_all", fake_run_all)
    sid = _schedule(uid, queries=[w])
    with SessionLocal() as db:
        summary = schedules.run_task(db, db.get(ScheduledTask, sid))
    assert calls == ["schedule"]
    assert summary["jobs_created"] == 2 and summary["sources_skipped"] == 1 and summary["new_jobs"] == 2
    assert summary["matches_above_threshold"] == 2
    n = _notes(uid, "new_matches")
    assert len(n) == 1 and n[0].title.startswith("2 new jobs match your profile") and w in n[0].body
    with SessionLocal() as db:
        t = db.get(ScheduledTask, sid)
        assert t.last_status == "succeeded" and t.next_run_at > datetime.now(UTC) + timedelta(hours=5)
        run = db.scalar(select(AgentRun).where(AgentRun.scheduled_task_id == sid))
        assert run.agent == "scheduler" and run.output_summary["new_jobs"] == 2


def test_schedule_categories_and_threshold_narrow_alerts(client, monkeypatch):
    _, uid = _user(client)
    _prefs(uid, min_match_for_alert=101)  # nothing can reach it
    w = _word()
    monkeypatch.setattr("app.services.discovery.run_all", lambda *a, **k: (_jobs(f"MRV Lead {w}"), [])[1])
    sid = _schedule(uid, queries=[w], categories=["esg"])
    with SessionLocal() as db:
        out = schedules.run_task(db, db.get(ScheduledTask, sid))
    assert out["new_jobs"] == 0 and _notes(uid) == []


def test_failed_run_is_recorded_and_reported(client, monkeypatch):
    _, uid = _user(client)

    def boom(*a, **k):
        raise RuntimeError("network down")

    monkeypatch.setattr("app.services.discovery.run_all", boom)
    sid = _schedule(uid)
    with SessionLocal() as db:
        out = schedules.run_task(db, db.get(ScheduledTask, sid))
        t = db.get(ScheduledTask, sid)
        assert t.last_status == "failed" and t.next_run_at is not None and "network down" in out["error"]
        assert db.scalar(select(AgentRun).where(AgentRun.agent == "scheduler", AgentRun.user_id == uid)).status == "failed"
    assert _notes(uid, "run_failed")[0].title == 'Scheduled run "Test run" failed'


def test_tick_runs_only_due_schedules(client, monkeypatch):
    _, uid = _user(client, demo=False)
    monkeypatch.setattr("app.services.discovery.run_all", lambda *a, **k: [])
    due = _schedule(uid, name="due")
    later = _schedule(uid, name="later")
    with SessionLocal() as db:
        db.get(ScheduledTask, later).next_run_at = datetime.now(UTC) + timedelta(hours=2)
        db.commit()
        schedules.tick(db)
        assert db.get(ScheduledTask, due).last_run_at is not None
        assert db.get(ScheduledTask, later).last_run_at is None


# ---------------------------------------------------------------- alerts

def _app(uid, **kw):
    with SessionLocal() as db:
        a = Application(user_id=uid, job_title=kw.pop("job_title", "Carbon Analyst"), company_name="Acme", **kw)
        db.add(a)
        db.commit()
        return a.id


def test_follow_up_reminder_is_sent_once_and_not_for_closed_cards(client):
    _, uid = _user(client, demo=False)
    past = datetime.now(UTC) - timedelta(hours=1)
    aid = _app(uid, stage=ApplicationStage.applied, follow_up_at=past)
    _app(uid, stage=ApplicationStage.rejected, follow_up_at=past, job_title="Closed one")
    with SessionLocal() as db:
        schedules.run_alerts(db)
        db.commit()
        schedules.run_alerts(db)
        db.commit()
    n = _notes(uid, "follow_up")
    assert len(n) == 1 and n[0].link == f"/applications/{aid}"


def test_deadline_alert_for_tracked_jobs_not_applied(client):
    _, uid = _user(client, demo=False)
    jid = _jobs("Biochar Coordinator", deadline_at=datetime.now(UTC) + timedelta(days=2, hours=1))[0]
    _app(uid, job_id=jid, stage=ApplicationStage.interested)
    with SessionLocal() as db:
        schedules.run_alerts(db)
        db.commit()
    n = _notes(uid, "deadline")
    assert len(n) == 1 and "closes in 2 days" in n[0].title


def test_saved_search_alerts_only_for_new_jobs(client):
    h, uid = _user(client, demo=False)
    w = _word()
    _jobs(f"Old role {w}")
    r = client.post(f"{API}/saved-searches", headers=h, json={"name": "Soil", "query": w, "filters": {"india_eligible": False, "junk": 1}})
    assert r.status_code == 201 and "junk" not in r.json()["filters"]
    assert client.post(f"{API}/saved-searches", headers=h, json={"name": "Bad", "query": "(carbon"}).status_code == 422
    with SessionLocal() as db:
        schedules.run_alerts(db)
        db.commit()
    assert _notes(uid, "saved_search") == []  # the older job does not count
    _jobs(f"New role {w}")
    with SessionLocal() as db:
        schedules.run_alerts(db)
        db.commit()
    n = _notes(uid, "saved_search")
    assert len(n) == 1 and n[0].title == '1 new job for "Soil"' and f"New role {w}" in n[0].body


# ---------------------------------------------------------------- notifications API and email

def test_notification_centre(client):
    h, uid = _user(client, demo=False)
    with SessionLocal() as db:
        u = db.get(User, uid)
        for i in range(3):
            notify.notify(db, u, "system", f"Note {i}")
        db.commit()
    body = client.get(f"{API}/notifications", headers=h).json()
    assert body["total"] == 3 and body["unread"] == 3 and body["email"]["configured"] is False
    nid = body["items"][0]["id"]
    assert client.post(f"{API}/notifications/{nid}/read", headers=h).json()["read"] is True
    assert client.get(f"{API}/notifications/unread-count", headers=h).json()["unread"] == 2
    other, _ = _user(client, demo=False)
    assert client.post(f"{API}/notifications/{nid}/read", headers=other).status_code == 404
    assert client.post(f"{API}/notifications/read-all", headers=h).json()["marked"] == 2
    assert client.get(f"{API}/notifications?unread=true", headers=h).json()["total"] == 0
    assert client.delete(f"{API}/notifications/{nid}", headers=h).status_code == 204


@respx.mock
def test_email_is_sent_through_resend_and_failures_are_kept(client, monkeypatch):
    from pydantic import SecretStr

    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "smtp_from", "alerts@greenhire.example")
    monkeypatch.setattr(s, "resend_api_key", SecretStr("re_test"))
    route = respx.post(notify.RESEND_URL).mock(return_value=httpx.Response(200, json={"id": "e1"}))
    _, uid = _user(client, demo=False)
    with SessionLocal() as db:
        u = db.get(User, uid)
        out = notify.notify(db, u, "system", "Hello", "Body", "/jobs")
        db.commit()
        assert [n.channel for n in out] == [NotificationChannel.in_app, NotificationChannel.email]
        assert out[1].delivery_status == "delivered"
        sent = route.calls[0].request
        assert sent.headers["authorization"] == "Bearer re_test" and u.email.encode() in sent.content
        route.mock(return_value=httpx.Response(422))
        failed = notify.notify(db, u, "system", "Again")[1]
        assert failed.delivery_status == "failed" and "422" in failed.delivery_error
        u.preferences.notify_email = False
        assert [n.channel for n in notify.notify(db, u, "system", "Quiet")] == [NotificationChannel.in_app]
        db.commit()


def test_in_app_off_still_remembers_reminders(client):
    h, uid = _user(client, demo=False)
    _prefs(uid, notify_in_app=False)
    with SessionLocal() as db:
        u = db.get(User, uid)
        notify.notify(db, u, "follow_up", "x", dedupe_key="k1")
        db.commit()
        assert notify.already_sent(db, uid, "k1")
    assert client.get(f"{API}/notifications", headers=h).json()["total"] == 0


def test_admin_alert_run_needs_admin(client):
    h, _ = _user(client, demo=False)
    assert client.post(f"{API}/alerts/run", headers=h).status_code == 403
