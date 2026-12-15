"""account currency (KES default; existing accounts were dollars)

Revision ID: a3c1e5f0b9d2
Revises: 756f78931867
Create Date: 2026-12-15 10:45:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a3c1e5f0b9d2'
down_revision: Union[str, Sequence[str], None] = '756f78931867'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # a pre-Alembic database adopted at startup may have made a fresh accounts table that already has it
    if 'currency' in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('accounts')}:
        return
    # accounts that already exist came from Plaid sandbox or the demo seed: US dollars
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.add_column(sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False))
    # from now on a new account is in Kenyan shillings unless it says otherwise
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.alter_column('currency', existing_type=sa.String(length=3), server_default='KES', existing_nullable=False)


def downgrade() -> None:
    with op.batch_alter_table('accounts', schema=None) as batch_op:
        batch_op.drop_column('currency')
