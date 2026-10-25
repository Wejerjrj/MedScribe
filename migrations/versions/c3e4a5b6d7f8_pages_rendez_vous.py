"""page publique de prise de rendez-vous du médecin : réglages (16.7a)

Revision ID: c3e4a5b6d7f8
Revises: b2d3f4a5c6e7
Create Date: 2026-10-27 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e4a5b6d7f8'
down_revision: Union[str, Sequence[str], None] = 'b2d3f4a5c6e7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'pages_rendez_vous',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('doctor_id', sa.Integer(), nullable=False),
        sa.Column('active', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('lien', sa.String(length=32), nullable=False),
        sa.Column('horaires', sa.JSON(), nullable=False),
        sa.Column('duree_minutes', sa.Integer(), server_default='20', nullable=False),
        sa.Column('horizon_jours', sa.Integer(), server_default='21', nullable=False),
        sa.Column('delai_heures', sa.Integer(), server_default='2', nullable=False),
        sa.Column('message', sa.String(length=300), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['doctor_id'], ['doctors.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('doctor_id'),
        sa.UniqueConstraint('lien'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('pages_rendez_vous')
