"""company categories and research

Revision ID: 36f1844708fc
Revises: cd0aaf8f56b6
Create Date: 2026-12-01 11:39:20.740196

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy  # noqa: F401
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '36f1844708fc'
down_revision: Union[str, Sequence[str], None] = 'cd0aaf8f56b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("companies", sa.Column("categories", postgresql.ARRAY(sa.String(length=40)), nullable=False,
                                         server_default="{}"))
    op.add_column("companies", sa.Column("research", postgresql.JSONB(astext_type=sa.Text()), nullable=False,
                                         server_default="{}"))


def downgrade() -> None:
    op.drop_column("companies", "research")
    op.drop_column("companies", "categories")
