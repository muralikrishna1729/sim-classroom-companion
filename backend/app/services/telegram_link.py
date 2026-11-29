"""Secure Telegram account-link token generation and reuse."""

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from cryptography.fernet import Fernet

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.db.models import TelegramIdentity, TelegramLinkToken, User

TOKEN_TTL = timedelta(minutes=10)


class TelegramLinkError(Exception):
    """Base exception for Telegram account-link operations."""


class TelegramAlreadyLinkedError(TelegramLinkError):
    """Raised when the SIM account already has a Telegram identity."""


class TelegramLinkConfigurationError(TelegramLinkError):
    """Raised when required Telegram link configuration is missing."""

class TelegramInvalidLinkTokenError(TelegramLinkError):
    """Raised when a link token is invalid, expired, or already used."""


class TelegramIdentityConflictError(TelegramLinkError):
    """Raised when either Telegram or SIM account is already linked."""

def _get_fernet() -> Fernet:
    settings = get_settings()
    key = settings.telegram_link_token_encryption_key

    if not key:
        raise TelegramLinkConfigurationError(
            "Telegram link-token encryption is not configured."
        )

    try:
        return Fernet(key.encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise TelegramLinkConfigurationError(
            "Telegram link-token encryption key is invalid."
        ) from exc


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_or_reuse_link(
    db: AsyncSession,
    user: User,
) -> tuple[str, datetime]:
    """Return the existing valid link or create one new single-use link."""

    settings = get_settings()
    username = settings.telegram_bot_username

    if (
        not username
        or re.fullmatch(r"[A-Za-z0-9_]{5,32}", username) is None
        or not username.lower().endswith("bot")
    ):
        raise TelegramLinkConfigurationError(
            "Telegram bot username is missing or invalid."
        )

    fernet = _get_fernet()

    # Lock the user's row to serialize simultaneous token requests.
    locked_user = await db.scalar(
        select(User)
        .where(User.id == user.id)
        .with_for_update()
    )
    if locked_user is None or not locked_user.is_active:
        raise TelegramLinkError("The SIM account is unavailable.")

    # A linked account must not receive another link token.
    identity = await db.scalar(
        select(TelegramIdentity).where(
            TelegramIdentity.user_id == locked_user.id
        )
    )
    if identity is not None:
        raise TelegramAlreadyLinkedError(
            "This SIM account is already linked to Telegram."
        )

    now = datetime.now(timezone.utc)

    existing = await db.scalar(
        select(TelegramLinkToken)
        .where(
            TelegramLinkToken.user_id == locked_user.id,
            TelegramLinkToken.consumed_at.is_(None),
            TelegramLinkToken.revoked_at.is_(None),
        )
        .with_for_update()
    )

    if existing is not None:
        existing_expires_at = existing.expires_at
        if existing_expires_at.tzinfo is None:
            existing_expires_at = existing_expires_at.replace(tzinfo=timezone.utc)

        if existing_expires_at > now:
            try:
                raw_token = fernet.decrypt(
                    existing.encrypted_token.encode("utf-8")
                ).decode("utf-8")
            except Exception as exc:
                # Do not silently create another token if stored ciphertext
                # cannot be recovered. This needs operator attention.
                raise TelegramLinkConfigurationError(
                    "The existing Telegram link token cannot be recovered."
                ) from exc

            link = (
                f"https://t.me/{username}"
                f"?start={quote(raw_token, safe='')}"
            )
            return link, existing_expires_at

    # Retire an expired token before inserting its replacement.
    if existing is not None:
        existing.revoked_at = now
        await db.flush()

    raw_token = secrets.token_urlsafe(32)
    expires_at = now + TOKEN_TTL

    record = TelegramLinkToken(
        user_id=locked_user.id,
        token_hash=_token_hash(raw_token),
        encrypted_token=fernet.encrypt(
            raw_token.encode("utf-8")
        ).decode("utf-8"),
        expires_at=expires_at,
    )

    db.add(record)
    await db.flush()

    link = (
        f"https://t.me/{username}"
        f"?start={quote(raw_token, safe='')}"
    )

    await db.commit()
    return link, expires_at


async def redeem_telegram_link_token(
    db: AsyncSession,
    *,
    raw_token: str,
    telegram_user_id: int,
    telegram_username: str | None = None,
) -> None:
    """Atomically consume a valid token and link its Telegram identity."""

    if not raw_token or len(raw_token) > 64:
        raise TelegramInvalidLinkTokenError(
            "This Telegram link is invalid or has expired."
        )

    now = datetime.now(timezone.utc)
    token_hash = _token_hash(raw_token)

    try:
        # Check whether this Telegram account is already linked.
        existing_telegram = await db.scalar(
            select(TelegramIdentity).where(
                TelegramIdentity.telegram_user_id == telegram_user_id
            )
        )

        if existing_telegram is not None:
            raise TelegramIdentityConflictError(
                "This Telegram account is already linked to a SIM account."
            )

        # Atomically consume the token only if it is still valid.
        # Concurrent webhook requests cannot consume the same token twice.
        result = await db.execute(
            update(TelegramLinkToken)
            .where(
                TelegramLinkToken.token_hash == token_hash,
                TelegramLinkToken.consumed_at.is_(None),
                TelegramLinkToken.revoked_at.is_(None),
                TelegramLinkToken.expires_at > now,
            )
            .values(consumed_at=now)
            .returning(TelegramLinkToken.user_id)
        )

        user_id = result.scalar_one_or_none()
        if user_id is None:
            raise TelegramInvalidLinkTokenError(
                "This Telegram link is invalid, expired, or already used. "
                "Please generate a new link from the SIM website."
            )

        user = await db.scalar(
            select(User).where(User.id == user_id)
        )

        if user is None or not user.is_active:
            raise TelegramInvalidLinkTokenError(
                "This Telegram link is invalid or has expired."
            )

        # Ensure this SIM account does not already have another Telegram identity.
        existing_user_identity = await db.scalar(
            select(TelegramIdentity).where(
                TelegramIdentity.user_id == user_id
            )
        )

        if existing_user_identity is not None:
            raise TelegramIdentityConflictError(
                "This SIM account is already linked to a Telegram account."
            )

        # Link the actual Telegram user ID, never the group/chat ID.
        db.add(
            TelegramIdentity(
                user_id=user_id,
                telegram_user_id=telegram_user_id,
                telegram_username=telegram_username,
            )
        )

        # Token consumption and identity creation succeed together.
        await db.commit()

    except IntegrityError as exc:
        await db.rollback()
        raise TelegramIdentityConflictError(
            "This Telegram account or SIM account is already linked."
        ) from exc

    except Exception:
        await db.rollback()
        raise
