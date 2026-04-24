"""add category_source to transactions

Revision ID: a1b2c3d4e5f6
Revises: 89e37b7ed9f5
Create Date: 2026-04-23 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '89e37b7ed9f5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE TYPE category_source AS ENUM ('rule', 'history', 'ai', 'ai_web', 'manual')")
    op.add_column('transactions', sa.Column(
        'category_source',
        postgresql.ENUM('rule', 'history', 'ai', 'ai_web', 'manual',
                        name='category_source', create_type=False),
        nullable=True,
    ))


def downgrade() -> None:
    op.drop_column('transactions', 'category_source')
    op.execute("DROP TYPE category_source")
