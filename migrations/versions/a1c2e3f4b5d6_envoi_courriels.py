"""sending e-mails from the doctor's mailbox: kind, reference at the provider, fingerprint of the recipient (16.5e1)

Revision ID: a1c2e3f4b5d6
Revises: e6f7a8b9c0d1
Create Date: 2026-10-26 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1c2e3f4b5d6'
down_revision: Union[str, Sequence[str], None] = 'e6f7a8b9c0d1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('courriels') as lot:
        lot.add_column(sa.Column('genre', sa.String(length=20), nullable=True))
        lot.add_column(sa.Column('reference', sa.String(length=200), nullable=True))
        lot.add_column(sa.Column('destinataire_empreinte', sa.String(length=64), nullable=True))
        lot.create_index('ix_courriels_destinataire_empreinte', ['destinataire_empreinte'])
    # Replies from 16.5d (simulated, without a fingerprint): nothing goes out from them any more, they do not count in the
    # limits.
    op.execute("UPDATE courriels SET genre = 'reponse' WHERE sens = 'envoye'")


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('courriels') as lot:
        lot.drop_index('ix_courriels_destinataire_empreinte')
        lot.drop_column('destinataire_empreinte')
        lot.drop_column('reference')
        lot.drop_column('genre')
