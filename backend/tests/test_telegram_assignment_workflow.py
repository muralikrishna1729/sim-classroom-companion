"""Focused tests for Telegram callback payloads and idempotency helpers."""

import pytest
from sqlalchemy.exc import IntegrityError

from app.api.telegram import _claim_update
from app.integrations.telegram import TelegramBotClient


class FakeSession:
    def __init__(self, *, duplicate: bool = False):
        self.duplicate = duplicate
        self.added = []
        self.flushed = False
        self.rolled_back = False

    def add(self, value):
        self.added.append(value)

    async def flush(self):
        self.flushed = True
        if self.duplicate:
            raise IntegrityError("duplicate", {}, Exception("unique"))

    async def rollback(self):
        self.rolled_back = True


@pytest.mark.asyncio
async def test_claim_update_inserts_first_delivery():
    session = FakeSession()
    assert await _claim_update(session, 12345) is True
    assert session.flushed is True
    assert session.rolled_back is False
    assert session.added[0].update_id == 12345


@pytest.mark.asyncio
async def test_claim_update_ignores_duplicate_delivery():
    session = FakeSession(duplicate=True)
    assert await _claim_update(session, 12345) is False
    assert session.rolled_back is True


@pytest.mark.asyncio
async def test_telegram_send_message_includes_confirmation_keyboard(monkeypatch):
    captured = {}

    async def fake_post(self, method, payload):
        captured["method"] = method
        captured["payload"] = payload
        return {}

    monkeypatch.setattr(TelegramBotClient, "_post", fake_post)
    keyboard = {
        "inline_keyboard": [[
            {"text": "Confirm", "callback_data": "assign:confirm:123"},
            {"text": "Cancel", "callback_data": "assign:cancel:123"},
        ]]
    }
    await TelegramBotClient("test-token").send_message(
        chat_id=123, text="Preview", reply_markup=keyboard
    )
    assert captured["method"] == "sendMessage"
    assert captured["payload"]["reply_markup"] == keyboard


@pytest.mark.asyncio
async def test_telegram_answer_callback_query_uses_callback_id(monkeypatch):
    captured = {}

    async def fake_post(self, method, payload):
        captured.update(method=method, payload=payload)
        return {}

    monkeypatch.setattr(TelegramBotClient, "_post", fake_post)
    await TelegramBotClient("test-token").answer_callback_query(
        callback_query_id="callback-1", text="Confirmed"
    )
    assert captured == {
        "method": "answerCallbackQuery",
        "payload": {"callback_query_id": "callback-1", "text": "Confirmed"},
    }
