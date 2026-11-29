
"""Telegram webhook ingress and account-link API."""

import logging
import secrets
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    status,
)
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_db
from app.dependencies.auth import get_current_user
from app.integrations.telegram import TelegramBotClient, TelegramAPIError

from app.services.telegram_link import (
    create_or_reuse_link,
    redeem_telegram_link_token,
    TelegramAlreadyLinkedError,
    TelegramLinkConfigurationError,
    TelegramLinkError,
    TelegramInvalidLinkTokenError,
    TelegramIdentityConflictError,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/telegram", tags=["Telegram"])


# ---------------------------------------------------------------------------
# Telegram webhook request models
# ---------------------------------------------------------------------------

class TelegramChat(BaseModel):
    id: int
    type: str | None = None #private, group, or supergroup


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


class TelegramUpdate(BaseModel):
    update_id: int
    message: TelegramMessage | None = None


# ---------------------------------------------------------------------------
# Authenticated website endpoint
# ---------------------------------------------------------------------------

@router.post("/link-token")
async def create_telegram_link_token(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, str]:
    """Generate or reuse the authenticated user's Telegram account link."""

    try:
        telegram_link, expires_at = await create_or_reuse_link(
            db=db,
            user=current_user,
        )

    except TelegramAlreadyLinkedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    except TelegramLinkConfigurationError as exc:
        logger.exception("Telegram link-token configuration error")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram account linking is temporarily unavailable.",
        ) from exc

    except TelegramLinkError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return {
        "telegram_link": telegram_link,
        "expires_at": expires_at.isoformat(),
        "message": (
            "Open the Telegram link and press Start "
            "to link your account."
        ),
    }


# ---------------------------------------------------------------------------
# Telegram webhook endpoint
# ---------------------------------------------------------------------------


@router.post("/webhook")
async def receive_telegram_update(
    update: TelegramUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Validate Telegram updates and handle private account linking."""

    settings = get_settings()
    expected_secret = settings.telegram_webhook_secret

    if not settings.telegram_bot_token or not expected_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram webhook is not configured.",
        )

    if not x_telegram_bot_api_secret_token or not secrets.compare_digest(
        x_telegram_bot_api_secret_token,
        expected_secret,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook secret.",
        )

    message = update.message
    if message is None:
        return {"ok": True}

    message_text = (message.text or "").strip()
    parts = message_text.split(maxsplit=1) if message_text else []
    command = parts[0].split("@", 1)[0].lower() if parts else ""
    payload = parts[1].strip() if len(parts) > 1 else None

    reply: str

    if not message_text:
        reply = "I received your message. Please send /help."

    elif command == "/start" and payload:
        if message.chat.type != "private":
            reply = (
                "For security, account linking is available only "
                "in a private chat with this bot. Open the bot directly "
                "and use your personal SIM account link."
            )

        elif message.from_user is None:
            reply = "I couldn't identify your Telegram account. Please try again."

        else:
            try:
                await redeem_telegram_link_token(
                    db,
                    raw_token=payload,
                    telegram_user_id=message.from_user.id,
                    telegram_username=message.from_user.username,
                )

                reply = (
                    "Your Telegram account has been linked successfully "
                    "to SIM Classroom Companion! You can now receive "
                    "your personal classroom notifications here."
                )

            except TelegramInvalidLinkTokenError:
                reply = (
                    "This link is invalid, expired, or already used. "
                    "Please generate a new Telegram link from the SIM website."
                )

            except TelegramIdentityConflictError:
                reply = (
                    "This Telegram account or SIM account is already linked. "
                    "Please contact your school coordinator if you need help."
                )

            except TelegramLinkError:
                logger.exception(
                    "Telegram account linking failed for update_id=%s",
                    update.update_id,
                )
                reply = (
                    "We couldn't complete account linking right now. "
                    "Please try again later."
                )

    elif command == "/start":
        reply = (
            "Welcome to SIM Classroom Companion!\n\n"
            "To connect your account, sign in to the SIM website and "
            "generate your personal Telegram linking link. "
            "Open that link here and press Start."
        )

    elif command == "/help":
        reply = (
            "SIM Classroom Companion\n"
            "/start - Start the bot or link your account\n"
            "/help - Show this help\n\n"
            "Use a personal Telegram chat for account linking "
            "and individual notifications."
        )

    else:
        reply = (
            "Thanks for your message. Use /help to see available commands."
        )

    try:
        await TelegramBotClient(
            settings.telegram_bot_token
        ).send_message(
            chat_id=message.chat.id,
            text=reply,
        )

    except TelegramAPIError:
        logger.exception(
            "Telegram reply failed for update_id=%s",
            update.update_id,
        )

    return {"ok": True}
