"""documents médicaux reçus : lecture par l'IA, relecture et validation par le médecin

Revision ID: e7f8a9b0c1d2
Revises: d6e7f8a9b0c1
Create Date: 2026-10-15 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e7f8a9b0c1d2'
down_revision: Union[str, Sequence[str], None] = 'd6e7f8a9b0c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLONNES = ('statut', 'valide_le', 'analyse', 'alertes', 'model', 'prompt_version')


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('fichiers', sa.Column('statut', sa.String(length=10), nullable=True))
    op.add_column('fichiers', sa.Column('valide_le', sa.DateTime(timezone=True), nullable=True))
    # JSON chiffré (Fernet) : stocké comme du texte, comme les autres colonnes EncryptedJSON.
    op.add_column('fichiers', sa.Column('analyse', sa.Text(), nullable=True))
    op.add_column('fichiers', sa.Column('alertes', sa.Text(), nullable=True))
    op.add_column('fichiers', sa.Column('model', sa.String(length=60), nullable=True))
    op.add_column('fichiers', sa.Column('prompt_version', sa.String(length=10), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('fichiers') as batch:
        for colonne in reversed(COLONNES):
            batch.drop_column(colonne)
