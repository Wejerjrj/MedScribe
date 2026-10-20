"""Israël seulement : anciens comptes français passés en Israël ; pays, RPPS, n° AM et NIR retirés (étape 13.5d)

Revision ID: f0a1b2c3d4e5
Revises: e9f0a1b2c3d4
Create Date: 2026-10-20 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f0a1b2c3d4e5'
down_revision: Union[str, Sequence[str], None] = 'e9f0a1b2c3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Produit vendu en Israël seulement (décision du 18/10) : un compte resté en France passe à l'heure d'Israël (ses
    # rappels SMS) ; son code postal à 5 chiffres reste affiché, à corriger à la prochaine modification du profil.
    op.execute("UPDATE doctors SET fuseau = 'Asia/Jerusalem' WHERE pays = 'FR' OR fuseau = 'Europe/Paris'")
    # RPPS, n° AM (plus lus depuis 13.5b) et NIR (13.5c) : aucune vraie donnée (aucun vrai patient avant la phase 14).
    with op.batch_alter_table('doctors') as batch:
        batch.alter_column('fuseau', existing_type=sa.String(length=64), existing_nullable=False,
                           server_default='Asia/Jerusalem')
        batch.drop_column('pays')
        batch.drop_column('numero_am')
        batch.drop_column('rpps')
    with op.batch_alter_table('patients') as batch:
        batch.drop_column('numero_secu')


def downgrade() -> None:
    """Downgrade schema."""
    # Colonnes recréées VIDES (leurs valeurs sont perdues) ; tous les comptes sont en Israël.
    with op.batch_alter_table('patients') as batch:
        batch.add_column(sa.Column('numero_secu', sa.Text(), nullable=True))  # chiffré (Fernet)
    with op.batch_alter_table('doctors') as batch:
        batch.add_column(sa.Column('rpps', sa.String(length=20), nullable=True))
        batch.add_column(sa.Column('numero_am', sa.String(length=9), nullable=True))
        batch.add_column(sa.Column('pays', sa.String(length=2), server_default='FR', nullable=False))
        batch.alter_column('fuseau', existing_type=sa.String(length=64), existing_nullable=False,
                           server_default='Europe/Paris')
    op.execute("UPDATE doctors SET pays = 'IL'")
