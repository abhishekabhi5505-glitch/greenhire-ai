"""Performance check: fill a separate database with synthetic jobs and time the busiest API calls.

    createdb greenhire_perf && psql -d greenhire_perf -c 'CREATE EXTENSION vector'
    DATABASE_URL=postgresql+psycopg://greenhire:greenhire@localhost:5432/greenhire_perf \
        uv run alembic upgrade head
    DATABASE_URL=...greenhire_perf PYTHONPATH=. uv run python scripts/perf_check.py --jobs 20000

The database name must end in "_perf" so this can never write synthetic jobs into a real database. The jobs are
marked with the source "perf-synthetic" and are never shown anywhere else.
"""
import argparse
import os
import random
import statistics
import sys
import time
import uuid
from datetime import UTC, datetime, timedelta

if not os.environ.get("DATABASE_URL", "").rstrip("/").endswith("_perf"):
    sys.exit("Set DATABASE_URL to a database whose name ends in _perf")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("JWT_SECRET", "perf-check-secret-that-is-long-enough-123")

from fastapi.testclient import TestClient
from sqlalchemy import event, func, insert, select

from app.core.rate_limit import hit  # noqa: F401
from app.db.session import SessionLocal, engine
from app.models import Job, JobSource
from app.models.enums import SourceKind, VerificationStatus, WorkArrangement

TITLES = ["Carbon Analyst", "MRV Specialist", "ESG Analyst", "Sustainability Manager", "Climate Policy Advisor",
          "Carbon Project Developer", "Soil Carbon Scientist", "GHG Accounting Lead", "CDR Project Manager",
          "Renewable Energy Engineer", "BRSR Reporting Associate", "Climate Risk Analyst", "Biochar Specialist"]
COMPANIES = [f"Company {i}" for i in range(400)]
SKILLS = ["MRV", "GHG Accounting", "Verra VCS", "Gold Standard", "ISO 14064", "Python", "GIS", "Remote Sensing",
          "Life Cycle Assessment", "CSRD", "BRSR", "TCFD", "Scope 3", "Biochar", "Soil Carbon", "Stakeholder Engagement"]
PARA = ("You will support carbon project design, monitoring, reporting and verification across our portfolio of "
        "nature-based and engineered removal projects. The role works with field teams, registries and buyers, "
        "prepares GHG inventories under ISO 14064 and the GHG Protocol, and reviews methodologies such as VM0042. ")
CATS = ["carbon", "cdr", "esg", "sustainability", "climate", "mrv", "renewables", "policy"]


def seed(n: int) -> None:
    with SessionLocal() as db:
        src = db.scalar(select(JobSource).where(JobSource.key == "perf-synthetic"))
        if src is None:
            src = JobSource(key="perf-synthetic", name="Synthetic jobs for the performance check", kind=SourceKind.api,
                            enabled=False)
            db.add(src)
            db.flush()
        have = db.scalar(select(func.count()).select_from(Job).where(Job.source_id == src.id)) or 0
        rng = random.Random(42)
        now = datetime.now(UTC)
        rows = []
        for i in range(have, n):
            title = f"{rng.choice(TITLES)} {i}"
            ext = uuid.uuid4().hex
            rows.append({
                "id": uuid.uuid4(), "source_id": src.id, "external_id": ext, "title": title,
                "normalized_title": title.lower(), "company_name": rng.choice(COMPANIES),
                "normalized_company": None, "source_url": f"https://perf.invalid/jobs/{ext}",
                "normalized_url": f"perf.invalid/jobs/{ext}", "content_hash": ext,
                "description": PARA * rng.randint(3, 8), "skills": rng.sample(SKILLS, 5),
                "categories": rng.sample(CATS, 2), "country_codes": [rng.choice(["IN", "US", "GB", "DE", "KE"])],
                "work_arrangement": rng.choice(list(WorkArrangement)),
                "verification_status": rng.choice([VerificationStatus.open_unverified, VerificationStatus.verified_open]),
                "india_eligible": rng.choice([True, False, None]), "relevance_score": rng.random(),
                "posted_at": now - timedelta(days=rng.randint(0, 60)), "discovered_at": now - timedelta(days=rng.randint(0, 60)),
                "is_fixture": False, "raw": {}, "responsibilities": [], "qualifications": [], "eligible_countries": [],
                "eligible_regions": [],
            })
            if len(rows) == 2000:
                db.execute(insert(Job), rows)
                rows = []
        if rows:
            db.execute(insert(Job), rows)
        db.commit()
        db.execute(__import__("sqlalchemy").text("ANALYZE jobs"))
        db.commit()
        print(f"jobs in the perf database: {db.scalar(select(func.count()).select_from(Job))}")


QUERIES = {"n": 0}


@event.listens_for(engine, "before_cursor_execute")
def _count(*_a):
    QUERIES["n"] += 1


def timed(c: TestClient, label: str, method: str, path: str, h: dict, runs: int = 5, **kw) -> None:
    ms, qs = [], []
    first = None
    for i in range(runs):
        QUERIES["n"] = 0
        t = time.perf_counter()
        r = c.request(method, path, headers=h, **kw)
        dt = (time.perf_counter() - t) * 1000
        assert r.status_code < 400, (path, r.status_code, r.text[:200])
        if i == 0:
            first = dt
        ms.append(dt)
        qs.append(QUERIES["n"])
    print(f"{label:46s} first {first:8.0f} ms   median {statistics.median(ms[1:] or ms):7.0f} ms   "
          f"queries {qs[-1]:4d}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=20000)
    args = ap.parse_args()
    seed(args.jobs)
    import app.api.routes as routes_pkg  # noqa: F401
    from app.main import app
    for mod in ("app.core.rate_limit", "app.api.routes.auth", "app.api.routes.profiles", "app.api.routes.toolkit",
                "app.api.routes.notifications", "app.api.routes.admin"):
        m = sys.modules.get(mod) or __import__(mod, fromlist=["x"])
        if hasattr(m, "hit"):
            m.hit = lambda *a, **k: None
    with TestClient(app) as c:
        email = f"perf-{uuid.uuid4().hex[:8]}@example.org"
        r = c.post("/api/v1/auth/register", json={"email": email, "password": "perf-check-password-1",
                                                  "full_name": "Perf Check"})
        h = {"Authorization": f"Bearer {r.json()['access_token']}"}
        c.post("/api/v1/profiles/demo", headers=h)
        A = "/api/v1"
        timed(c, "jobs, newest first", "GET", f"{A}/jobs", h)
        timed(c, "jobs, Boolean search", "GET", f"{A}/jobs", h, params={"q": "carbon AND (MRV OR biochar)"})
        timed(c, "jobs, search sorted by relevance", "GET", f"{A}/jobs", h,
              params={"q": "soil carbon", "sort": "relevance"})
        timed(c, "jobs, filters (sector, remote, India, 30 days)", "GET", f"{A}/jobs", h,
              params={"category": "carbon", "arrangement": "remote", "india_eligible": True, "posted_within_days": 30})
        timed(c, "jobs, page 40", "GET", f"{A}/jobs", h, params={"page": 40})
        timed(c, "jobs, sorted by match (scores all jobs once)", "GET", f"{A}/jobs", h, params={"sort": "match"})
        timed(c, "jobs, facets", "GET", f"{A}/jobs/facets", h)
        timed(c, "dashboard overview", "GET", f"{A}/stats/overview", h)
        timed(c, "dashboard breakdown by industry", "GET", f"{A}/stats/breakdown", h, params={"by": "industry"})
        timed(c, "potential employers", "GET", f"{A}/companies/potential", h)
        timed(c, "skill gaps", "GET", f"{A}/agents/skill-gaps", h)


if __name__ == "__main__":
    main()
