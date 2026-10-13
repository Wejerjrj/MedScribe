"""profil medecin

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-10-13 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a7b8c9d0e1f2'
down_revision: Union[str, Sequence[str], None] = 'f6a7b8c9d0e1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Nullables : les comptes existants n'ont pas ces informations (l'interface leur demande de compléter le profil).
    op.add_column('doctors', sa.Column('adresse_cabinet', sa.String(length=300), nullable=True))
    op.add_column('doctors', sa.Column('code_postal', sa.String(length=5), nullable=True))
    op.add_column('doctors', sa.Column('ville', sa.String(length=100), nullable=True))
    op.add_column('doctors', sa.Column('telephone', sa.String(length=30), nullable=True))
    op.add_column('doctors', sa.Column('numero_am', sa.String(length=9), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('doctors') as batch:  # SQLite : suppression de colonnes par recréation de la table
        for colonne in ('numero_am', 'telephone', 'ville', 'code_postal', 'adresse_cabinet'):
            batch.drop_column(colonne)
