"""Écoute en direct : notes prises par l'IA pendant la consultation (étape 13.1d)

Revision ID: d8e9f0a1b2c3
Revises: c7d8e9f0a1b2
Create Date: 2026-10-18 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8e9f0a1b2c3'
down_revision: Union[str, Sequence[str], None] = 'c7d8e9f0a1b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('flux_audio', sa.Column('notes', sa.Text(), nullable=True))  # chiffré (Fernet)
    op.add_column('flux_audio', sa.Column('notes_coupes', sa.Text(), nullable=True))  # chiffré (Fernet)
    op.add_column('flux_audio', sa.Column('notes_le', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('flux_audio') as batch_op:
        batch_op.drop_column('notes_le')
        batch_op.drop_column('notes_coupes')
        batch_op.drop_column('notes')
