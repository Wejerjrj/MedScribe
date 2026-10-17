"""consultation validée corrigée : versions remplacées gardées (historique), date de la dernière modification

Revision ID: c1d2e3f4a5b6
Revises: b0c1d2e3f4a5
Create Date: 2026-10-17 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c1d2e3f4a5b6'
down_revision: Union[str, Sequence[str], None] = 'b0c1d2e3f4a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Liste JSON chiffrée (Fernet) : stockée comme du texte, comme les autres colonnes EncryptedJSON.
    op.add_column('consultations', sa.Column('versions', sa.Text(), nullable=True))
    op.add_column('consultations', sa.Column('modifiee_le', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('consultations') as batch:
        batch.drop_column('modifiee_le')
        batch.drop_column('versions')
