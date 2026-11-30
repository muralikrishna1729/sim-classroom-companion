"""Telegram webhook ingress, account linking, and teacher assignment workflow."""

import logging
import secrets
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import TelegramProcessedUpdate, User
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.integrations.telegram import TelegramBotClient, TelegramAPIError
from app.services.telegram_link import (
    create_or_reuse_link, redeem_telegram_link_token,
    TelegramAlreadyLinkedError, TelegramLinkConfigurationError,
    TelegramLinkError, TelegramInvalidLinkTokenError,
    TelegramIdentityConflictError,
)
from app.services.assignment_intent import (
    extract_assignment_intent, AssignmentIntentError,
)
from app.services.deadline_resolution import (
    resolve_deadline, DeadlineResolutionError,
)
from app.services.telegram_assignments import (
    TelegramAssignmentError, get_teacher_context, match_authorized_classroom,
    save_assignment_draft, confirm_assignment_draft, cancel_assignment_draft,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/telegram", tags=["Telegram"])


class TelegramChat(BaseModel):
    id: int
    type: str | None = None


class TelegramUser(BaseModel):
    id: int
    username: str | None = None
    first_name: str | None = None


class TelegramMessage(BaseModel):
    message_id: int
    chat: TelegramChat
    from_user: TelegramUser | None = Field(default=None, alias="from")
    text: str | None = None
    model_config = ConfigDict(populate_by_name=True)


class TelegramCallbackQuery(BaseModel):
    id: str
    from_user: TelegramUser = Field(alias="from")
    message: TelegramMessage | None = None
    data: str | None = None
    model_config = ConfigDict(populate_by_name=True)


class TelegramUpdate(BaseModel):
    update_id: int
    message: TelegramMessage | None = None
    callback_query: TelegramCallbackQuery | None = None


@router.post("/link-token")
async def create_telegram_link_token(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    try:
        telegram_link, expires_at = await create_or_reuse_link(db=db, user=current_user)
    except TelegramAlreadyLinkedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except TelegramLinkConfigurationError as exc:
        logger.exception("Telegram link-token configuration error")
        raise HTTPException(status_code=503, detail="Telegram account linking is temporarily unavailable.") from exc
    except TelegramLinkError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "telegram_link": telegram_link,
        "expires_at": expires_at.isoformat(),
        "message": "Open the Telegram link and press Start to link your account.",
    }


async def _claim_update(db: AsyncSession, update_id: int) -> bool:
    """Insert the update ID once; a unique-key collision means Telegram retried it."""
    db.add(TelegramProcessedUpdate(update_id=update_id))
    try:
        await db.flush()
        return True
    except IntegrityError:
        await db.rollback()
        return False


async def _send(
    client: TelegramBotClient, chat_id: int, text: str,
    reply_markup: dict | None = None,
) -> None:
    if reply_markup is None:
        await client.send_message(chat_id=chat_id, text=text)
    else:
        await client.send_message(
            chat_id=chat_id, text=text, reply_markup=reply_markup
        )


@router.post("/webhook")
async def receive_telegram_update(
    update: TelegramUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    settings = get_settings()
    expected_secret = settings.telegram_webhook_secret
    if not settings.telegram_bot_token or not expected_secret:
        raise HTTPException(status_code=503, detail="Telegram webhook is not configured.")
    if not x_telegram_bot_api_secret_token or not secrets.compare_digest(
        x_telegram_bot_api_secret_token, expected_secret
    ):
        raise HTTPException(status_code=401, detail="Invalid webhook secret.")

    if not await _claim_update(db, update.update_id):
        return {"ok": True}
    client = TelegramBotClient(settings.telegram_bot_token)

    try:
        if update.callback_query is not None:
            callback = update.callback_query
            message = callback.message
            if message is None or message.chat.type != "private":
                await client.answer_callback_query(
                    callback_query_id=callback.id,
                    text="Please use the private bot chat.",
                )
                await db.commit()
                return {"ok": True}
            parts = (callback.data or "").split(":")
            if len(parts) != 3 or parts[0] != "assign":
                await client.answer_callback_query(callback_query_id=callback.id, text="Invalid action.")
                await db.commit()
                return {"ok": True}
            action, raw_id = parts[1], parts[2]
            try:
                draft_id = UUID(raw_id)
                if action == "confirm":
                    assignment = await confirm_assignment_draft(
                        db, draft_id=draft_id,
                        telegram_user_id=callback.from_user.id,
                        telegram_chat_id=message.chat.id,
                    )
                    answer = f"Assignment created: {assignment.title}"
                elif action == "cancel":
                    teacher, _ = await get_teacher_context(
                        db, telegram_user_id=callback.from_user.id
                    )
                    cancelled = await cancel_assignment_draft(
                        db, draft_id=draft_id, teacher_id=teacher.id,
                        telegram_chat_id=message.chat.id,
                    )
                    answer = "Assignment preview cancelled." if cancelled else "This preview is no longer active."
                else:
                    answer = "Unknown action."
            except (ValueError, TelegramAssignmentError) as exc:
                await db.rollback()
                answer = str(exc)
            await client.answer_callback_query(callback_query_id=callback.id, text=answer[:180])
            await _send(client, message.chat.id, answer)
            if db.in_transaction():
                await db.commit()
            return {"ok": True}

        message = update.message
        if message is None:
            await db.commit()
            return {"ok": True}
        text = (message.text or "").strip()
        parts = text.split(maxsplit=1) if text else []
        command = parts[0].split("@", 1)[0].lower() if parts else ""
        payload = parts[1].strip() if len(parts) > 1 else None

        if message.chat.type != "private":
            if command == "/start" and payload:
                reply = (
                    "For security, account linking is available only in a private "
                    "chat with this bot. Open the bot directly and use your personal "
                    "SIM account link."
                )
                await _send(client, message.chat.id, reply)
            await db.commit()
            return {"ok": True}

        if not text:
            reply = "Please send a text message or use /help."
        else:
            reply = ""

            if command == "/start" and payload:
                if message.from_user is None:
                    reply = "I couldn't identify your Telegram account. Please try again."
                else:
                    try:
                        await redeem_telegram_link_token(
                            db, raw_token=payload,
                            telegram_user_id=message.from_user.id,
                            telegram_username=message.from_user.username,
                        )
                        reply = "Your Telegram account is linked to SIM Classroom Companion!"
                    except TelegramInvalidLinkTokenError:
                        reply = "This link is invalid, expired, or already used. Generate a new link from the SIM website."
                    except TelegramIdentityConflictError:
                        reply = "This Telegram account or SIM account is already linked. Contact your coordinator if you need help."
                    except TelegramLinkError:
                        logger.exception("Telegram linking failed for update_id=%s", update.update_id)
                        reply = "We couldn't complete account linking right now. Please try again later."
            elif command == "/start":
                reply = (
                    "Welcome to SIM Classroom Companion!\nSign in to the SIM website, "
                    "generate your personal Telegram link, and open it here."
                )
            elif command == "/help":
                reply = (
                    "SIM Classroom Companion\n"
                    "/start - Link your SIM account\n"
                    "/classes - List classrooms where you are an active teacher\n"
                    "/cancel - Cancel the current assignment preview\n"
                    "Send an assignment in natural language to create a preview."
                )
            elif command == "/classes":
                if message.from_user is None:
                    reply = "I couldn't identify your Telegram account."
                else:
                    try:
                        _, classrooms = await get_teacher_context(db, telegram_user_id=message.from_user.id)
                        reply = "Your authorized classrooms:\n" + "\n".join(
                            f"• {classroom.name}" for classroom, _ in classrooms
                        )
                    except TelegramAssignmentError as exc:
                        reply = str(exc)
            elif command == "/cancel":
                if message.from_user is None:
                    reply = "I couldn't identify your Telegram account."
                else:
                    try:
                        teacher, _ = await get_teacher_context(db, telegram_user_id=message.from_user.id)
                        from app.db.models import TelegramAssignmentDraft
                        pending = await db.scalar(
                            select(TelegramAssignmentDraft)
                            .where(
                                TelegramAssignmentDraft.teacher_id == teacher.id,
                                TelegramAssignmentDraft.telegram_chat_id == message.chat.id,
                                TelegramAssignmentDraft.status == "pending",
                            )
                            .with_for_update()
                        )
                        if pending:
                            pending.status = "cancelled"
                            reply = "Your assignment preview was cancelled."
                        else:
                            reply = "There is no active assignment preview to cancel."
                    except TelegramAssignmentError as exc:
                        reply = str(exc)
            else:
                if message.from_user is None:
                    reply = "I couldn't identify your Telegram account."
                else:
                    try:
                        teacher, classrooms = await get_teacher_context(
                            db, telegram_user_id=message.from_user.id
                        )
                        parse_timezone = classrooms[0][1]
                        intent = await extract_assignment_intent(
                            text, timezone_name=parse_timezone
                        )
                        if intent.needs_clarification:
                            reply = intent.clarification_question or "Please clarify the assignment."
                        elif intent.target_type != "class":
                            reply = "This Telegram flow currently supports class-wide assignments. Please resend it for the whole class."
                        else:
                            classroom, school_timezone = match_authorized_classroom(
                                classrooms, intent.classroom_reference or ""
                            )
                            due_at = None
                            if intent.due_date_phrase:
                                due_at = await resolve_deadline(
                                    intent.due_date_phrase,
                                    timezone_name=school_timezone,
                                )
                            draft = await save_assignment_draft(
                                db, teacher_id=teacher.id,
                                classroom_id=classroom.id,
                                telegram_chat_id=message.chat.id,
                                intent=intent, due_at=due_at,
                                timezone_name=school_timezone,
                            )
                            await db.commit()
                            due_label = (
                                due_at.astimezone(__import__("zoneinfo").ZoneInfo(school_timezone)).strftime("%d %b %Y, %I:%M %p")
                                if due_at else "Not specified"
                            )
                            reply = (
                                "📋 Assignment preview\n"
                                f"Class: {classroom.name}\n"
                                f"Title: {intent.title}\n"
                                f"Instructions: {intent.instructions}\n"
                                f"Due: {due_label} ({school_timezone})\n\n"
                                "Confirm to assign this to the whole class. This preview expires in 10 minutes."
                            )
                            markup = {"inline_keyboard": [[
                                {"text": "Confirm", "callback_data": f"assign:confirm:{draft.id}"},
                                {"text": "Cancel", "callback_data": f"assign:cancel:{draft.id}"},
                            ]]}
                            await _send(client, message.chat.id, reply, markup)
                            return {"ok": True}
                    except (TelegramAssignmentError, AssignmentIntentError, DeadlineResolutionError) as exc:
                        reply = str(exc)
                    except Exception:
                        logger.exception("Telegram assignment flow failed for update_id=%s", update.update_id)
                        reply = "I couldn't prepare that assignment right now. Please try again."
        await _send(client, message.chat.id, reply)
        if db.in_transaction():
            await db.commit()
    except TelegramAPIError:
        logger.exception("Telegram API reply failed for update_id=%s", update.update_id)
        if db.in_transaction():
            await db.commit()
    except Exception:
        await db.rollback()
        logger.exception("Telegram update processing failed for update_id=%s", update.update_id)
        raise
    return {"ok": True}
