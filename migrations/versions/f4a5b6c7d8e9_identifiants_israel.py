"""Israël : carte d'identité et caisse maladie du patient, licence du médecin (étape 12.9)

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
Create Date: 2026-10-18 00:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f4a5b6c7d8e9'
down_revision: Union[str, Sequence[str], None] = 'e3f4a5b6c7d8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # ת״ז et caisse maladie chiffrées comme le NIR (EncryptedText : texte en base) ; licence publique comme le RPPS.
    op.add_column('patients', sa.Column('numero_identite', sa.Text(), nullable=True))
    op.add_column('patients', sa.Column('caisse_maladie', sa.Text(), nullable=True))
    op.add_column('doctors', sa.Column('numero_licence', sa.String(length=10), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('doctors') as batch:
        batch.drop_column('numero_licence')
    with op.batch_alter_table('patients') as batch:
        batch.drop_column('caisse_maladie')
        batch.drop_column('numero_identite')
