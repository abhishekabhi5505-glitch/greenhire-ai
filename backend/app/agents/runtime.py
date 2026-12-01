"""Every agent run is recorded in agent_runs: who started it, what went in, what came out, tokens and errors."""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.models import AgentRun


@contextmanager
def agent_run(db: Session, agent: str, trigger: str, user_id=None, input: dict | None = None) -> Iterator[AgentRun]:
    """Open a run, yield it for the agent to fill in (items_processed, tokens_used, output_summary, warnings).

    Status ends as succeeded, partial (finished with warnings) or failed. A failure is committed before the
    exception propagates, so failed runs are always visible in the log.
    """
    run = AgentRun(agent=agent, trigger=trigger, user_id=user_id, status="running", input=input or {},
                   output_summary={}, warnings=[], items_processed=0, tokens_used=0)
    db.add(run)
    db.flush()
    try:
        yield run
    except Exception as exc:
        db.rollback()
        failed = AgentRun(agent=agent, trigger=trigger, user_id=user_id, status="failed", input=input or {},
                          output_summary={}, warnings=[], items_processed=0, tokens_used=run.tokens_used or 0,
                          error=f"{type(exc).__name__}: {exc}"[:2000], finished_at=datetime.now(UTC))
        db.add(failed)
        db.commit()
        raise
    run.status = "failed" if run.error else ("partial" if run.warnings else "succeeded")
    run.finished_at = datetime.now(UTC)
    db.commit()
