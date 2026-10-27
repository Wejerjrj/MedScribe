"""rendez-vous pris en ligne : vu par le médecin (étape 19.5, pastille de l'agenda)

Revision ID: 1a9b5c7d3e2f
Revises: e5a6b7c8d9f0
Create Date: 2026-10-28 03:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1a9b5c7d3e2f'
down_revision: Union[str, Sequence[str], None] = 'e5a6b7c8d9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Vide : un rendez-vous en ligne à venir pas encore vu allume la pastille (ceux saisis par le médecin ne comptent pas).
    op.add_column('rendez_vous', sa.Column('vu_le', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Seule l'information « déjà vu » est perdue.
    with op.batch_alter_table('rendez_vous') as batch:
        batch.drop_column('vu_le')
