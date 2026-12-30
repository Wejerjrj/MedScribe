"""the patient's e-mail address, its fingerprint and the consent to e-mails (step 16.5b)

Revision ID: c4d5e6f7a8b9
Revises: b3c4d5e6f7a8
Create Date: 2026-10-25 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d5e6f7a8b9'
down_revision: Union[str, Sequence[str], None] = 'b3c4d5e6f7a8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # No patient has an address yet: nothing to fill in, the fingerprint is computed at the first write.
    op.add_column('patients', sa.Column('email', sa.Text(), nullable=True))  # encrypted (Fernet)
    op.add_column('patients', sa.Column('email_empreinte', sa.String(length=64), nullable=True))
    op.add_column('patients', sa.Column('email_accepte', sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column('patients', sa.Column('email_accepte_le', sa.DateTime(timezone=True), nullable=True))
    op.create_index('ix_patients_email_empreinte', 'patients', ['email_empreinte'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index('ix_patients_email_empreinte', table_name='patients')
    with op.batch_alter_table('patients') as batch:
        batch.drop_column('email_accepte_le')
        batch.drop_column('email_accepte')
        batch.drop_column('email_empreinte')
        batch.drop_column('email')
