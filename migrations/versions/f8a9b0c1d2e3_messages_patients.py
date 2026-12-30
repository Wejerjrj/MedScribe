"""messages to patients (text messages): dated consent, language of the messages, history

Revision ID: f8a9b0c1d2e3
Revises: e7f8a9b0c1d2
Create Date: 2026-10-15 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f8a9b0c1d2e3'
down_revision: Union[str, Sequence[str], None] = 'e7f8a9b0c1d2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('patients', sa.Column('sms_accepte', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('patients', sa.Column('sms_accepte_le', sa.DateTime(timezone=True), nullable=True))
    op.add_column('patients', sa.Column('langue_messages', sa.String(length=5), nullable=True))
    op.create_table(
        'messages',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('patient_id', sa.Integer(), nullable=False),
        sa.Column('type', sa.String(length=20), nullable=False),
        sa.Column('destinataire', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('texte', sa.Text(), nullable=False),  # encrypted (Fernet)
        sa.Column('segments', sa.Integer(), nullable=False),
        sa.Column('statut', sa.String(length=10), nullable=False),
        sa.Column('reference', sa.String(length=100), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['patient_id'], ['patients.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_messages_doctor_id', 'messages', ['doctor_id'])
    op.create_index('ix_messages_patient_id', 'messages', ['patient_id'])
    op.create_index('ix_messages_created_at', 'messages', ['created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_messages_created_at', table_name='messages')
    op.drop_index('ix_messages_patient_id', table_name='messages')
    op.drop_index('ix_messages_doctor_id', table_name='messages')
    op.drop_table('messages')
    with op.batch_alter_table('patients') as batch:
        batch.drop_column('langue_messages')
        batch.drop_column('sms_accepte_le')
        batch.drop_column('sms_accepte')
