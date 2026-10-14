"""fichier rattaché à une consultation (PDF de consentement)

Revision ID: a3b4c5d6e7f8
Revises: f2a3b4c5d6e7
Create Date: 2026-10-14 19:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3b4c5d6e7f8'
down_revision: Union[str, Sequence[str], None] = 'f2a3b4c5d6e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Mode « batch » : SQLite ne sait pas ajouter une clé étrangère à une table existante (la table est recréée).
    with op.batch_alter_table('fichiers') as batch:
        batch.add_column(sa.Column('consultation_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_fichiers_consultation_id', 'consultations', ['consultation_id'], ['id'],
                                 ondelete='SET NULL')
        batch.create_index(batch.f('ix_fichiers_consultation_id'), ['consultation_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('fichiers') as batch:
        batch.drop_index(batch.f('ix_fichiers_consultation_id'))
        batch.drop_constraint('fk_fichiers_consultation_id', type_='foreignkey')
        batch.drop_column('consultation_id')
