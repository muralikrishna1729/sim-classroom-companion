"""Tests for timezone-safe natural-language deadline resolution."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.services import deadline_resolution


@pytest.mark.asyncio
async def test_resolve_deadline_returns_utc_instant(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key, model):
            pass

        async def create_json_completion(self, *, system_prompt, user_prompt):
            assert "Asia/Kolkata" in user_prompt
            return {
                "local_due_at": "2026-12-01T18:00:00+05:30",
                "needs_clarification": False,
                "clarification_question": None,
            }

    monkeypatch.setattr(
        deadline_resolution, "get_settings",
        lambda: SimpleNamespace(groq_api_key="test", groq_model="test-model"),
    )
    monkeypatch.setattr(deadline_resolution, "GroqClient", FakeGroq)
    result = await deadline_resolution.resolve_deadline(
        "tomorrow evening",
        timezone_name="Asia/Kolkata",
        now=datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
    )
    assert result.isoformat() == "2026-12-01T12:30:00+00:00"


@pytest.mark.asyncio
async def test_resolve_deadline_asks_for_clarification(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key, model):
            pass

        async def create_json_completion(self, **kwargs):
            return {
                "local_due_at": None,
                "needs_clarification": True,
                "clarification_question": "Which date do you mean?",
            }

    monkeypatch.setattr(
        deadline_resolution, "get_settings",
        lambda: SimpleNamespace(groq_api_key="test", groq_model="test-model"),
    )
    monkeypatch.setattr(deadline_resolution, "GroqClient", FakeGroq)
    with pytest.raises(
        deadline_resolution.DeadlineResolutionError,
        match="Which date do you mean",
    ):
        await deadline_resolution.resolve_deadline(
            "some time later", timezone_name="Asia/Kolkata",
            now=datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
        )


@pytest.mark.asyncio
async def test_resolve_deadline_rejects_naive_reference_time():
    with pytest.raises(deadline_resolution.DeadlineResolutionError, match="timezone"):
        await deadline_resolution.resolve_deadline(
            "tomorrow", timezone_name="Asia/Kolkata",
            now=datetime(2026, 11, 30, 10, 0),
        )


@pytest.mark.asyncio
async def test_resolve_deadline_rejects_past_deadline(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key, model):
            pass

        async def create_json_completion(self, **kwargs):
            return {
                "local_due_at": "2026-11-29T18:00:00+05:30",
                "needs_clarification": False,
                "clarification_question": None,
            }

    monkeypatch.setattr(
        deadline_resolution, "get_settings",
        lambda: SimpleNamespace(groq_api_key="test", groq_model="test-model"),
    )
    monkeypatch.setattr(deadline_resolution, "GroqClient", FakeGroq)
    with pytest.raises(deadline_resolution.DeadlineResolutionError, match="past"):
        await deadline_resolution.resolve_deadline(
            "yesterday evening", timezone_name="Asia/Kolkata",
            now=datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
        )
