"""booking on the public page: requests held by a code, appointments "booked online" (16.7c)

Revision ID: d4f5a6b7c8e9
Revises: c3e4a5b6d7f8
Create Date: 2026-10-27 02:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd4f5a6b7c8e9'
down_revision: Union[str, Sequence[str], None] = 'c3e4a5b6d7f8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('rendez_vous') as lot:
        lot.add_column(sa.Column('source', sa.String(length=10), nullable=True))
        lot.add_column(sa.Column('contact_telephone', sa.Text(), nullable=True))  # encrypted (Fernet)
        lot.add_column(sa.Column('contact_email', sa.Text(), nullable=True))  # encrypted (Fernet)
        lot.add_column(sa.Column('annulation_empreinte', sa.String(length=64), nullable=True))
        lot.create_unique_constraint('uq_rendez_vous_annulation_empreinte', ['annulation_empreinte'])
    op.create_table(
        'demandes_rdv',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('jeton_empreinte', sa.String(length=64), nullable=False),
        sa.Column('code_empreinte', sa.String(length=64), nullable=False),
        sa.Column('debut', sa.DateTime(timezone=True), nullable=False),
        sa.Column('duree_minutes', sa.Integer(), nullable=False),
        sa.Column('prenom', sa.Text(), nullable=False),  # encrypted
        sa.Column('nom', sa.Text(), nullable=False),  # encrypted
        sa.Column('telephone', sa.Text(), nullable=False),  # encrypted
        sa.Column('telephone_empreinte', sa.String(length=64), nullable=False),
        sa.Column('email', sa.Text(), nullable=True),  # encrypted
        sa.Column('canal', sa.String(length=6), nullable=False),
        sa.Column('langue', sa.String(length=5), nullable=False),
        sa.Column('essais', sa.Integer(), server_default='0', nullable=False),
        sa.Column('expire_le', sa.DateTime(timezone=True), nullable=False),
        sa.Column('confirmee_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('rdv_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.ForeignKeyConstraint(['rdv_id'], ['rendez_vous.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('jeton_empreinte'),
    )
    op.create_index('ix_demandes_rdv_doctor_id', 'demandes_rdv', ['doctor_id'])
    op.create_index('ix_demandes_rdv_telephone_empreinte', 'demandes_rdv', ['telephone_empreinte'])
    op.create_index('ix_demandes_rdv_created_at', 'demandes_rdv', ['created_at'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_demandes_rdv_created_at', table_name='demandes_rdv')
    op.drop_index('ix_demandes_rdv_telephone_empreinte', table_name='demandes_rdv')
    op.drop_index('ix_demandes_rdv_doctor_id', table_name='demandes_rdv')
    op.drop_table('demandes_rdv')
    with op.batch_alter_table('rendez_vous') as lot:
        lot.drop_constraint('uq_rendez_vous_annulation_empreinte', type_='unique')
        lot.drop_column('annulation_empreinte')
        lot.drop_column('contact_email')
        lot.drop_column('contact_telephone')
        lot.drop_column('source')
