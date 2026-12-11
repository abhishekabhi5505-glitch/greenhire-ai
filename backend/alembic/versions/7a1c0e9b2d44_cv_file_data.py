"""CV file bytes can be kept in the database (serverless hosting has no lasting disk)

Revision ID: 7a1c0e9b2d44
Revises: 435986ef4cd7
Create Date: 2026-12-11 12:00:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '7a1c0e9b2d44'
down_revision: str | Sequence[str] | None = '435986ef4cd7'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('cv_documents', sa.Column('file_data', sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    op.drop_column('cv_documents', 'file_data')
