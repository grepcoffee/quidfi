"""add dismissed_subscriptions table

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-04-23

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = 'e5f6a7b8c9d0'
down_revision = 'd4e5f6a7b8c9'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'dismissed_subscriptions',
        sa.Column('id', sa.Uuid(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('household_id', sa.Uuid(as_uuid=True), sa.ForeignKey('households.id', ondelete='CASCADE'), nullable=False),
        sa.Column('payee', sa.String(255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.UniqueConstraint('household_id', 'payee', name='uq_dismissed_subscriptions_hh_payee'),
    )
    op.create_index('ix_dismissed_subscriptions_household_id', 'dismissed_subscriptions', ['household_id'])


def downgrade() -> None:
    op.drop_index('ix_dismissed_subscriptions_household_id', table_name='dismissed_subscriptions')
    op.drop_table('dismissed_subscriptions')
