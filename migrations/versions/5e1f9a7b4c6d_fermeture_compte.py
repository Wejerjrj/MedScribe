"""fermeture du compte du médecin (18.7h)

Revision ID: 5e1f9a7b4c6d
Revises: 4d0e8f6a3b5c
Create Date: 2026-10-29 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5e1f9a7b4c6d'
down_revision: Union[str, Sequence[str], None] = '4d0e8f6a3b5c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('doctors', sa.Column('fermeture_demandee_le', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('doctors') as batch:
        batch.drop_column('fermeture_demandee_le')
