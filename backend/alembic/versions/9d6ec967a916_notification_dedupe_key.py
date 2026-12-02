"""notification dedupe key

Revision ID: 9d6ec967a916
Revises: 2e4beaa44d7d
Create Date: 2026-12-02 05:56:40.197207

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = '9d6ec967a916'
down_revision: Union[str, Sequence[str], None] = '2e4beaa44d7d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    op.add_column('notifications', sa.Column('dedupe_key', sa.String(length=200), nullable=True))
    op.create_index(op.f('ix_notifications_dedupe_key'), 'notifications', ['dedupe_key'], unique=False)
    


def downgrade() -> None:
    """Downgrade schema."""
    
    op.drop_index(op.f('ix_notifications_dedupe_key'), table_name='notifications')
    op.drop_column('notifications', 'dedupe_key')
    
