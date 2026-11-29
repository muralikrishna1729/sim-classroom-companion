"""Best-effort private Telegram delivery for classroom events."""

import logging
from datetime import datetime
from html import escape
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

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
    timezone_name: str,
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

    try:
        school_timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        logger.warning(
            "Invalid assignment timezone %r for assignment_id=%s; falling back to UTC",
            timezone_name,
            assignment_id,
        )
        school_timezone = ZoneInfo("UTC")

    due_line = ""
    if due_at is not None:
        localized_due = due_at.astimezone(school_timezone)
        due_line = (
            "\n\n🗓 <b>Due date</b>\n"
            f"{localized_due.strftime('%d %B %Y, %I:%M %p')} "
            f"({escape(timezone_name)})"
        )

    safe_title = escape(assignment_title)
    message = (
        "📚 <b>New assignment</b>\n"
        "<i>SIM Classroom Companion</i>\n\n"
        f"✏️ <b>{safe_title}</b>"
        f"{due_line}\n\n"
        "Your teacher has shared a new learning task with you.\n\n"
        "👉 <b>What to do next</b>\n"
        "1. Open your classroom workspace.\n"
        "2. Read the assignment instructions carefully.\n"
        "3. Complete the work and submit it before the due time.\n\n"
        "💡 <i>Need help?</i> Open the assignment and use the "
        "help/blocked option if you get stuck.\n\n"
        "Keep learning, one step at a time! 🌟\n"
        '<a href="https://sim-classroom-companion.pages.dev">'
        "Open Classroom Companion</a>"
    )
    client = TelegramBotClient(settings.telegram_bot_token)

    for telegram_user_id in telegram_user_ids:
        try:
            await client.send_message(
                chat_id=telegram_user_id,
                text=message,
                parse_mode="HTML",
            )
        except TelegramAPIError:
            logger.exception(
                "Telegram assignment notification failed for assignment_id=%s",
                assignment_id,
            )
