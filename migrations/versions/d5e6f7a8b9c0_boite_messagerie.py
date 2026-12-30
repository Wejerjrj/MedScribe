"""the doctor's MedScribe mailbox: addresses, received e-mails, attachments (step 16.5c)

Revision ID: d5e6f7a8b9c0
Revises: c4d5e6f7a8b9
Create Date: 2026-10-25 23:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5e6f7a8b9c0'
down_revision: Union[str, Sequence[str], None] = 'c4d5e6f7a8b9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'adresses_messagerie',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=True),
        sa.Column('alias', sa.String(length=40), nullable=False),
        sa.Column('active', sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('alias'),
    )
    op.create_index('ix_adresses_messagerie_doctor_id', 'adresses_messagerie', ['doctor_id'])
    op.create_table(
        'courriels',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=True),
        sa.Column('sens', sa.String(length=10), server_default='recu', nullable=False),
        sa.Column('empreinte_message', sa.String(length=64), nullable=False),
        sa.Column('expediteur', sa.Text(), nullable=False),  # encrypted (Fernet), like the Text columns below
        sa.Column('expediteur_empreinte', sa.String(length=64), nullable=True),
        sa.Column('expediteur_nom', sa.Text(), nullable=True),
        sa.Column('repondre_a', sa.Text(), nullable=True),
        sa.Column('expediteur_verifie', sa.Boolean(), nullable=False),
        sa.Column('indesirable', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('sujet', sa.Text(), nullable=False),
        sa.Column('texte', sa.Text(), nullable=False),
        sa.Column('alertes', sa.Text(), nullable=False),
        sa.Column('recu_le', sa.DateTime(timezone=True), nullable=False),
        sa.Column('lu_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('doctor_id', 'empreinte_message', name='uq_courriels_doctor_message'),
    )
    op.create_index('ix_courriels_doctor_id', 'courriels', ['doctor_id'])
    op.create_index('ix_courriels_patient_id', 'courriels', ['patient_id'])
    op.create_index('ix_courriels_expediteur_empreinte', 'courriels', ['expediteur_empreinte'])
    op.create_index('ix_courriels_created_at', 'courriels', ['created_at'])
    op.create_table(
        'pieces_jointes_courriel',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('courriel_id', sa.Integer(), nullable=False),
        sa.Column('nom', sa.Text(), nullable=False),  # encrypted
        sa.Column('type_mime', sa.String(length=60), nullable=False),
        sa.Column('taille', sa.Integer(), nullable=False),
        sa.Column('contenu', sa.LargeBinary(), nullable=False),  # encrypted
        sa.ForeignKeyConstraint(['courriel_id'], ['courriels.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_pieces_jointes_courriel_courriel_id', 'pieces_jointes_courriel', ['courriel_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_pieces_jointes_courriel_courriel_id', table_name='pieces_jointes_courriel')
    op.drop_table('pieces_jointes_courriel')
    for index in ('ix_courriels_created_at', 'ix_courriels_expediteur_empreinte', 'ix_courriels_patient_id',
                  'ix_courriels_doctor_id'):
        op.drop_index(index, table_name='courriels')
    op.drop_table('courriels')
    op.drop_index('ix_adresses_messagerie_doctor_id', table_name='adresses_messagerie')
    op.drop_table('adresses_messagerie')
