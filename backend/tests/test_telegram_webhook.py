from fastapi.testclient import TestClient

from app.api import telegram
from app.core.config import get_settings
from app.main import app


client = TestClient(app)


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


def test_telegram_webhook_replies_to_start(monkeypatch) -> None:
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
        json={"update_id": 2, "message": {"message_id": 3, "chat": {"id": 456}, "text": "/start"}},
    )
    assert response.status_code == 200
    assert response.json() == {"ok": True}
    assert sent["chat_id"] == 456
    assert "Welcome to SIM Classroom Companion" in sent["text"]
