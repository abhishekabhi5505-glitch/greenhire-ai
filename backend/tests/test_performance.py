"""Phase 12: scoring every job for "sort by match" only touches jobs whose score is missing or out of date."""
import uuid

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import CandidateProfile, Job, JobMatch
from app.services import matching
from tests.factories import fixture_job, fixture_source
from tests.test_auth import bearer, register


def test_ensure_all_scores_only_stale_jobs(client):
    _, r = register(client)
    pid = client.post("/api/v1/profiles/demo", headers=bearer(r)).json()["id"]
    with SessionLocal() as db:
        src = fixture_source(db)
        ids = [fixture_job(db, src, title=f"Carbon MRV Analyst {uuid.uuid4().hex[:4]}", skills=["MRV"]).id
               for _ in range(3)]
        db.commit()
        p = db.get(CandidateProfile, uuid.UUID(pid))
        mine = Job.id.in_(ids)
        assert matching.ensure_all(db, p, mine) == 3
        db.commit()
        assert matching.ensure_all(db, p, mine) == 0  # nothing changed, nothing recomputed
        stored = {m.job_id: m for m in db.scalars(select(JobMatch).where(JobMatch.profile_id == p.id,
                                                                         JobMatch.job_id.in_(ids)))}
        assert set(stored) == set(ids)
        # the bulk path stores the same score as the one-job path
        one = matching.compute(p, db.get(Job, ids[0]), None)
        assert stored[ids[0]].overall_score == float(one["overall_score"] if one["overall_score"] is not None else -1)
        w = dict(matching.DEFAULT_WEIGHTS, technical_skills=35, experience=15)
        assert matching.ensure_all(db, p, mine, w) == 3  # new weights rescore everything
        db.commit()
        db.get(Job, ids[1]).title = "Senior Carbon MRV Analyst"
        db.commit()
        assert matching.ensure_all(db, p, mine, w) == 1  # only the edited job
        db.commit()
