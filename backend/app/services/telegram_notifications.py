"""Best-effort private Telegram delivery for classroom events."""

import logging
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import AssignmentRecipient, TelegramIdentity
from app.integrations.telegram import TelegramAPIError, TelegramBotClient

logger = logging.getLogger(__name__)


async def notify_assignment_recipients_via_telegram(
    session: AsyncSession,
    *,
    assignment_id: UUID,
    assignment_title: str,
    due_at: datetime | None,
) -> None:
    """Send an assignment notice only to recipients with a linked private account.

    Assignment creation is already committed before this function is called.
    Telegram failures are logged and never roll back or fail assignment creation.
    """
    settings = get_settings()
    if not settings.telegram_bot_token:
        return

    try:
        result = await session.execute(
            select(TelegramIdentity.telegram_user_id)
            .join(
                AssignmentRecipient,
                AssignmentRecipient.student_id == TelegramIdentity.user_id,
            )
            .where(AssignmentRecipient.assignment_id == assignment_id)
            .order_by(AssignmentRecipient.student_id)
        )
        telegram_user_ids = list(result.scalars().all())
    except Exception:
        logger.exception(
            "Could not load Telegram recipients for assignment_id=%s",
            assignment_id,
        )
        return

    due_line = (
        f"\nDue: {due_at.isoformat()}"
        if due_at is not None
        else ""
    )
    message = (
        "📚 New assignment in SIM Classroom Companion\n\n"
        f"{assignment_title}{due_line}\n\n"
        "Sign in to SIM Classroom Companion to view the instructions "
        "and submit your work."
    )
    client = TelegramBotClient(settings.telegram_bot_token)

    for telegram_user_id in telegram_user_ids:
        try:
            await client.send_message(
                chat_id=telegram_user_id,
                text=message,
            )
        except TelegramAPIError:
            logger.exception(
                "Telegram assignment notification failed for assignment_id=%s",
                assignment_id,
            )
