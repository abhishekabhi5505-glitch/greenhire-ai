"""job last_seen_at and normalized_company

Revision ID: cd0aaf8f56b6
Revises: 5ee7705ba972
Create Date: 2026-12-01 11:25:54.906157

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'cd0aaf8f56b6'
down_revision: Union[str, Sequence[str], None] = '5ee7705ba972'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("normalized_company", sa.String(length=300), nullable=True))
    op.add_column("jobs", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_jobs_normalized_company"), "jobs", ["normalized_company"], unique=False)
    # The initial migration declared this key with use_alter inside create_table, so it was never created.
    op.create_foreign_key(op.f("fk_user_preferences_active_profile_id_candidate_profiles"), "user_preferences",
                          "candidate_profiles", ["active_profile_id"], ["id"], ondelete="SET NULL")


def downgrade() -> None:
    op.drop_constraint(op.f("fk_user_preferences_active_profile_id_candidate_profiles"), "user_preferences",
                       type_="foreignkey")
    op.drop_index(op.f("ix_jobs_normalized_company"), table_name="jobs")
    op.drop_column("jobs", "last_seen_at")
    op.drop_column("jobs", "normalized_company")
