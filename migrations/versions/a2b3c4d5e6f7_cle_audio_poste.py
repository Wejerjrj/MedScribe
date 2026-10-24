"""clé de l'audio gardé sur le poste : 32 octets chiffrés par médecin, donnés au médecin connecté (étape 14.3b2)

Revision ID: a2b3c4d5e6f7
Revises: f0a1b2c3d4e5
Create Date: 2026-10-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a2b3c4d5e6f7'
down_revision: Union[str, Sequence[str], None] = 'f0a1b2c3d4e5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Jeton Fernet stocké en binaire (EncryptedBytes) ; vide jusqu'à la première demande du médecin.
    op.add_column('doctors', sa.Column('cle_audio', sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # L'audio gardé sur les postes avec cette clé devient illisible (48 h au plus, puis effacé par le navigateur).
    with op.batch_alter_table('doctors') as batch:
        batch.drop_column('cle_audio')
