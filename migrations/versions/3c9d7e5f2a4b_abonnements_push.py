"""appareils du médecin abonnés aux notifications (étape 18.7g)

Revision ID: 3c9d7e5f2a4b
Revises: 2b8c6d4e1f3a
Create Date: 2026-10-28 16:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3c9d7e5f2a4b'
down_revision: Union[str, Sequence[str], None] = '2b8c6d4e1f3a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Aucune donnée de santé : l'adresse du service de notification (chiffrée), son empreinte (un appareil = une
    # ligne) et les clés de chiffrement de l'appareil (le secret `auth` chiffré).
    op.create_table(
        'abonnements_push',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('endpoint', sa.Text(), nullable=False),  # chiffré (Fernet)
        sa.Column('empreinte', sa.String(length=64), nullable=False),
        sa.Column('p256dh', sa.String(length=100), nullable=False),
        sa.Column('auth', sa.Text(), nullable=False),  # chiffré (Fernet)
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('empreinte'),
    )
    op.create_index(op.f('ix_abonnements_push_doctor_id'), 'abonnements_push', ['doctor_id'], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    # Les appareils abonnés sont oubliés : le médecin réactivera les notifications dans les Réglages.
    op.drop_index(op.f('ix_abonnements_push_doctor_id'), table_name='abonnements_push')
    op.drop_table('abonnements_push')
