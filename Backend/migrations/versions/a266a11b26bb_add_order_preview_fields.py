"""add order preview fields

Revision ID: a266a11b26bb
Revises: b7103ae92096
Create Date: 2026-12-27 14:31:08.221209

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a266a11b26bb'
down_revision: Union[str, Sequence[str], None] = 'b7103ae92096'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('order_confirmations') as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('expires_at', sa.DateTime(), nullable=False, server_default=sa.text('CURRENT_TIMESTAMP')))
        batch_op.add_column(sa.Column('used', sa.Boolean(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('total_amount', sa.Numeric(precision=10, scale=2), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('address', sa.String(length=500), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('cart_hash', sa.String(length=128), nullable=False, server_default=''))
        batch_op.add_column(sa.Column('high_value_confirmed', sa.Boolean(), nullable=False, server_default='0'))
        batch_op.alter_column('order_id', existing_type=sa.INTEGER(), nullable=True)
        batch_op.create_index(op.f('ix_order_confirmations_user_id'), ['user_id'], unique=False)
    with op.batch_alter_table('order_items') as batch_op:
        batch_op.add_column(sa.Column('dish_name', sa.String(length=200), nullable=False, server_default=''))
    with op.batch_alter_table('orders') as batch_op:
        batch_op.add_column(sa.Column('address', sa.String(length=500), nullable=False, server_default=''))


def downgrade() -> None:
    with op.batch_alter_table('orders') as batch_op:
        batch_op.drop_column('address')
    with op.batch_alter_table('order_items') as batch_op:
        batch_op.drop_column('dish_name')
    with op.batch_alter_table('order_confirmations') as batch_op:
        batch_op.drop_column('high_value_confirmed')
        batch_op.drop_column('cart_hash')
        batch_op.drop_column('address')
        batch_op.drop_column('total_amount')
        batch_op.drop_column('used')
        batch_op.drop_column('expires_at')
        batch_op.drop_column('user_id')
        batch_op.alter_column('order_id', existing_type=sa.INTEGER(), nullable=False)