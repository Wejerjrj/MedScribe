"""verrouillage_compte

Revision ID: a1b2c3d4e5f6
Revises: eccf8a47b0fd
Create Date: 2026-10-13 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = 'eccf8a47b0fd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('doctors', sa.Column('failed_logins', sa.Integer(), server_default='0', nullable=False))
    op.add_column('doctors', sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('doctors', 'locked_until')
    op.drop_column('doctors', 'failed_logins')
