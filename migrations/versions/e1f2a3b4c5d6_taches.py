"""taches

Revision ID: e1f2a3b4c5d6
Revises: d0e1f2a3b4c5
Create Date: 2026-10-14 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e1f2a3b4c5d6'
down_revision: Union[str, Sequence[str], None] = 'd0e1f2a3b4c5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'taches',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=True),
        sa.Column('texte', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('echeance', sa.Date(), nullable=False),
        sa.Column('faite_le', sa.DateTime(timezone=True), nullable=True),  # UTC
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_taches_doctor_id'), 'taches', ['doctor_id'], unique=False)
    op.create_index(op.f('ix_taches_patient_id'), 'taches', ['patient_id'], unique=False)
    op.create_index(op.f('ix_taches_echeance'), 'taches', ['echeance'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_taches_echeance'), table_name='taches')
    op.drop_index(op.f('ix_taches_patient_id'), table_name='taches')
    op.drop_index(op.f('ix_taches_doctor_id'), table_name='taches')
    op.drop_table('taches')
