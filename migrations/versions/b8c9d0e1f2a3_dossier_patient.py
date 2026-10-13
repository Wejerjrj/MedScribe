"""dossier patient

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-10-14 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b8c9d0e1f2a3'
down_revision: Union[str, Sequence[str], None] = 'a7b8c9d0e1f2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Colonnes chiffrées (Fernet) : stockées comme du texte. Les antécédents existants ne sont PAS triés automatiquement
# (allergies mêlées au reste) : l'interface invite le médecin à les ranger lui-même.
CHIFFREES = ('numero_secu', 'allergies', 'traitements_fond', 'poids_kg', 'taille_cm', 'groupe_sanguin',
             'medecin_traitant')


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('patients', sa.Column('sexe', sa.String(length=1), nullable=True))
    for colonne in CHIFFREES:
        op.add_column('patients', sa.Column(colonne, sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('patients') as batch:  # SQLite : suppression de colonnes par recréation de la table
        for colonne in (*reversed(CHIFFREES), 'sexe'):
            batch.drop_column(colonne)
