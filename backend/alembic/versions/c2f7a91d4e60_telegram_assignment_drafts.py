"""Persist Telegram assignment drafts and processed update IDs.

Revision ID: c2f7a91d4e60
Revises: b8e4a6d2c913
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c2f7a91d4e60"
down_revision: Union[str, None] = "b8e4a6d2c913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "telegram_assignment_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("teacher_id", sa.Uuid(), nullable=False),
        sa.Column("classroom_id", sa.Uuid(), nullable=False),
        sa.Column("telegram_chat_id", sa.BigInteger(), nullable=False),
        sa.Column("intent_data", sa.JSON(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False,
            server_default="pending",
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.ForeignKeyConstraint(["teacher_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["classroom_id"], ["classrooms.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_telegram_assignment_drafts_one_pending_per_chat",
        "telegram_assignment_drafts",
        ["teacher_id", "telegram_chat_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
        sqlite_where=sa.text("status = 'pending'"),
    )
    op.create_index(
        "ix_telegram_assignment_drafts_expires_at",
        "telegram_assignment_drafts",
        ["expires_at"],
    )
    op.create_table(
        "telegram_processed_updates",
        sa.Column("update_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "processed_at", sa.DateTime(timezone=True),
            server_default=sa.func.now(), nullable=False,
        ),
        sa.PrimaryKeyConstraint("update_id"),
    )


def downgrade() -> None:
    op.drop_table("telegram_processed_updates")
    op.drop_index(
        "ix_telegram_assignment_drafts_expires_at",
        table_name="telegram_assignment_drafts",
    )
    op.drop_index(
        "uq_telegram_assignment_drafts_one_pending_per_chat",
        table_name="telegram_assignment_drafts",
    )
    op.drop_table("telegram_assignment_drafts")
