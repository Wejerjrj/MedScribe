"""text message reminders 24 h before appointments: setting, practice time zone, time reminded

Revision ID: a9b0c1d2e3f4
Revises: f8a9b0c1d2e3
Create Date: 2026-10-15 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9b0c1d2e3f4'
down_revision: Union[str, Sequence[str], None] = 'f8a9b0c1d2e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('doctors', sa.Column('rappels_actifs', sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column('doctors', sa.Column('fuseau', sa.String(length=64), server_default='Europe/Paris', nullable=False))
    op.add_column('rendez_vous', sa.Column('rappel_pour', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('rendez_vous') as batch:
        batch.drop_column('rappel_pour')
    with op.batch_alter_table('doctors') as batch:
        batch.drop_column('fuseau')
        batch.drop_column('rappels_actifs')
