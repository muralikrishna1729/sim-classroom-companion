
"""secure Telegram link token lifecycle

Revision ID: 0cbd6a87d58f
Revises: 4c8e2d7a1f90
Create Date: 2026-11-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0cbd6a87d58f"
down_revision: Union[str, None] = "4c8e2d7a1f90"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add the columns as nullable first so existing rows remain valid.
    op.add_column(
        "telegram_link_tokens",
        sa.Column("encrypted_token", sa.String(length=512), nullable=True),
    )
    op.add_column(
        "telegram_link_tokens",
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Old tokens cannot be recovered from their hashes.
    # Revoke outstanding tokens and preserve historical records.
    op.execute(
        sa.text(
            """
            UPDATE telegram_link_tokens
            SET revoked_at = CURRENT_TIMESTAMP
            WHERE consumed_at IS NULL
              AND revoked_at IS NULL
            """
        )
    )

    # Historical rows have no recoverable encrypted token.
    op.execute(
        sa.text(
            """
            UPDATE telegram_link_tokens
            SET encrypted_token = ''
            WHERE encrypted_token IS NULL
            """
        )
    )

    # All rows now have a value.
    op.alter_column(
        "telegram_link_tokens",
        "encrypted_token",
        existing_type=sa.String(length=512),
        nullable=False,
    )

    # Enforce at most one unconsumed, unrevoked token per user.
    op.create_index(
        "uq_telegram_link_tokens_one_open_per_user",
        "telegram_link_tokens",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text(
            "consumed_at IS NULL AND revoked_at IS NULL"
        ),
        sqlite_where=sa.text(
            "consumed_at IS NULL AND revoked_at IS NULL"
        ),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_telegram_link_tokens_one_open_per_user",
        table_name="telegram_link_tokens",
    )
    op.drop_column("telegram_link_tokens", "revoked_at")
    op.drop_column("telegram_link_tokens", "encrypted_token")
