"""liens sécurisés vers le PDF d'une consultation, envoyés au patient par e-mail (16.5e3)

Revision ID: b2d3f4a5c6e7
Revises: a1c2e3f4b5d6
Create Date: 2026-10-26 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2d3f4a5c6e7'
down_revision: Union[str, Sequence[str], None] = 'a1c2e3f4b5d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'liens_documents',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('consultation_id', sa.Integer(), nullable=False),
        sa.Column('genre', sa.String(length=12), nullable=False),
        sa.Column('jeton_empreinte', sa.String(length=64), nullable=False),  # SHA-256 du jeton, jamais le jeton
        sa.Column('courriel_id', sa.Integer(), nullable=True),
        sa.Column('expire_le', sa.DateTime(timezone=True), nullable=False),
        sa.Column('revoque_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('bloque_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('essais_rates', sa.Integer(), server_default='0', nullable=False),
        sa.Column('ouvertures', sa.Integer(), server_default='0', nullable=False),
        sa.Column('derniere_ouverture', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['consultation_id'], ['consultations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['courriel_id'], ['courriels.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('jeton_empreinte'),
    )
    op.create_index('ix_liens_documents_doctor_id', 'liens_documents', ['doctor_id'])
    op.create_index('ix_liens_documents_patient_id', 'liens_documents', ['patient_id'])
    op.create_index('ix_liens_documents_consultation_id', 'liens_documents', ['consultation_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_liens_documents_consultation_id', table_name='liens_documents')
    op.drop_index('ix_liens_documents_patient_id', table_name='liens_documents')
    op.drop_index('ix_liens_documents_doctor_id', table_name='liens_documents')
    op.drop_table('liens_documents')
