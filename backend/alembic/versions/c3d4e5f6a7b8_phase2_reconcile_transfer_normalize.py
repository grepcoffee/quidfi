"""phase2 reconcile transfer normalize

Revision ID: c3d4e5f6a7b8
Revises: b2c3d4e5f6a7
Create Date: 2026-04-23 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2c3d4e5f6a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Account reconciliation tracking
    op.add_column('accounts', sa.Column(
        'last_reconciled_at', sa.DateTime(timezone=True), nullable=True
    ))
    op.add_column('accounts', sa.Column(
        'last_reconciled_balance', sa.Numeric(19, 4), nullable=True
    ))


def downgrade() -> None:
    op.drop_column('accounts', 'last_reconciled_balance')
    op.drop_column('accounts', 'last_reconciled_at')
