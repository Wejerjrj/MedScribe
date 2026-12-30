"""Mailbox screen: the doctor's reply, attachment filed in the received documents (step 16.5d)

Revision ID: e6f7a8b9c0d1
Revises: d5e6f7a8b9c0
Create Date: 2026-10-25 23:59:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e6f7a8b9c0d1'
down_revision: Union[str, Sequence[str], None] = 'd5e6f7a8b9c0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('courriels') as lot:
        lot.add_column(sa.Column('destinataire', sa.Text(), nullable=True))  # encrypted (Fernet)
        lot.add_column(sa.Column('envoi', sa.String(length=10), nullable=True))
        lot.add_column(sa.Column('reponse_a_id', sa.Integer(), nullable=True))
        lot.create_foreign_key('fk_courriels_reponse_a', 'courriels', ['reponse_a_id'], ['id'], ondelete='SET NULL')
        lot.create_index('ix_courriels_reponse_a_id', ['reponse_a_id'])
    with op.batch_alter_table('pieces_jointes_courriel') as lot:
        lot.add_column(sa.Column('fichier_id', sa.Integer(), nullable=True))
        lot.create_foreign_key('fk_pieces_courriel_fichier', 'fichiers', ['fichier_id'], ['id'], ondelete='SET NULL')


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('pieces_jointes_courriel') as lot:
        lot.drop_constraint('fk_pieces_courriel_fichier', type_='foreignkey')
        lot.drop_column('fichier_id')
    with op.batch_alter_table('courriels') as lot:
        lot.drop_index('ix_courriels_reponse_a_id')
        lot.drop_constraint('fk_courriels_reponse_a', type_='foreignkey')
        lot.drop_column('reponse_a_id')
        lot.drop_column('envoi')
        lot.drop_column('destinataire')
