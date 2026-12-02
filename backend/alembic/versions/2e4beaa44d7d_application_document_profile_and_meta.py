"""application document profile and meta

Revision ID: 2e4beaa44d7d
Revises: 36f1844708fc
Create Date: 2026-12-02 04:47:58.469494

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy  # noqa: F401
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '2e4beaa44d7d'
down_revision: Union[str, Sequence[str], None] = '36f1844708fc'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    
    op.add_column('application_documents', sa.Column('profile_id', sa.UUID(), nullable=True))
    op.add_column('application_documents', sa.Column('meta', postgresql.JSONB(astext_type=sa.Text()), server_default='{}', nullable=False))
    op.create_foreign_key(op.f('fk_application_documents_profile_id_candidate_profiles'), 'application_documents', 'candidate_profiles', ['profile_id'], ['id'], ondelete='SET NULL')
    


def downgrade() -> None:
    """Downgrade schema."""
    
    op.drop_constraint(op.f('fk_application_documents_profile_id_candidate_profiles'), 'application_documents', type_='foreignkey')
    op.drop_column('application_documents', 'meta')
    op.drop_column('application_documents', 'profile_id')
    
