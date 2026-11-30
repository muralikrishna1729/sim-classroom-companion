"""Small async client for the Telegram Bot API."""

from typing import Any

import httpx


class TelegramAPIError(RuntimeError):
    """Raised when Telegram rejects a Bot API request or is unavailable."""


class TelegramBotClient:
    def __init__(self, token: str, *, timeout: float = 10.0) -> None:
        if not token.strip():
            raise ValueError("Telegram bot token is required.")
        self._base_url = f"https://api.telegram.org/bot{token}"
        self._timeout = timeout

    async def _post(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(f"{self._base_url}/{method}", json=payload)
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise TelegramAPIError(f"Telegram {method} request failed.") from exc
        if not isinstance(body, dict) or not body.get("ok"):
            description = body.get("description", "Unknown Telegram API error") if isinstance(body, dict) else "Invalid Telegram response"
            raise TelegramAPIError(f"Telegram {method} failed: {description}")
        result = body.get("result")
        return result if isinstance(result, dict) else {}

    async def send_message(
        self,
        *,
        chat_id: int,
        text: str,
        parse_mode: str | None = None,
        reply_markup: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode
        if reply_markup is not None:
            payload["reply_markup"] = reply_markup
        return await self._post("sendMessage", payload)

    async def answer_callback_query(
        self, *, callback_query_id: str, text: str | None = None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        return await self._post("answerCallbackQuery", payload)

    async def get_me(self) -> dict[str, Any]:
        return await self._post("getMe", {})
