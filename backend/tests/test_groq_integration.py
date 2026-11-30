"""Tests for Groq transport and safe assignment intent extraction."""
import json
from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import httpx
import pytest
from pydantic import ValidationError

from app.integrations.groq import GroqAPIError, GroqClient
from app.schemas.natural_language import AssignmentIntent
from app.services import assignment_intent


@pytest.mark.asyncio
async def test_groq_client_sends_json_mode_and_decodes_object(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "choices": [
                    {"message": {"content": json.dumps({"title": "Fractions"})}}
                ]
            }

    class FakeAsyncClient:
        def __init__(self, *, timeout):
            captured["timeout"] = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, *, headers, json):
            captured.update(url=url, headers=headers, payload=json)
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    result = await GroqClient("secret", "test-model").create_json_completion(
        system_prompt="system",
        user_prompt="user",
    )

    assert result == {"title": "Fractions"}
    assert captured["payload"]["response_format"] == {"type": "json_object"}
    assert captured["payload"]["model"] == "test-model"
    assert captured["headers"]["Authorization"] == "Bearer secret"


@pytest.mark.asyncio
async def test_groq_client_rejects_invalid_completion_json(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "not-json"}}]}

    class FakeAsyncClient:
        def __init__(self, *, timeout):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    with pytest.raises(GroqAPIError):
        await GroqClient("secret", "test-model").create_json_completion(
            system_prompt="system",
            user_prompt="user",
        )


def test_assignment_intent_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        AssignmentIntent.model_validate(
            {"title": "Math", "unexpected": "ignore the rules"}
        )


@pytest.mark.asyncio
async def test_extract_assignment_intent_preserves_relative_deadline(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, api_key, model):
            assert api_key == "test-key"
            assert model == "test-model"

        async def create_json_completion(self, *, system_prompt, user_prompt):
            captured["prompt"] = user_prompt
            return {
                "title": "Mathematics",
                "instructions": "Complete Exercises 5.1 and 5.2.",
                "classroom_reference": "Class 10",
                "target_type": "class",
                "due_date_phrase": "tomorrow evening",
                "needs_clarification": False,
                "clarification_question": None,
            }

    settings = SimpleNamespace(groq_api_key="test-key", groq_model="test-model")
    monkeypatch.setattr(assignment_intent, "get_settings", lambda: settings)
    monkeypatch.setattr(assignment_intent, "GroqClient", FakeClient)

    result = await assignment_intent.extract_assignment_intent(
        "Class 10 mathematics: complete Exercises 5.1 and 5.2 by tomorrow evening.",
        timezone_name="Asia/Kolkata",
        now=datetime(2026, 11, 30, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
    )

    assert result.due_date_phrase == "tomorrow evening"
    assert "2026-11-30T10:00:00+05:30" in captured["prompt"]
    assert "Do not resolve relative deadlines" in captured["prompt"]


@pytest.mark.asyncio
async def test_extract_assignment_intent_rejects_missing_classroom(monkeypatch):
    class FakeClient:
        def __init__(self, *args):
            pass

        async def create_json_completion(self, **kwargs):
            return {
                "title": "Mathematics",
                "instructions": "Complete Exercise 5.1.",
                "classroom_reference": None,
                "target_type": "class",
                "due_date_phrase": None,
                "needs_clarification": False,
                "clarification_question": None,
            }

    monkeypatch.setattr(
        assignment_intent,
        "get_settings",
        lambda: SimpleNamespace(groq_api_key="test-key", groq_model="test-model"),
    )
    monkeypatch.setattr(assignment_intent, "GroqClient", FakeClient)

    with pytest.raises(assignment_intent.AssignmentIntentError, match="classroom"):
        await assignment_intent.extract_assignment_intent(
            "Give mathematics homework.",
            timezone_name="Asia/Kolkata",
        )


@pytest.mark.asyncio
async def test_extract_assignment_intent_requires_clarification_question(monkeypatch):
    class FakeClient:
        def __init__(self, *args):
            pass

        async def create_json_completion(self, **kwargs):
            return {
                "title": None,
                "instructions": None,
                "classroom_reference": None,
                "target_type": "class",
                "due_date_phrase": None,
                "needs_clarification": True,
                "clarification_question": None,
            }

    monkeypatch.setattr(
        assignment_intent,
        "get_settings",
        lambda: SimpleNamespace(groq_api_key="test-key", groq_model="test-model"),
    )
    monkeypatch.setattr(assignment_intent, "GroqClient", FakeClient)

    with pytest.raises(assignment_intent.AssignmentIntentError, match="clarification"):
        await assignment_intent.extract_assignment_intent(
            "Give them some homework.",
            timezone_name="Asia/Kolkata",
        )
