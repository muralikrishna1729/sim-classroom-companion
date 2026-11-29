"""Telegram webhook ingress and minimal bot handshake."""

import logging
import secrets
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict
from app.core.config import get_settings
from app.integrations.telegram import TelegramBotClient, TelegramAPIError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/telegram", tags=["Telegram"])


class TelegramChat(BaseModel):
    id: int


class TelegramUser(BaseModel):
    id: int
    username: str | None = None
    first_name: str | None = None


class TelegramMessage(BaseModel):
    message_id: int
    chat: TelegramChat
    from_user: TelegramUser | None = None
    text: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class TelegramUpdate(BaseModel):
    update_id: int
    message: TelegramMessage | None = None


@router.post("/webhook")
async def receive_telegram_update(
    update: TelegramUpdate,
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, bool]:
    """Validate Telegram's webhook secret and respond to basic bot commands."""
    settings = get_settings()
    expected_secret = settings.telegram_webhook_secret
    if not settings.telegram_bot_token or not expected_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Telegram webhook is not configured.",
        )
    if not x_telegram_bot_api_secret_token or not secrets.compare_digest(
        x_telegram_bot_api_secret_token, expected_secret
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret.")

    message = update.message
    if message is None:
        return {"ok": True}
    text = (message.text or "").strip()
    if not text:
        reply = "I received your message. Please send /help to see what I can do."
    elif text.split(maxsplit=1)[0].split("@", 1)[0].lower() == "/start":
        reply = (
            "Welcome to SIM Classroom Companion!\n\n"
            "I help teachers and students manage classroom assignments. "
            "Your Telegram account must be linked to your school account before "
            "classroom information can be accessed.\n\nSend /help for available commands."
        )
    elif text.split(maxsplit=1)[0].split("@", 1)[0].lower() == "/help":
        reply = (
            "SIM Classroom Companion\n"
            "/start - Start the bot\n"
            "/help - Show this help\n\n"
            "Account linking and classroom workflows will be enabled in the next setup step."
        )
    else:
        reply = (
            "Thanks for your message. Your Telegram account is not linked yet. "
            "Please use /help; secure account linking is coming next."
        )

    try:
        await TelegramBotClient(settings.telegram_bot_token).send_message(
            chat_id=message.chat.id,
            text=reply,
        )
    except TelegramAPIError:
        logger.exception("Telegram reply failed for update_id=%s", update.update_id)
        # Return success to avoid an unbounded Telegram retry loop. The failure
        # is logged; durable update processing/retries are added with workflows.
    return {"ok": True}
