"""rendez-vous

Revision ID: d0e1f2a3b4c5
Revises: c9d0e1f2a3b4
Create Date: 2026-10-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd0e1f2a3b4c5'
down_revision: Union[str, Sequence[str], None] = 'c9d0e1f2a3b4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'rendez_vous',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=True),
        sa.Column('nom_libre', sa.Text(), nullable=True),  # encrypted (Fernet)
        sa.Column('debut', sa.DateTime(timezone=True), nullable=False),  # UTC
        sa.Column('duree_minutes', sa.Integer(), nullable=False),
        sa.Column('motif', sa.Text(), nullable=True),  # encrypted (Fernet)
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_rendez_vous_doctor_id'), 'rendez_vous', ['doctor_id'], unique=False)
    op.create_index(op.f('ix_rendez_vous_patient_id'), 'rendez_vous', ['patient_id'], unique=False)
    op.create_index(op.f('ix_rendez_vous_debut'), 'rendez_vous', ['debut'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_rendez_vous_debut'), table_name='rendez_vous')
    op.drop_index(op.f('ix_rendez_vous_patient_id'), table_name='rendez_vous')
    op.drop_index(op.f('ix_rendez_vous_doctor_id'), table_name='rendez_vous')
    op.drop_table('rendez_vous')
