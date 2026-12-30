"""Live listening of the consultation: audio received in chunks, not transcribed yet (step 13.1b)

Revision ID: b6c7d8e9f0a1
Revises: a5b6c7d8e9f0
Create Date: 2026-10-18 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b6c7d8e9f0a1'
down_revision: Union[str, Sequence[str], None] = 'a5b6c7d8e9f0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'flux_audio',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('consultation_id', sa.Integer(), nullable=False),
        sa.Column('segment', sa.Integer(), nullable=False),
        sa.Column('suivant', sa.Integer(), nullable=False),
        sa.Column('en_tete', sa.LargeBinary(), nullable=True),  # encrypted (Fernet)
        sa.Column('octets', sa.LargeBinary(), nullable=True),  # encrypted (Fernet)
        sa.Column('audio', sa.LargeBinary(), nullable=True),  # encrypted (Fernet)
        sa.Column('octets_recus', sa.Integer(), nullable=False),
        sa.Column('termine', sa.Boolean(), nullable=False),
        sa.Column('alertes', sa.Text(), nullable=True),  # encrypted (Fernet)
        sa.Column('mis_a_jour', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['consultation_id'], ['consultations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('consultation_id'),
    )
    op.create_table(
        'paquets_audio',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('flux_id', sa.Integer(), nullable=False),
        sa.Column('segment', sa.Integer(), nullable=False),
        sa.Column('numero', sa.Integer(), nullable=False),
        sa.Column('contenu', sa.LargeBinary(), nullable=False),  # encrypted (Fernet)
        sa.ForeignKeyConstraint(['flux_id'], ['flux_audio.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('flux_id', 'segment', 'numero'),
    )
    op.create_index('ix_paquets_audio_flux_id', 'paquets_audio', ['flux_id'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_paquets_audio_flux_id', table_name='paquets_audio')
    op.drop_table('paquets_audio')
    op.drop_table('flux_audio')
