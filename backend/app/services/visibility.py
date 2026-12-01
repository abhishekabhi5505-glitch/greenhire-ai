"""Which jobs a request may see. Test fixtures never appear outside the test environment."""
from sqlalchemy import ColumnElement, and_

from app.core.config import get_settings
from app.models import Job


def visible_jobs() -> ColumnElement[bool]:
    clauses = [Job.duplicate_of_id.is_(None)]
    if get_settings().environment != "test":
        clauses.append(Job.is_fixture.is_(False))
    return and_(*clauses)
