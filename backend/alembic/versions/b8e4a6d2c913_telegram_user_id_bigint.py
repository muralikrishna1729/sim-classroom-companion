"""Use BIGINT for Telegram user IDs.

Revision ID: b8e4a6d2c913
Revises: 0cbd6a87d58f
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b8e4a6d2c913"
down_revision: Union[str, None] = "0cbd6a87d58f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table(
        "telegram_identities", recreate=recreate
    ) as batch_op:
        batch_op.alter_column(
            "telegram_user_id",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=False,
        )


def downgrade() -> None:
    out_of_range = op.get_bind().execute(
        sa.text(
            "SELECT telegram_user_id FROM telegram_identities "
            "WHERE telegram_user_id < :minimum OR telegram_user_id > :maximum "
            "LIMIT 1"
        ),
        {"minimum": -2147483648, "maximum": 2147483647},
    ).first()
    if out_of_range is not None:
        raise RuntimeError(
            "Cannot downgrade telegram_user_id to INTEGER: "
            "existing values exceed the 32-bit signed integer range."
        )

    recreate = "always" if op.get_bind().dialect.name == "sqlite" else "auto"
    with op.batch_alter_table(
        "telegram_identities", recreate=recreate
    ) as batch_op:
        batch_op.alter_column(
            "telegram_user_id",
            existing_type=sa.BigInteger(),
            type_=sa.Integer(),
            existing_nullable=False,
        )
