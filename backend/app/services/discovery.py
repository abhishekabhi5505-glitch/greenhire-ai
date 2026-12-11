"""Run job sources: fetch through a connector, ingest, update the source's health, log an agent run."""
import importlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.runtime import agent_run
from app.core import budget
from app.integrations import http as http_mod
from app.integrations.catalog import SOURCES_BY_KEY, SourceSpec
from app.integrations.sources.base import CLIMATE_QUERIES, Connector, ConnectorError, NotConfigured
from app.integrations.status import resolve_status
from app.models import JobSource
from app.models.enums import SourceKind, SourceStatus
from app.services import ingest

USABLE = (SourceStatus.fully_integrated, SourceStatus.partially_integrated, SourceStatus.temporarily_failing)
# Paid or quota-limited providers get short query lists.
QUERIES: dict[str, list[str]] = {
    "google_jobs": ["carbon analyst", "ESG analyst", "sustainability analyst", "MRV specialist"],
    "adzuna": ["carbon", "ESG", "sustainability", "climate", "MRV"],
    "himalayas": ["carbon", "sustainability", "ESG", "climate"],
    "tavily": ["carbon analyst", "MRV", "ESG analyst"],
}
SEARCH_QUERIES = ["carbon", "climate", "sustainability"]
# With a time budget (serverless), a new source is only started when at least this many seconds are left
SOURCE_RESERVE_SECONDS = 45
OUT_OF_TIME = "Not run: this run used its time limit. It goes first next time."


class SourceUnavailable(Exception):
    pass


def make_connector(spec: SourceSpec, client, config: dict) -> Connector:
    module, _, cls = spec.connector.rpartition(".")
    return getattr(importlib.import_module(module), cls)(spec, client, config)


def queries_for(spec: SourceSpec, row: JobSource) -> list[str]:
    if row.config and row.config.get("queries"):
        return list(row.config["queries"])
    if spec.key in QUERIES:
        return QUERIES[spec.key]
    if spec.kind in (SourceKind.search, SourceKind.career_page):
        return SEARCH_QUERIES
    return CLIMATE_QUERIES


def min_interval(spec: SourceSpec) -> timedelta:
    minutes = spec.min_interval_minutes
    if spec.kind in (SourceKind.search, SourceKind.career_page):
        minutes = max(minutes, 1440)  # search quotas: once a day
    return timedelta(minutes=minutes)


def run_source(db: Session, key: str, trigger: str = "manual", user_id=None, force: bool = False) -> dict:
    spec = SOURCES_BY_KEY.get(key)
    row = db.scalar(select(JobSource).where(JobSource.key == key))
    if spec is None or row is None:
        raise SourceUnavailable(f"Unknown source {key}")
    if row.status not in USABLE:
        raise SourceUnavailable(f"{spec.name}: {row.status_reason}")
    if not row.enabled:
        raise SourceUnavailable(f"{spec.name} is turned off")
    from app.services.integrations import blocked_for_source
    if reason := blocked_for_source(db, key):
        raise SourceUnavailable(reason)
    now = datetime.now(UTC)
    if not force and row.last_run_at and now - row.last_run_at < min_interval(spec):
        nxt = row.last_run_at + min_interval(spec)
        return {"source": key, "skipped": True, "reason": f"Ran recently. Next run allowed after {nxt.isoformat()}"}

    counts = {"created": 0, "updated": 0, "unchanged": 0, "duplicate": 0, "not_climate": 0, "invalid": 0}
    with agent_run(db, "discovery", trigger, user_id, {"source": key, "force": force}) as run:
        keep_all = spec.kind == SourceKind.ats
        connector = None
        stopped_early = False
        try:
            with http_mod.client() as client:
                config = dict(row.config or {})
                if spec.kind == SourceKind.ats:
                    config["boards"] = [*config.get("boards", []), *company_boards(db)]
                connector = make_connector(spec, client, config)
                for raw in connector.fetch(queries_for(spec, row)):
                    if budget.expired():
                        stopped_early = True
                        run.warnings = [*run.warnings, "Stopped early at the time limit; the rest comes next run"]
                        break
                    try:
                        with db.begin_nested():
                            counts[ingest.ingest(db, row, raw,
                                                 keep_non_climate=keep_all and raw.company_is_climate)] += 1
                    except Exception as exc:  # noqa: BLE001 - one bad record must not lose the batch
                        counts["invalid"] += 1
                        run.warnings = [*run.warnings, f"Skipped a record: {type(exc).__name__}"][:20]
        except (ConnectorError, NotConfigured) as exc:
            run.error = str(exc)[:2000]
        # A board list is only complete when the whole fetch finished
        if connector is not None and not run.error and not stopped_early \
                and getattr(connector, "complete_companies", None):
            counts["no_longer_listed"] = mark_unlisted(db, row, connector.complete_companies, now)
        run.items_processed = sum(counts.values())
        run.output_summary = {"source": key, **counts, "requests": connector.requests if connector else 0}
        if connector and connector.warnings:
            run.warnings = [*run.warnings, *connector.warnings][:20]
        row.last_run_at = now
        if run.error:
            row.consecutive_failures = (row.consecutive_failures or 0) + 1
            row.last_error, row.last_error_at = run.error, now
        else:
            row.consecutive_failures = 0
            row.last_success_at = now
            row.jobs_found_total = (row.jobs_found_total or 0) + counts["created"]
        row.status, row.status_reason = resolve_status(spec, row.consecutive_failures)
        result = {"source": key, "skipped": False, "run_id": str(run.id), "error": run.error, **counts}
        if stopped_early:
            result["stopped_early"] = True
    return result


def company_boards(db: Session) -> list[dict]:
    """Job boards the company research agent found. Watch-list employers count as climate employers; for the
    rest only climate roles are kept."""
    from app.models import Company
    rows = db.scalars(select(Company).where(Company.ats_type.is_not(None), Company.ats_slug.is_not(None))).all()
    return [{"ats": c.ats_type, "slug": c.ats_slug, "company": c.name, "climate": c.is_seed,
             "sector": (c.categories or [None])[0]} for c in rows]


def mark_unlisted(db: Session, source: JobSource, companies: list[str], run_started: datetime) -> int:
    """An employer board API returns every open job. A job it no longer returns has been taken down."""
    from app.models import Job, JobVerification
    from app.models.enums import VerificationStatus
    gone = db.scalars(select(Job).where(
        Job.source_id == source.id, Job.company_name.in_(companies),
        Job.verification_status.not_in((VerificationStatus.removed, VerificationStatus.expired)),
        (Job.last_seen_at.is_(None)) | (Job.last_seen_at < run_started))).all()
    for job in gone:
        job.verification_status = VerificationStatus.removed
        job.last_checked_at = run_started
        db.add(JobVerification(job_id=job.id, method="source_api", result_status=VerificationStatus.removed,
                               evidence={"reason": f"No longer listed on {job.company_name}'s job board API",
                                         "source": source.key}, suspicious_flags=[]))
    db.flush()
    return len(gone)


def run_all(db: Session, trigger: str = "manual", user_id=None, force: bool = False,
            kinds: tuple[SourceKind, ...] | None = None) -> list[dict]:
    # Least recently run first, so when a time limit cuts a run short the sources it missed go first next time
    rows = db.scalars(select(JobSource).where(JobSource.enabled.is_(True), JobSource.status.in_(USABLE))
                      .order_by(JobSource.last_run_at.asc().nulls_first(), JobSource.key)).all()
    out = []
    for row in rows:
        spec = SOURCES_BY_KEY.get(row.key)
        if spec is None or (kinds and spec.kind not in kinds):
            continue
        if budget.expired(SOURCE_RESERVE_SECONDS):
            out.append({"source": row.key, "skipped": True, "reason": OUT_OF_TIME})
            continue
        try:
            out.append(run_source(db, row.key, trigger, user_id, force))
        except SourceUnavailable as exc:
            out.append({"source": row.key, "skipped": True, "reason": str(exc)})
    return out
