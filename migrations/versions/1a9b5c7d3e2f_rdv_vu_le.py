"""appointment booked online: seen by the doctor (step 19.5, calendar badge)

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
    # Empty: an upcoming online appointment not seen yet lights up the badge (those entered by the doctor do not count).
    op.add_column('rendez_vous', sa.Column('vu_le', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    # Only the "already seen" information is lost.
    with op.batch_alter_table('rendez_vous') as batch:
        batch.drop_column('vu_le')
