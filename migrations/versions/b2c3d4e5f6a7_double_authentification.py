"""double_authentification

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f6
Create Date: 2026-10-13 15:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
# Types de colonnes chiffrées (EncryptedText / EncryptedJSON) : l'autogénération les écrit « app.crypto.XXX() ».
import app.crypto  # noqa: F401


# revision identifiers, used by Alembic.
revision: str = 'b2c3d4e5f6a7'
down_revision: Union[str, Sequence[str], None] = 'a1b2c3d4e5f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('doctors', sa.Column('totp_enabled', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('doctors', sa.Column('totp_secret', app.crypto.EncryptedText(), nullable=True))
    op.add_column('doctors', sa.Column('totp_last_step', sa.Integer(), nullable=True))
    op.add_column('doctors', sa.Column('totp_recovery_codes', app.crypto.EncryptedJSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('doctors', 'totp_recovery_codes')
    op.drop_column('doctors', 'totp_last_step')
    op.drop_column('doctors', 'totp_secret')
    op.drop_column('doctors', 'totp_enabled')
