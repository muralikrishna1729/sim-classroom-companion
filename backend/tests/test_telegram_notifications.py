from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.core.config import get_settings
from app.integrations.telegram import TelegramAPIError
from app.services import telegram_notifications


class FakeScalars:
    def __init__(self, values):
        self.values = values

    def all(self):
        return self.values


class FakeResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return FakeScalars(self.values)


class FakeSession:
    def __init__(self, telegram_user_ids):
        self.telegram_user_ids = telegram_user_ids
        self.executed = False

    async def execute(self, statement):
        self.executed = True
        return FakeResult(self.telegram_user_ids)


@pytest.mark.asyncio
async def test_assignment_notice_sends_only_to_linked_telegram_users(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    recipients = [123456789, 9876543210]
    session = FakeSession(recipients)
    sent = []

    async def fake_send_message(self, *, chat_id: int, text: str, parse_mode: str | None = None):
        sent.append((chat_id, text))
        return {}

    monkeypatch.setattr(
        telegram_notifications.TelegramBotClient,
        "send_message",
        fake_send_message,
    )

    assignment_id = uuid4()
    due_at = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)
    await telegram_notifications.notify_assignment_recipients_via_telegram(
        session,
        assignment_id=assignment_id,
        assignment_title="Algebra practice",
        due_at=due_at,
        timezone_name="Asia/Kolkata",
    )

    assert session.executed is True
    assert [chat_id for chat_id, _ in sent] == recipients
    assert all("Algebra practice" in text for _, text in sent)
    assert all("05 December 2026, 05:30 PM" in text for _, text in sent)
    assert all("(Asia/Kolkata)" in text for _, text in sent)
    assert all("<b>Algebra practice</b>" in text for _, text in sent)
    assert all("What to do next" in text for _, text in sent)


@pytest.mark.asyncio
async def test_assignment_notice_continues_after_one_telegram_delivery_fails(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", "test-token")
    session = FakeSession([111, 222])
    attempted = []

    async def fake_send_message(self, *, chat_id: int, text: str):
        attempted.append(chat_id)
        if chat_id == 111:
            raise TelegramAPIError("simulated Telegram failure")
        return {}

    monkeypatch.setattr(
        telegram_notifications.TelegramBotClient,
        "send_message",
        fake_send_message,
    )

    await telegram_notifications.notify_assignment_recipients_via_telegram(
        session,
        assignment_id=uuid4(),
        assignment_title="Science worksheet",
        due_at=None,
        timezone_name="Asia/Kolkata",
    )

    assert attempted == [111, 222]


@pytest.mark.asyncio
async def test_assignment_notice_is_skipped_when_bot_is_not_configured(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "telegram_bot_token", None)
    session = FakeSession([])

    await telegram_notifications.notify_assignment_recipients_via_telegram(
        session,
        assignment_id=uuid4(),
        assignment_title="Reading",
        due_at=None,
        timezone_name="Asia/Kolkata",
    )

    assert session.executed is False
