"""Regression tests for Telegram account-link token redemption."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import TelegramIdentity, TelegramLinkToken, User
from app.services.telegram_link import (
    TelegramIdentityConflictError,
    TelegramInvalidLinkTokenError,
    TelegramLinkConfigurationError,
    _token_hash,
    create_or_reuse_link,
    redeem_telegram_link_token,
)


@asynccontextmanager
async def _database():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


async def _new_user(session, *, is_active: bool = True) -> User:
    user = User(
        full_name="Telegram Test User",
        email=f"telegram-{uuid4()}@test.local",
        password_hash="test",
        is_active=is_active,
    )
    session.add(user)
    await session.flush()
    return user


async def _new_token(
    session,
    user: User,
    raw_token: str,
    *,
    expires_at: datetime | None = None,
    consumed_at: datetime | None = None,
    encrypted_token: str = "test-encrypted-token",
) -> TelegramLinkToken:
    token = TelegramLinkToken(
        user_id=user.id,
        token_hash=_token_hash(raw_token),
        encrypted_token=encrypted_token,
        expires_at=expires_at or datetime.now(timezone.utc) + timedelta(minutes=5),
        consumed_at=consumed_at,
    )
    session.add(token)
    await session.flush()
    return token


def _configure_link_settings(monkeypatch, *, username: str = "sim_classroom_bot") -> Fernet:
    settings = get_settings()
    fernet = Fernet.generate_key()
    monkeypatch.setattr(settings, "telegram_bot_username", username)
    monkeypatch.setattr(
        settings,
        "telegram_link_token_encryption_key",
        fernet.decode("ascii"),
    )
    return Fernet(fernet)


def test_inactive_user_cannot_redeem_link_token() -> None:
    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            user = User(
                full_name="Inactive User",
                email=f"inactive-{uuid4()}@test.local",
                password_hash="test",
                is_active=False,
            )
            raw_token = "single-use-test-token"
            session.add(user)
            await session.flush()
            token = TelegramLinkToken(
                user_id=user.id,
                token_hash=_token_hash(raw_token),
                encrypted_token="test",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            )
            session.add(token)
            await session.commit()
            token_id = token.id

            with pytest.raises(TelegramInvalidLinkTokenError):
                await redeem_telegram_link_token(
                    session,
                    raw_token=raw_token,
                    telegram_user_id=9876543210,
                    telegram_username="inactive_user",
                )

            saved_token = await session.scalar(
                select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
            )
            saved_identity = await session.scalar(
                select(TelegramIdentity).where(
                    TelegramIdentity.telegram_user_id == 9876543210
                )
            )
            assert saved_token is not None
            assert saved_token.consumed_at is None
            assert saved_identity is None

        await engine.dispose()

    asyncio.run(scenario())


def test_rejects_unknown_link_token() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                with pytest.raises(TelegramInvalidLinkTokenError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="unknown-token",
                        telegram_user_id=9876543210,
                    )

                assert await session.scalar(select(TelegramIdentity)) is None

    asyncio.run(scenario())


def test_rejects_expired_link_token() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                token = await _new_token(
                    session,
                    user,
                    "expired-token",
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=1),
                )
                await session.commit()
                token_id = token.id

                with pytest.raises(TelegramInvalidLinkTokenError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="expired-token",
                        telegram_user_id=9876543210,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                assert saved_token is not None
                assert saved_token.consumed_at is None

    asyncio.run(scenario())


def test_rejects_consumed_link_token() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                consumed_at = datetime.now(timezone.utc) - timedelta(seconds=1)
                token = await _new_token(
                    session,
                    user,
                    "consumed-token",
                    consumed_at=consumed_at,
                )
                await session.commit()
                token_id = token.id

                with pytest.raises(TelegramInvalidLinkTokenError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="consumed-token",
                        telegram_user_id=9876543210,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                assert saved_token is not None
                assert saved_token.consumed_at is not None

    asyncio.run(scenario())


def test_rejects_telegram_identity_already_linked() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                other_user = await _new_user(session)
                token = await _new_token(session, user, "telegram-conflict-token")
                session.add(
                    TelegramIdentity(
                        user_id=other_user.id,
                        telegram_user_id=9876543210,
                    )
                )
                await session.commit()
                token_id = token.id

                with pytest.raises(TelegramIdentityConflictError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="telegram-conflict-token",
                        telegram_user_id=9876543210,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                assert saved_token is not None
                assert saved_token.consumed_at is None

    asyncio.run(scenario())


def test_rejects_sim_account_already_linked_and_rolls_back_consumption() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                token = await _new_token(session, user, "sim-conflict-token")
                session.add(
                    TelegramIdentity(
                        user_id=user.id,
                        telegram_user_id=1234567890,
                    )
                )
                await session.commit()
                token_id = token.id

                with pytest.raises(TelegramIdentityConflictError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="sim-conflict-token",
                        telegram_user_id=9876543210,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                assert saved_token is not None
                assert saved_token.consumed_at is None

    asyncio.run(scenario())


def test_repeated_redemption_is_rejected() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                token = await _new_token(session, user, "repeated-redemption-token")
                await session.commit()
                token_id = token.id
                user_id = user.id

                await redeem_telegram_link_token(
                    session,
                    raw_token="repeated-redemption-token",
                    telegram_user_id=9876543210,
                )
                with pytest.raises(TelegramInvalidLinkTokenError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="repeated-redemption-token",
                        telegram_user_id=9876543211,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                identities = list(
                    (
                        await session.scalars(
                            select(TelegramIdentity).where(
                                TelegramIdentity.user_id == user_id
                            )
                        )
                    ).all()
                )
                assert saved_token is not None
                assert saved_token.consumed_at is not None
                assert len(identities) == 1

    asyncio.run(scenario())


def test_rolls_back_consumed_token_when_identity_insert_fails() -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                token = await _new_token(session, user, "insert-failure-token")
                await session.commit()
                token_id = token.id
                await session.execute(
                    text(
                        """
                        CREATE TRIGGER reject_telegram_identity_insert
                        BEFORE INSERT ON telegram_identities
                        BEGIN
                            SELECT RAISE(ABORT, 'forced identity insert failure');
                        END
                        """
                    )
                )
                await session.commit()

                with pytest.raises(TelegramIdentityConflictError):
                    await redeem_telegram_link_token(
                        session,
                        raw_token="insert-failure-token",
                        telegram_user_id=9876543210,
                    )

                saved_token = await session.scalar(
                    select(TelegramLinkToken).where(TelegramLinkToken.id == token_id)
                )
                saved_identity = await session.scalar(
                    select(TelegramIdentity).where(
                        TelegramIdentity.telegram_user_id == 9876543210
                    )
                )
                assert saved_token is not None
                assert saved_token.consumed_at is None
                assert saved_identity is None

    asyncio.run(scenario())


def test_reuses_existing_valid_link_across_sessions(monkeypatch) -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                await session.commit()
                user_id = user.id
                first_link, first_expiry = await create_or_reuse_link(session, user)

            async with sessions() as session:
                user = await session.get(User, user_id)
                assert user is not None
                second_link, second_expiry = await create_or_reuse_link(session, user)
                tokens = list(
                    (
                        await session.scalars(
                            select(TelegramLinkToken).where(
                                TelegramLinkToken.user_id == user_id,
                                TelegramLinkToken.consumed_at.is_(None),
                                TelegramLinkToken.revoked_at.is_(None),
                            )
                        )
                    ).all()
                )

                assert second_link == first_link
                assert second_expiry == first_expiry
                assert second_expiry.tzinfo == timezone.utc
                assert len(tokens) == 1

    _configure_link_settings(monkeypatch)
    asyncio.run(scenario())


def test_revokes_expired_link_and_creates_replacement(monkeypatch) -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                old_token = "expired-reusable-token"
                fernet = _configure_link_settings(monkeypatch)
                old_record = await _new_token(
                    session,
                    user,
                    old_token,
                    expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
                    encrypted_token=fernet.encrypt(old_token.encode()).decode(),
                )
                await session.commit()
                user_id = user.id
                old_record_id = old_record.id

            async with sessions() as session:
                user = await session.get(User, user_id)
                assert user is not None
                replacement_link, replacement_expiry = await create_or_reuse_link(
                    session, user
                )

                saved_old_token = await session.scalar(
                    select(TelegramLinkToken).where(
                        TelegramLinkToken.id == old_record_id
                    )
                )
                open_tokens = list(
                    (
                        await session.scalars(
                            select(TelegramLinkToken).where(
                                TelegramLinkToken.user_id == user.id,
                                TelegramLinkToken.consumed_at.is_(None),
                                TelegramLinkToken.revoked_at.is_(None),
                            )
                        )
                    ).all()
                )
                assert saved_old_token is not None
                assert saved_old_token.revoked_at is not None
                assert replacement_expiry > datetime.now(timezone.utc)
                assert replacement_expiry.tzinfo == timezone.utc
                assert len(open_tokens) == 1
                assert open_tokens[0].token_hash != _token_hash(old_token)
                assert old_token not in replacement_link

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "username",
    [
        "@mybot",
        "https://t.me/mybot",
        "sim_classroom_helper",
        "ab-bot",
        "a" * 33 + "bot",
    ],
)
def test_rejects_malformed_telegram_bot_username(monkeypatch, username: str) -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                await session.commit()

                with pytest.raises(TelegramLinkConfigurationError):
                    await create_or_reuse_link(session, user)

                assert await session.scalar(select(TelegramLinkToken)) is None

    _configure_link_settings(monkeypatch, username=username)
    asyncio.run(scenario())


def test_accepts_case_insensitive_bot_username_suffix(monkeypatch) -> None:
    async def scenario() -> None:
        async with _database() as sessions:
            async with sessions() as session:
                user = await _new_user(session)
                await session.commit()
                link, _ = await create_or_reuse_link(session, user)
                assert "SIM_Classroom_BoT" in link

    _configure_link_settings(monkeypatch, username="SIM_Classroom_BoT")
    asyncio.run(scenario())


def test_active_user_can_redeem_bigint_telegram_user_id() -> None:
    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as session:
            user = User(
                full_name="Active User",
                email=f"active-{uuid4()}@test.local",
                password_hash="test",
            )
            raw_token = "active-single-use-test-token"
            session.add(user)
            await session.flush()
            token = TelegramLinkToken(
                user_id=user.id,
                token_hash=_token_hash(raw_token),
                encrypted_token="test",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
            )
            session.add(token)
            await session.commit()

            await redeem_telegram_link_token(
                session,
                raw_token=raw_token,
                telegram_user_id=9876543210,
                telegram_username="active_user",
            )

            identity = await session.scalar(
                select(TelegramIdentity).where(
                    TelegramIdentity.telegram_user_id == 9876543210
                )
            )
            assert identity is not None
            assert identity.user_id == user.id
            assert identity.telegram_user_id == 9876543210

        await engine.dispose()

    asyncio.run(scenario())
