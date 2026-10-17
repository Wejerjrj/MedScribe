"""pays du cabinet (Israël ou France) et code postal israélien à 7 chiffres (étape 12.8)

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-10-17 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3f4a5b6c7d8'
down_revision: Union[str, Sequence[str], None] = 'd2e3f4a5b6c7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Les comptes existants sont des cabinets français (le fuseau Europe/Paris qu'ils ont déjà).
    with op.batch_alter_table('doctors') as batch:
        batch.add_column(sa.Column('pays', sa.String(length=2), server_default='FR', nullable=False))
        batch.alter_column('code_postal', existing_type=sa.String(length=5), type_=sa.String(length=7),
                           existing_nullable=True)


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('doctors') as batch:
        batch.alter_column('code_postal', existing_type=sa.String(length=7), type_=sa.String(length=5),
                           existing_nullable=True)
        batch.drop_column('pays')
