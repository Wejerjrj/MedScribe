"""photo du patient : JPEG 256 px ré-encodé puis chiffré (étape 17.3e)

Revision ID: e5a6b7c8d9f0
Revises: d4f5a6b7c8e9
Create Date: 2026-10-27 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e5a6b7c8d9f0'
down_revision: Union[str, Sequence[str], None] = 'd4f5a6b7c8e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Jeton Fernet stocké en binaire (EncryptedBytes) ; vide tant que le médecin n'a pas ajouté de photo.
    op.add_column('patients', sa.Column('photo', sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Les photos des patients sont perdues (rien d'autre du dossier).
    with op.batch_alter_table('patients') as batch:
        batch.drop_column('photo')
