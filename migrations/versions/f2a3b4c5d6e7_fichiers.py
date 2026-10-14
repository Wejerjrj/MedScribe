"""fichiers du dossier patient (PDF de consentement, documents reçus)

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-10-14 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2a3b4c5d6e7'
down_revision: Union[str, Sequence[str], None] = 'e1f2a3b4c5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'fichiers',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('categorie', sa.String(length=20), nullable=False),
        sa.Column('nom', sa.Text(), nullable=False),  # chiffré (Fernet)
        sa.Column('type_mime', sa.String(length=60), nullable=False),
        sa.Column('taille', sa.Integer(), nullable=False),
        sa.Column('contenu', sa.LargeBinary(), nullable=False),  # chiffré (Fernet)
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_fichiers_doctor_id'), 'fichiers', ['doctor_id'], unique=False)
    op.create_index(op.f('ix_fichiers_patient_id'), 'fichiers', ['patient_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_fichiers_patient_id'), table_name='fichiers')
    op.drop_index(op.f('ix_fichiers_doctor_id'), table_name='fichiers')
    op.drop_table('fichiers')
