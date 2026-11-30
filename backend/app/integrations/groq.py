"""Small async client for Groq Chat Completions.

Provider transport lives here; prompt construction and domain decisions stay
in application services.
"""
from __future__ import annotations

from typing import Any

import httpx


class GroqAPIError(RuntimeError):
    """Raised when Groq rejects a request or returns an invalid response."""


class GroqConfigurationError(RuntimeError):
    """Raised when Groq credentials or model configuration are unavailable."""


class GroqClient:
    BASE_URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        timeout: float = 20.0,
    ) -> None:
        if not api_key.strip():
            raise GroqConfigurationError("Groq API key is not configured.")
        if not model.strip():
            raise GroqConfigurationError("Groq model is not configured.")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout

    async def create_json_completion(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
    ) -> dict[str, Any]:
        """Request a JSON-object response and return its decoded object."""
        payload = {
            "model": self._model,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.post(
                    self.BASE_URL,
                    headers=headers,
                    json=payload,
                )
                response.raise_for_status()
                body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise GroqAPIError("Groq completion request failed.") from exc

        try:
            content = body["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise TypeError("Completion content is not text.")
            import json

            decoded = json.loads(content)
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise GroqAPIError("Groq returned an invalid JSON completion.") from exc

        if not isinstance(decoded, dict):
            raise GroqAPIError("Groq completion must be a JSON object.")
        return decoded
