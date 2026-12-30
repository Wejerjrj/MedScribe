"""patient space: access, requests to the doctor, exchanges with Jarvis (17.9)

Revision ID: 4d0e8f6a3b5c
Revises: 3c9d7e5f2a4b
Create Date: 2026-10-28 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4d0e8f6a3b5c'
down_revision: Union[str, Sequence[str], None] = '3c9d7e5f2a4b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'acces_patient',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('lien', sa.String(length=32), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('invite_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('invite_canal', sa.String(length=6), nullable=True),
        sa.Column('revoque_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('bloque_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('session_version', sa.Integer(), server_default='0', nullable=False),
        sa.Column('derniere_connexion', sa.DateTime(timezone=True), nullable=True),
        sa.Column('connexions', sa.Integer(), server_default='0', nullable=False),
        sa.Column('code_empreinte', sa.String(length=64), nullable=True),
        sa.Column('code_canal', sa.String(length=6), nullable=True),
        sa.Column('code_expire_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('code_essais', sa.Integer(), server_default='0', nullable=False),
        sa.Column('echecs', sa.Integer(), server_default='0', nullable=False),
        sa.Column('codes_debut', sa.DateTime(timezone=True), nullable=True),
        sa.Column('codes_nb', sa.Integer(), server_default='0', nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('patient_id'),
        sa.UniqueConstraint('lien'),
    )
    op.create_index('ix_acces_patient_doctor_id', 'acces_patient', ['doctor_id'])
    op.create_table(
        'demandes_patient',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('genre', sa.String(length=12), nullable=False),
        sa.Column('section', sa.String(length=20), nullable=True),
        sa.Column('texte', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('lu_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('traitee_le', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_demandes_patient_doctor_id', 'demandes_patient', ['doctor_id'])
    op.create_index('ix_demandes_patient_patient_id', 'demandes_patient', ['patient_id'])
    op.create_index('ix_demandes_patient_created_at', 'demandes_patient', ['created_at'])
    op.create_table(
        'echanges_patient',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('reponse', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('langue', sa.String(length=5), nullable=False),
        sa.Column('model', sa.String(length=60), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_echanges_patient_doctor_id', 'echanges_patient', ['doctor_id'])
    op.create_index('ix_echanges_patient_patient_id', 'echanges_patient', ['patient_id'])
    op.create_index('ix_echanges_patient_created_at', 'echanges_patient', ['created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('echanges_patient')
    op.drop_table('demandes_patient')
    op.drop_table('acces_patient')
