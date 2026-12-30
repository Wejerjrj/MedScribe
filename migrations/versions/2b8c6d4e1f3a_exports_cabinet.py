"""practice export built in the background by the worker (step 19.7)

Revision ID: 2b8c6d4e1f3a
Revises: 1a9b5c7d3e2f
Create Date: 2026-10-28 04:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2b8c6d4e1f3a'
down_revision: Union[str, Sequence[str], None] = '1a9b5c7d3e2f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # No health data here: the state of the export, its progress and the name of the encrypted file on the disk.
    op.create_table(
        'exports_cabinet',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('statut', sa.String(length=10), nullable=False),
        sa.Column('fait', sa.Integer(), nullable=False),
        sa.Column('total', sa.Integer(), nullable=False),
        sa.Column('fichier', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('fini_le', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_exports_cabinet_doctor_id'), 'exports_cabinet', ['doctor_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # Pending exports are forgotten (their encrypted files are erased by the purge, or by hand).
    op.drop_index(op.f('ix_exports_cabinet_doctor_id'), table_name='exports_cabinet')
    op.drop_table('exports_cabinet')
