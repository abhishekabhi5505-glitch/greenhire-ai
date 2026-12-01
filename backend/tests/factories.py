"""Clearly labelled test fixtures. Every job created here has is_fixture=True."""
import uuid
from datetime import UTC, datetime, timedelta

from app.models import Job, JobSource
from app.models.enums import SourceKind, VerificationStatus, WorkArrangement


def fixture_source(db, key=None):
    src = JobSource(key=key or f"fixture-{uuid.uuid4().hex[:6]}", name="Fixture source", kind=SourceKind.api,
                    enabled=True)
    db.add(src)
    db.flush()
    return src


def fixture_job(db, source, **kw):
    n = uuid.uuid4().hex[:8]
    defaults = {
        "source_id": source.id, "external_id": n, "title": f"Fixture Carbon Analyst {n}", "normalized_title": "carbon analyst",
        "company_name": "Fixture Co", "source_url": f"https://example.org/jobs/{n}", "normalized_url": f"example.org/jobs/{n}",
        "content_hash": n, "is_fixture": True, "work_arrangement": WorkArrangement.remote,
        "verification_status": VerificationStatus.open_unverified, "discovered_at": datetime.now(UTC),
    }
    defaults.update(kw)
    job = Job(**defaults)
    db.add(job)
    db.flush()
    return job


def days_ago(n):
    return datetime.now(UTC) - timedelta(days=n)
