"""Écoute en direct : langues entendues dans la consultation et langue du dernier passage (étape 13.1f1e1)

Revision ID: e9f0a1b2c3d4
Revises: d8e9f0a1b2c3
Create Date: 2026-10-19 12:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e9f0a1b2c3d4'
down_revision: Union[str, Sequence[str], None] = 'd8e9f0a1b2c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('flux_audio', sa.Column('langues', sa.Text(), nullable=True))  # chiffré (Fernet)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('flux_audio') as batch_op:
        batch_op.drop_column('langues')
