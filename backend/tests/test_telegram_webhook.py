from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api import telegram
from app.core.config import get_settings
from app.db.models import User
from app.db.session import get_db
from app.dependencies import auth as auth_dependencies
from app.main import app
from app.services.telegram_link import TelegramAlreadyLinkedError


client = TestClient(app)


class FakeAuthResult:
    def __init__(self, user: User):
        self.user = user

    def scalar_one_or_none(self):
        return self.user


class FakeAuthSession:
    def __init__(self, user: User):
        self.user = user

    async def execute(self, statement):
        return FakeAuthResult(self.user)


@pytest.fixture
def restore_dependency_overrides():
    original_overrides = app.dependency_overrides.copy()
    yield
    app.dependency_overrides.clear()
    app.dependency_overrides.update(original_overrides)


def _authenticate_test_user(monkeypatch, user: User) -> None:
    monkeypatch.setattr(
        auth_dependencies,
        "decode_access_token",
        lambda token: {"sub": str(user.id)},
    )

    async def override_get_db():
        yield FakeAuthSession(user)

    app.dependency_overrides[get_db] = override_get_db


def test_telegram_webhook_rejects_missing_or_wrong_secret(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    response = client.post(
        "/api/v1/telegram/webhook",
        json={"update_id": 1, "message": {"message_id": 1, "chat": {"id": 123}, "text": "/start"}},
    )
    assert response.status_code == 401


def test_telegram_webhook_requires_configuration(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", None)
    monkeypatch.setattr(settings, "telegram_webhook_secret", None)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={"update_id": 1},
    )
    assert response.status_code == 503


def test_telegram_webhook_replies_with_welcome_for_start_without_payload(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    sent = {}

    async def fake_send_message(self, *, chat_id: int, text: str):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send_message)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={
            "update_id": 2,
            "message": {
                "message_id": 3,
                "chat": {"id": 456, "type": "private"},
                "text": "/start",
            },
        },
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert sent["chat_id"] == 456
    assert "Welcome to SIM Classroom Companion" in sent["text"]


def test_telegram_webhook_start_without_chat_type_does_not_redeem(
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    redeemed = False
    sent = {}

    async def fake_redeem(*args, **kwargs):
        nonlocal redeemed
        redeemed = True

    async def fake_send_message(self, *, chat_id: int, text: str):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(telegram, "redeem_telegram_link_token", fake_redeem)
    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send_message)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={
            "update_id": 5,
            "message": {
                "message_id": 6,
                "chat": {"id": 456},
                "from": {"id": 9876543210, "username": "student"},
                "text": "/start link-token-value",
            },
        },
    )

    assert response.status_code == 200
    assert redeemed is False
    assert sent["chat_id"] == 456
    assert "private chat" in sent["text"]


def test_telegram_webhook_start_without_sender_does_not_redeem(
    monkeypatch,
) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    redeemed = False
    sent = {}

    async def fake_redeem(*args, **kwargs):
        nonlocal redeemed
        redeemed = True

    async def fake_send_message(self, *, chat_id: int, text: str):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(telegram, "redeem_telegram_link_token", fake_redeem)
    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send_message)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={
            "update_id": 6,
            "message": {
                "message_id": 7,
                "chat": {"id": 456, "type": "private"},
                "text": "/start link-token-value",
            },
        },
    )

    assert response.status_code == 200
    assert redeemed is False
    assert sent["chat_id"] == 456
    assert "couldn't identify your Telegram account" in sent["text"]


def test_telegram_link_token_requires_authentication() -> None:
    response = client.post("/api/v1/telegram/link-token")

    assert response.status_code == 401


def test_authenticated_user_can_generate_telegram_link_token(
    monkeypatch,
    restore_dependency_overrides,
) -> None:
    user = User(
        id=uuid4(),
        full_name="Link User",
        email="link-user@example.com",
        password_hash="test",
        is_active=True,
    )
    _authenticate_test_user(monkeypatch, user)
    generated_for = {}
    expires_at = datetime(2030, 1, 1, tzinfo=timezone.utc)

    async def fake_create_or_reuse_link(*, db, user):
        generated_for["user_id"] = user.id
        return "https://t.me/sim_classroom_bot?start=test-token", expires_at

    monkeypatch.setattr(telegram, "create_or_reuse_link", fake_create_or_reuse_link)
    response = client.post(
        "/api/v1/telegram/link-token",
        headers={"Authorization": "Bearer valid-test-token"},
    )

    assert response.status_code == 200
    assert response.json()["telegram_link"] == (
        "https://t.me/sim_classroom_bot?start=test-token"
    )
    assert response.json()["expires_at"] == expires_at.isoformat()
    assert generated_for["user_id"] == user.id


def test_already_linked_sim_account_cannot_generate_another_link(
    monkeypatch,
    restore_dependency_overrides,
) -> None:
    user = User(
        id=uuid4(),
        full_name="Already Linked User",
        email="already-linked@example.com",
        password_hash="test",
        is_active=True,
    )
    _authenticate_test_user(monkeypatch, user)

    async def fake_create_or_reuse_link(*, db, user):
        raise TelegramAlreadyLinkedError(
            "This SIM account is already linked to Telegram."
        )

    monkeypatch.setattr(telegram, "create_or_reuse_link", fake_create_or_reuse_link)
    response = client.post(
        "/api/v1/telegram/link-token",
        headers={"Authorization": "Bearer valid-test-token"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "This SIM account is already linked to Telegram."
    )


def test_telegram_webhook_redeems_start_payload_using_sender_identity(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    redeemed = {}
    sent = {}

    async def fake_redeem(
        db, *, raw_token: str, telegram_user_id: int, telegram_username: str | None
    ):
        redeemed.update(
            raw_token=raw_token,
            telegram_user_id=telegram_user_id,
            telegram_username=telegram_username,
        )

    async def fake_send_message(self, *, chat_id: int, text: str):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(telegram, "redeem_telegram_link_token", fake_redeem)
    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send_message)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={
            "update_id": 3,
            "message": {
                "message_id": 4,
                "chat": {"id": 456, "type": "private"},
                "from": {"id": 9876543210, "username": "student"},
                "text": "/start link-token-value",
            },
        },
    )

    assert response.status_code == 200
    assert redeemed == {
        "raw_token": "link-token-value",
        "telegram_user_id": 9876543210,
        "telegram_username": "student",
    }
    assert sent["chat_id"] == 456
    assert "linked successfully" in sent["text"]


def test_telegram_webhook_does_not_redeem_link_in_group_chat(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    monkeypatch.setattr(settings, "telegram_webhook_secret", "x" * 32)
    redeemed = False
    sent = {}

    async def fake_redeem(*args, **kwargs):
        nonlocal redeemed
        redeemed = True

    async def fake_send_message(self, *, chat_id: int, text: str):
        sent["chat_id"] = chat_id
        sent["text"] = text
        return {}

    monkeypatch.setattr(telegram, "redeem_telegram_link_token", fake_redeem)
    monkeypatch.setattr(telegram.TelegramBotClient, "send_message", fake_send_message)
    response = client.post(
        "/api/v1/telegram/webhook",
        headers={"X-Telegram-Bot-Api-Secret-Token": "x" * 32},
        json={
            "update_id": 4,
            "message": {
                "message_id": 5,
                "chat": {"id": -100123456789, "type": "supergroup"},
                "from": {"id": 9876543210, "username": "student"},
                "text": "/start link-token-value",
            },
        },
    )

    assert response.status_code == 200
    assert redeemed is False
    assert sent["chat_id"] == -100123456789
    assert "private chat" in sent["text"]
